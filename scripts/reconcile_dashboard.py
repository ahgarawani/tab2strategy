"""Validate actual persisted native-grid values against SQL and Tableau exports."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys
import psycopg
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from service.strategy_dashboard import GridDeployment
from service.strategy_query import canonical_frame, normalize_null_key
from service.reconciliation import compare
from strategy_preflight import load_settings, connection


def write_rows(path, columns, rows):
    with path.open('w', newline='') as f:
        writer = csv.writer(f); writer.writerow(columns); writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dashboard', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--publish-to-own-library', action='store_true')
    parser.add_argument('--charts', action='store_true', help='Validate the two persisted bar visualizations')
    args = parser.parse_args()
    plan = json.loads((args.dashboard / 'dashboard_plan.json').read_text())
    config = json.loads(args.config.read_text()); key = config['group_column']
    source = plan.get('report_source')
    if source is None and plan.get('target_mode') == 'mosaic':
        from service.mosaic_visual import reference_source
        source = reference_source(json.loads((args.dashboard / 'source_ir.json').read_text()), plan)
    if not source or config['source_table'] != source['namespace'] + '.' + source['table'] or key != plan['attribute']['column']:
        raise ValueError('Validation profile differs from the dashboard source/grain')
    settings = load_settings(); conn = connection(settings)
    try:
        worker = GridDeployment(conn, plan, args.dashboard)
        if args.charts:
            from service.strategy_visual_validation import query_charts
            frame = query_charts(worker, key)
        else:
            result = worker.verify()
            frame = canonical_frame(result, worker.state['report_attribute'], worker.state['report_metrics'], key)
    finally:
        conn.close()
    if set(config['metric_columns']) != {m['name'] for m in worker.state['report_metrics']}:
        raise ValueError('Validation profile must cover every dashboard metric')
    frame = frame.rename(columns=config['metric_columns'])
    query = (ROOT / config['reference_sql_file']).read_text().split(';')[config['reference_sql_statement_index']].strip()
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                         dbname=settings.get('PGDATABASE', 'stc_poc'), user='poc_migration_ro',
                         password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cur:
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            cur.execute(query); columns = [c.name for c in cur.description]
            references = [dict(zip(columns, row)) for row in cur.fetchall()]
    if config.get('null_key_label'):
        frame, references = normalize_null_key(frame, references, key, config['null_key_label'])
    out = args.dashboard / 'validation'; out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / 'strategy.csv', index=False)
    if set(config['absolute_tolerances']) != set(config['metric_columns'].values()):
        raise ValueError('Every metric requires an explicit tolerance')
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'dashboard_id': worker.state['dashboard_id'],
              'source_sha256': plan['source_sha256'], 'plan_sha256': plan['plan_sha256'],
              'binding_scope': worker.state['binding_scope'], 'consumes_mosaic_model': plan.get('consumes_mosaic_model', True),
              'scope': ('Actual persisted bar charts; horizontal orientation/layout require UI evidence' if args.charts
                        else 'Actual persisted native grid only; source charts/layout/interactions excluded'),
              'chart_mappings': worker.state.get('chart_mappings',[]) if args.charts else [],
              'group_column': key, 'filter_context': config['filter_context'],
              'runtime_metric_types': frame.attrs.get('strategy_metric_types', {}),
              'sql_reference_sha256': sha256(query.encode()).hexdigest(),
              'validation_profile_sha256': sha256(args.config.read_bytes()).hexdigest(), 'sql': {}, 'tableau': {}}
    for column, tolerance in config['absolute_tolerances'].items():
        actual, expected = out / (column + '_strategy.csv'), out / (column + '_sql.csv')
        write_rows(actual, [key, column], frame[[key, column]].itertuples(index=False, name=None))
        write_rows(expected, [key, column], ((r[key], r[column]) for r in references))
        report['sql'][column] = compare(actual, expected, [key], Decimal(tolerance))
        if column in config.get('tableau_exports', {}):
            export = config['tableau_exports'][column]; path = ROOT / export['path']
            with path.open(newline='', encoding='utf-8-sig') as f:
                reader = csv.reader(f, delimiter='\t')
                if next(reader) != export['header']: raise ValueError('Unexpected Tableau export header')
                rows = []
                for row in reader:
                    if not row: continue
                    if len(row) != 2: raise ValueError('Unexpected Tableau export shape')
                    rows.append((row[0], row[1].replace(',', '')))
            normalized = out / (column + '_tableau.csv'); write_rows(normalized, [key, column], rows)
            report['tableau'][column] = compare(actual, normalized, [key], Decimal(tolerance))
            report['tableau'][column]['export_sha256'] = sha256(path.read_bytes()).hexdigest()
    checks = list(report['sql'].values()) + list(report['tableau'].values())
    report['passed'] = bool(checks) and all(c['passed'] for c in checks)
    worker.save('validation/reconciliation.json', report)
    worker.state['visualization_query_verified'] = True
    worker.state['visualization_reconciliation_passed'] = report['passed']; worker.checkpoint()
    if report['passed'] and args.publish_to_own_library:
        from mstrio.project_objects.dashboard import Dashboard
        from service.strategy_sdk import library_base
        conn = connection(settings)
        try:
            Dashboard(conn, id=worker.state['dashboard_id']).publish()
            worker.state['own_library_published'] = True
            worker.state['library_url'] = (library_base(settings['STRATEGY_LIBRARY_URL']) + '/app/' +
                                           settings['STRATEGY_PROJECT_ID'] + '/' + worker.state['dashboard_id'])
            worker.checkpoint()
        finally:
            conn.close()
    print(json.dumps(report, indent=2))
    if not report['passed']: raise SystemExit(2)


if __name__ == '__main__': main()

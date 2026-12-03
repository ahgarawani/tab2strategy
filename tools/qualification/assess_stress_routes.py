"""Exercise both planners and the generated SQL against independent raw rows."""
import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.interfaces.console import Console
from service.adapters.dashboard_translation import plan_visual_dashboard
from service.bootstrap import Pipeline
from service.adapters.run_store import write
from service.adapters.stress_validation import evaluate
from service.adapters.settings import worker_settings as load_settings


def check_sql(cursor, plan, ir):
    source = plan['report_source']
    cursor.execute(sql.SQL('SELECT * FROM {}.{}').format(
        sql.Identifier(source['namespace']), sql.Identifier(source['table'])))
    columns = [column.name for column in cursor.description]
    rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    expected = evaluate(ir, plan, rows)
    cursor.execute(plan['source_sql'])
    actual = {row[0]: row[1:] for row in cursor.fetchall()}
    expected_by_key = {
        row['group_key']: [row[metric['name']] for metric in plan['metrics']]
        for row in expected
    }
    differences = []
    if actual.keys() != expected_by_key.keys():
        differences.append('Business key set differs')
    for key in actual.keys() & expected_by_key.keys():
        for got, want, metric in zip(actual[key], expected_by_key[key], plan['metrics']):
            if got is None or want is None:
                equal = got is None and want is None
            else:
                tolerance = Decimal(0) if metric['rule'] == 'physical_count_v1' else Decimal('0.000001')
                equal = abs(Decimal(str(got)) - want) <= tolerance
            if not equal:
                differences.append(f'{key!r} / {metric["name"]}')
    status = 'mismatch' if differences else 'empty_result_review' if not actual else (
        'null_or_blank_key_review' if any(key is None or not str(key).strip() for key in actual) else 'matched')
    return {'status': status, 'groups': len(actual), 'physical_rows': len(rows),
            'differences': differences[:20]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('estate', type=Path)
    args = parser.parse_args()
    estate = args.estate.resolve()
    manifest = json.loads((estate/'source_manifest.json').read_text())
    pipeline = Pipeline(estate/'mosaic_plans', Console(ROOT))
    settings = load_settings()
    results = []
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                         dbname=settings.get('PGDATABASE', 'stc_poc'), user='poc_migration_ro',
                         password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            for workbook in manifest['workbooks']:
                path = estate/workbook['path']
                fingerprint = sha256(path.read_bytes()).hexdigest()
                if fingerprint != workbook['sha256']:
                    raise ValueError(f'Source revision changed for {workbook["id"]}')
                for dashboard in workbook['dashboards']:
                    run = 'case-' + sha256(f'{fingerprint}/{dashboard}'.encode()).hexdigest()[:20]
                    case = {'workbook': workbook['id'], 'dashboard': dashboard,
                            'source_sha256': fingerprint, 'mosaic_plan_run': run}
                    try:
                        if not (pipeline.folder(run)/'run.json').exists():
                            pipeline.plan(path, run, dashboard=dashboard, publish=False)
                    except ValueError:
                        if not (pipeline.folder(run)/'run.json').exists():
                            raise
                    state = pipeline.state(run)
                    case['mosaic'] = {'status': state['status'], 'reason': state.get('error')}
                    try:
                        plan, ir = plan_visual_dashboard(path, dashboard, 'A'*32, 'B'*32)
                    except ValueError as error:
                        case['report_local'] = {'status': 'blocked_review', 'reason': str(error)}
                    else:
                        case['report_local'] = {'status': 'planned', 'rules': [m['rule'] for m in plan['metrics']],
                                                'ui_instructions': plan['ui_instructions'],
                                                'warehouse_check': check_sql(cursor, plan, ir)}
                    results.append(case)
    summary = {
        'source_revision': manifest['revision'],
        'evidence_scope': 'Offline Mosaic planning and compiled SQL versus raw PostgreSQL row evaluation',
        'mosaic': dict(Counter(case['mosaic']['status'] for case in results)),
        'report_local': dict(Counter(case['report_local']['status'] for case in results)),
        'warehouse': dict(Counter(case['report_local']['warehouse_check']['status'] for case in results
                                  if 'warehouse_check' in case['report_local'])),
        'cases': results,
    }
    write(estate/'route_assessment.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'cases'}, indent=2))


if __name__ == '__main__':
    main()

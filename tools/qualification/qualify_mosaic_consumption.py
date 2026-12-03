"""Prove two native API-created grids reuse one qualified Mosaic metric.

Diagnostic evidence only: this is not Tableau dashboard or visual parity.
Source identifiers and SQL remain explicit; cached models must already qualify.
"""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.adapters.strategy_dashboard import GridDeployment
from service.adapters.strategy_query import canonical_frame
from service.application.reconciliation import compare
from service.adapters.settings import worker_settings as load_settings
from service.adapters.strategy_sdk import connect as connection
from service.application.reconciliation import write_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--deployment', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--commit', action='store_true')
    parser.add_argument('--publish-to-own-library', action='store_true')
    args = parser.parse_args()
    model = json.loads((args.deployment / 'deployment.json').read_text())
    semantic = json.loads((args.deployment / 'plan.json').read_text())
    if not all(model.get(k) for k in ('committed', 'published', 'query_verified', 'reconciliation_passed')):
        raise ValueError('Requires a published, queried, reconciled cached model')
    if len(model['metrics']) != 1 or model['metrics'][0]['source_formula'].strip() != 'COUNT([unique_key])':
        raise ValueError('This diagnostic profile requires the qualified physical-key COUNT')
    groups = ('agency', 'status')
    if not set(groups).issubset({a['column'] for a in model['attributes']}):
        raise ValueError('Diagnostic model must provide both grouping attributes')
    if not args.commit:
        print(json.dumps({'model_id': model['model_id'], 'groups': groups, 'committed': False}))
        return
    settings = load_settings()
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for group in groups:
        conn = connection(settings)
        try:
            folders = conn.get(endpoint='/api/folders/myPersonalObjects', timeout=30).json()
            folder = next(f['id'] for f in folders if f['name'] == 'My Dashboards')
            report_folder = next(f['id'] for f in folders if f['name'] == 'My Objects')
            attribute = next(a for a in model['attributes'] if a['column'] == group)
            plan = {
                'revision': 'mosaic-consumption-qualification-v1',
                'source_sha256': model['source_sha256'], 'model_id': model['model_id'],
                'attribute': {k: attribute[k] for k in ('source_id', 'id', 'name', 'column')},
                'metrics': [{k: m[k] for k in ('source_id', 'id', 'name')} for m in model['metrics']],
                'folder_id': folder, 'target_mode': 'mosaic', 'consumes_mosaic_model': True,
                'report_source': {k: semantic[k] for k in ('namespace', 'table', 'datasource_id')},
                'limitations': ['Native grid diagnostic; no source Tableau dashboard or bar-chart parity'],
            }
            plan['plan_sha256'] = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
            plan['name'] = 'Mosaic Reuse ' + group + ' ' + plan['plan_sha256'][:8]
            worker = GridDeployment(conn, plan, args.output / group)
            worker.build(report_folder)
        finally:
            conn.close()
        conn = connection(settings)
        try:
            worker.conn = conn
            actual = canonical_frame(worker.verify(), worker.state['report_attribute'],
                                     worker.state['report_metrics'], group)
        finally:
            conn.close()
        with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                             dbname=settings.get('PGDATABASE', 'stc_poc'), user='poc_migration_ro',
                             password=settings['POC_READER_PASSWORD']) as pg:
            with pg.cursor() as cur:
                cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                cur.execute(sql.SQL('SELECT {}, COUNT(unique_key) FROM {}.{} GROUP BY {}').format(
                    sql.Identifier(group), sql.Identifier(semantic['namespace']),
                    sql.Identifier(semantic['table']), sql.Identifier(group)))
                expected = cur.fetchall()
        metric_name = model['metrics'][0]['name']
        output = args.output / group
        write_rows(output / 'strategy.csv', [group, 'requests'], actual[[group, metric_name]].itertuples(index=False, name=None))
        write_rows(output / 'sql.csv', [group, 'requests'], expected)
        check = compare(output / 'strategy.csv', output / 'sql.csv', [group], Decimal('0'))
        worker.save('reconciliation.json', check)
        results.append({'group': group, 'dashboard_id': worker.state['dashboard_id'],
                        'report_id': worker.state['report_id'], 'model_id': model['model_id'],
                        'metric_id': worker.state['report_metrics'][0]['id'],
                        'passed': check['passed'], 'groups': len(actual)})
        print(json.dumps(results[-1]), flush=True)
        if not check['passed']:
            raise ValueError('Mosaic-backed dashboard differs from independent SQL')
        if args.publish_to_own_library:
            from mstrio.project_objects.dashboard import Dashboard
            conn = connection(settings)
            try:
                Dashboard(conn, id=worker.state['dashboard_id']).publish()
                worker.state['own_library_published'] = True
                worker.checkpoint()
            finally:
                conn.close()
    if len({r['metric_id'] for r in results}) != 1:
        raise ValueError('Dashboards do not share one semantic metric identity')
    report = {'passed': True, 'consumes_mosaic_model': True, 'shared_metric_identity_verified': True,
              'browser_used': False, 'dashboard_visual_type': 'native grid',
              'source_table': semantic['namespace'] + '.' + semantic['table'],
              'tableau_parity_verified': False, 'results': results}
    (args.output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()

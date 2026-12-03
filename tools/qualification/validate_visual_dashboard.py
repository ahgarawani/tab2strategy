"""Reconcile persisted chart values with independent physical-row references."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sys

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.adapters.settings import worker_settings as load_settings
from service.adapters.strategy_sdk import connect as connection
from service.adapters.strategy_dashboard import GridDeployment
from service.adapters.strategy_visual_validation import query_charts
from service.adapters.stress_validation import evaluate
from service.application.reconciliation import compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deployment', type=Path, required=True)
    args = parser.parse_args()
    root = args.deployment
    plan = json.loads((root / 'dashboard_plan.json').read_text())
    ir = json.loads((root / 'source_ir.json').read_text())
    if ir['source_sha256'] != plan['source_sha256']:
        raise ValueError('Source IR and deployment plan differ')
    settings = load_settings()
    source = plan['report_source']
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                          dbname=settings.get('PGDATABASE', 'stc_poc'),
                          user='poc_migration_ro', password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            cursor.execute(sql.SQL('SELECT * FROM {}.{}').format(
                sql.Identifier(source['namespace']), sql.Identifier(source['table'])))
            columns = [c.name for c in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    references = evaluate(ir, plan, rows)
    conn = connection(settings)
    try:
        worker = GridDeployment(conn, plan, root)
        key = plan['attribute']['column']
        frame = query_charts(worker, key)
        out = root / 'validation'
        out.mkdir(exist_ok=True)
        checks = {}
        for metric in plan['metrics']:
            name, token = metric['name'], metric['column_name']
            actual, expected = out / (token + '_strategy.csv'), out / (token + '_python.csv')
            for path, values in [(actual, frame[[key, name]].itertuples(index=False, name=None)),
                                 (expected, ((r['group_key'], r[name]) for r in references))]:
                with path.open('w', newline='') as stream:
                    writer = csv.writer(stream)
                    writer.writerow([key, name])
                    writer.writerows(values)
            tolerance = Decimal(0) if metric['rule'] == 'physical_count_v1' else Decimal('0.000001')
            checks[name] = compare(actual, expected, [key], tolerance)
        passed = bool(checks) and all(c['passed'] for c in checks.values())
        report = {'passed': passed, 'source_tableau_equivalence_verified': False,
                  'checked_at': datetime.now(timezone.utc).isoformat(),
                  'scope': 'Persisted genuine Strategy charts vs independent raw-row reference; no visual parity claim',
                  'source_sha256': plan['source_sha256'], 'plan_sha256': plan['plan_sha256'],
                  'metric_checks': checks}
        worker.save('validation/reconciliation.json', report)
        worker.state['visualization_reconciliation_passed'] = passed
        worker.checkpoint()
        print(json.dumps(report, indent=2))
        if not passed:
            raise SystemExit(2)
    finally:
        conn.close()


if __name__ == '__main__':
    main()

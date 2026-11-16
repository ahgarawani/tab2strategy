"""Create a persistent native grid from one bounded Tableau worksheet."""
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from service.strategy_dashboard import plan_grid, plan_sql_projection, GridDeployment
from service.strategy_model import require
from strategy_preflight import load_settings, connection


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--deployment', type=Path, required=True)
    p.add_argument('--worksheet', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--commit', action='store_true')
    p.add_argument('--report-mode', choices=['mosaic', 'sql-projection'], default='mosaic')
    args = p.parse_args()
    model = json.loads((args.deployment / 'deployment.json').read_text())
    ir = json.loads((args.deployment / 'source/workbook_ir.json').read_text())
    settings = load_settings(); conn = connection(settings)
    try:
        folders = require(conn.get(endpoint='/api/folders/myPersonalObjects'), {200}).json()
        folder = next(f['id'] for f in folders if f['name'] == 'My Dashboards')
        report_folder = next(f['id'] for f in folders if f['name'] == 'My Objects')
        plan = plan_grid(ir, model, args.worksheet, folder)
        if args.report_mode == 'sql-projection':
            semantic_plan = json.loads((args.deployment / 'plan.json').read_text())
            plan = plan_sql_projection(plan, semantic_plan, ir)
        worker = GridDeployment(conn, plan, args.output)
        if not args.commit:
            print(json.dumps({'plan': plan, 'committed': False}, indent=2)); return
        if args.report_mode == 'mosaic' and (not model.get('published') or not model.get('query_verified') or not model.get('reconciliation_passed')):
            raise ValueError('This adapter requires a published, queried and reconciled in-memory model')
        if args.report_mode == 'sql-projection':
            path = '/api/projects/' + settings['STRATEGY_PROJECT_ID'] + '/datasources'
            current = require(conn.get(endpoint=path), {200}).json()
            items = current.get('datasources', current.get('dataSources', [])) if isinstance(current, dict) else current
            did = plan['report_source']['datasource_id']
            if did not in {d['id'] for d in items}:
                worker.request('patch', path, {200}, json={'operationList': [{'op': 'add', 'path': '/id', 'value': did}]})
            worker.state['project_datasource_association_verified'] = True
            worker.checkpoint()
        worker.build(report_folder)
    finally:
        conn.close()
    conn = connection(settings)
    try:
        worker.conn = conn
        worker.verify()
        print(json.dumps(worker.state, indent=2))
    finally:
        conn.close()


if __name__ == '__main__': main()

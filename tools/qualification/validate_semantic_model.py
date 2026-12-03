"""Validate a committed semantic model against independent physical-row aggregation."""
import argparse,csv,json,sys
from pathlib import Path
from decimal import Decimal
import psycopg
from psycopg import sql
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from service.adapters.settings import worker_settings as load_settings
from service.adapters.strategy_sdk import connect as connection
from service.adapters.strategy_query import query_model
from service.adapters.stress_validation import evaluate
from service.application.reconciliation import compare


def main():
    p=argparse.ArgumentParser();p.add_argument('--deployment',type=Path,required=True);p.add_argument('--group',required=True);args=p.parse_args()
    out=args.deployment/'validation'/args.group;out.mkdir(parents=True,exist_ok=True)
    plan=json.loads((args.deployment/'plan.json').read_text());state=json.loads((args.deployment/'deployment.json').read_text());ir=json.loads((args.deployment/'source/workbook_ir.json').read_text())
    attr=next(a for a in plan['attributes'] if a['column']==args.group)
    settings=load_settings();conn=connection(settings)
    try:actual=query_model(conn,state,args.group,out)
    finally:conn.close()
    with psycopg.connect(host='127.0.0.1',port=settings.get('PGHOST_PORT','54329'),dbname=settings.get('PGDATABASE','stc_poc'),user='poc_migration_ro',password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cur:
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            cur.execute(sql.SQL('SELECT * FROM {}.{}').format(sql.Identifier(plan['namespace']),sql.Identifier(plan['table'])))
            columns=[c.name for c in cur.description];rows=[dict(zip(columns,r)) for r in cur.fetchall()]
    refs=evaluate(ir,{'attribute':attr,'fixed_filters':[],'metrics':plan['metrics']},rows)
    checks={}
    for i,metric in enumerate(plan['metrics']):
        name=metric['name'];a=out/f'metric_{i}_target.csv';b=out/f'metric_{i}_reference.csv'
        for path,values in [(a,actual[[args.group,name]].itertuples(index=False,name=None)),(b,((r['group_key'],r[name]) for r in refs))]:
            with path.open('w',newline='') as f:w=csv.writer(f);w.writerow([args.group,name]);w.writerows(values)
        tolerance=Decimal(0) if metric['source_formula'].strip().upper().startswith('COUNT(') else Decimal('0.000001')
        checks[name]=compare(a,b,[args.group],tolerance)
    passed=bool(checks) and all(c['passed'] for c in checks.values())
    report={'passed':passed,'source_sha256':plan['source_sha256'],'plan_sha256':plan['plan_sha256'],'model_id':state['model_id'],'group':args.group,
            'scope':'Actual genuine Mosaic model vs independent raw physical-row reference; not dashboard or Tableau parity','metrics':checks}
    (out/'reconciliation.json').write_text(json.dumps(report,indent=2)+'\n')
    state['query_verified']=True;state['reconciliation_passed']=passed
    (args.deployment/'deployment.json').write_text(json.dumps(state,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    if not passed:raise SystemExit(2)


if __name__=='__main__':main()

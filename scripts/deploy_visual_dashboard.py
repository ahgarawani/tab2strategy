"""Build a two-metric native dataset/dashboard; chart UI authoring is separate."""
import argparse,json,sys
from pathlib import Path
import psycopg
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from service.dashboard_translation import plan_dashboard
from service.strategy_dashboard import GridDeployment
from service.strategy_model import require
from strategy_preflight import load_settings,connection


def main():
 p=argparse.ArgumentParser();p.add_argument('--path',type=Path,required=True);p.add_argument('--dashboard',required=True)
 p.add_argument('--output',type=Path,required=True);p.add_argument('--target-name');p.add_argument('--commit',action='store_true');args=p.parse_args()
 settings=load_settings();conn=connection(settings)
 try:
  folders=require(conn.get(endpoint='/api/folders/myPersonalObjects'),{200}).json()
  folder=next(f['id'] for f in folders if f['name']=='My Dashboards');reports=next(f['id'] for f in folders if f['name']=='My Objects')
  plan,ir=plan_dashboard(args.path,args.dashboard,settings['STRATEGY_WAREHOUSE_DATASOURCE_ID'],folder,args.target_name)
  worker=GridDeployment(conn,plan,args.output);worker.save('source_ir.json',ir)
  if not args.commit:print(json.dumps(plan,indent=2));return
  source=plan['report_source']
  with psycopg.connect(host='127.0.0.1',port=settings.get('PGHOST_PORT','54329'),dbname=settings.get('PGDATABASE','stc_poc'),
                       user='poc_migration_ro',password=settings['POC_READER_PASSWORD']) as pg:
   with pg.cursor() as cur:
    cur.execute('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s',
                (source['namespace'],source['table']));types=dict(cur.fetchall())
  for metric in plan['metrics']:
   for column in metric['required_timestamp_columns']:
    if types.get(column)!='timestamp without time zone':raise ValueError('Duration conversion requires verified timestamp without time zone inputs')
  worker.state['physical_timestamp_types_verified']=True
  association='/api/projects/'+settings['STRATEGY_PROJECT_ID']+'/datasources'
  current=require(conn.get(endpoint=association),{200}).json()['datasources']
  if source['datasource_id'] not in {d['id'] for d in current}:
   worker.request('patch',association,{200},json={'operationList':[{'op':'add','path':'/id','value':source['datasource_id']}]})
  worker.state['project_datasource_association_verified']=True;worker.checkpoint();worker.build(reports)
 finally:conn.close()
 conn=connection(settings)
 try:
  worker.conn=conn
  definition=require(conn.get(endpoint='/api/v2/dossiers/'+worker.state['dashboard_id']+'/definition'),{200}).json()
  visuals=[v for ch in definition['chapters'] for pg in ch['pages'] for v in pg.get('visualizations',[])]
  if len(visuals)==1:worker.verify()
  else:
   from service.strategy_visual_validation import query_charts
   query_charts(worker,plan['attribute']['column'])
  print(json.dumps({'dashboard_id':worker.state['dashboard_id'],'report_id':worker.state['report_id'],'metrics':[m['name'] for m in plan['metrics']]},indent=2))
 finally:conn.close()


if __name__=='__main__':main()

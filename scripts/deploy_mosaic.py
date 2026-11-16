"""Deploy a source-derived semantic subset; all exceptions remain in the journal."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from service.strategy_deploy import plan_model,Deployment,verify_existing,guard_existing_plan
from service.strategy_model import require
from strategy_preflight import load_settings,connection

def main():
 p=argparse.ArgumentParser();p.add_argument('--path',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
 p.add_argument('--serve-mode',choices=['connect_live','in_memory'],default='connect_live');p.add_argument('--pipeline-cache',type=Path);p.add_argument('--commit',action='store_true');p.add_argument('--publish',action='store_true')
 p.add_argument('--review-overlay',type=Path);p.add_argument('--experimental-numeric',action='store_true',help='Opt-in live numeric aggregates; require independent vendor reconciliation before acceptance')
 p.add_argument('--publish-timeout',type=int,default=1800,help='Publication polling deadline in seconds');args=p.parse_args()
 if args.publish_timeout<=0:p.error('--publish-timeout must be positive')
 if args.publish and not args.commit:p.error('--publish requires --commit')
 from service.migration import run
 settings=load_settings();conn=connection(settings)
 try:
  folders=require(conn.get(endpoint='/api/folders/myPersonalObjects'),{200}).json()
  folder=next(x['id'] for x in folders if x['name']=='My Objects')
  overlay=json.loads(args.review_overlay.read_text()) if args.review_overlay else None
  plan=plan_model(args.path,settings['STRATEGY_WAREHOUSE_DATASOURCE_ID'],folder,serve_mode=args.serve_mode,
                  naming_overrides=overlay,experimental_numeric=args.experimental_numeric)
  if not args.commit:plan['name']+='_Contract'
  guard_existing_plan(args.output,plan)
  run(args.path,args.output/'source','PG_STC_POC')
  from mstrio.project_objects.mosaic_model import list_mosaic_models
  existing=[x for x in list_mosaic_models(conn,name=plan['name'],to_dictionary=True) if x['name']==plan['name']]
  worker=Deployment(conn,plan,args.output)
  if existing:
   if len(existing)!=1:raise RuntimeError('Ambiguous target model name')
   saved=json.loads((args.output/'deployment.json').read_text())
   if saved['model_id']!=existing[0]['id']:raise RuntimeError('Existing model ID differs from local journal')
   verify_existing(conn,plan,saved,args.output)
   worker.state=saved
   worker.state['reused_existing_model']=True
   worker.checkpoint()
  else:
   worker.build(commit=args.commit,pipeline_cache=args.pipeline_cache)
  if args.publish:worker.publish(timeout=args.publish_timeout)
  print(json.dumps({'model_id':worker.state['model_id'],'committed':worker.state['committed'],
                    'publish_requested':worker.state.get('publish_requested',False),
                    'attributes':len(worker.state['attributes']),'metrics':len(worker.state['metrics'])},indent=2))
 finally:conn.close()
if __name__=='__main__':main()

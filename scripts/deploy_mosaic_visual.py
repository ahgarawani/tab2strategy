"""Create a genuine native bar dataset bound to a required Mosaic model; no SQL fallback."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from service.mosaic_visual import plan_mosaic_visual
from service.strategy_dashboard import GridDeployment
from service.strategy_model import require
from strategy_preflight import load_settings, connection


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--deployment',type=Path,required=True)
    p.add_argument('--worksheet',required=True);p.add_argument('--source-dashboard',required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--target-name')
    p.add_argument('--commit',action='store_true');args=p.parse_args()
    model=json.loads((args.deployment/'deployment.json').read_text())
    semantic=json.loads((args.deployment/'plan.json').read_text())
    if semantic.get('serve_mode')!='in_memory':
        raise ValueError('This consumer requires a published in-memory model')
    ir=json.loads((args.deployment/'source/workbook_ir.json').read_text())
    if not all(model.get(k) for k in ('committed','published','query_verified','reconciliation_passed')):
        raise ValueError('Qualify the required cached Mosaic model first')
    c=connection(load_settings())
    try:
        folders=require(c.get(endpoint='/api/folders/myPersonalObjects'),{200}).json()
        ids={f['name']:f['id'] for f in folders}
        plan=plan_mosaic_visual(ir,model,args.worksheet,args.source_dashboard,ids['My Dashboards'],args.target_name)
        worker=GridDeployment(c,plan,args.output);worker.save('source_ir.json',ir)
        if not args.commit:
            print(json.dumps(plan,indent=2));return
        worker.build(ids['My Objects'])
        definition=require(c.get(endpoint='/api/v2/dossiers/'+worker.state['dashboard_id']+'/definition'),{200}).json()
        if {d['id'] for d in definition['datasets']}!={worker.state['report_id']}:
            raise ValueError('Saved dashboard does not reference its planned report')
        # Library's dataset is the saved report; that report must reference the
        # model and retain its attribute/metric IDs. Verify the entire chain.
        report=require(c.get(endpoint='/api/model/reports/'+worker.state['report_id'],
                             params={'showExpressionAs':'tree'}),{200}).json()
        worker.bind_report(report)
        worker.state['required_mosaic_dependency_verified']=True;worker.checkpoint()
        print(json.dumps({'dashboard_id':worker.state['dashboard_id'],'model_id':model['model_id'],'consumes_mosaic_model':True},indent=2))
    finally:c.close()

if __name__=='__main__':main()

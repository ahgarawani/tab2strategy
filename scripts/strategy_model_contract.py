"""Prepare a model contract plan, optionally execute and discard it in the trial."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from service.strategy_model import model_plan,contract_test
from strategy_preflight import load_settings,connection


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--path',type=Path,required=True)
    p.add_argument('--execute',action='store_true',help='Create model inside changeset and discard; never commit/publish')
    args=p.parse_args()
    settings=load_settings();conn=connection(settings)
    out=ROOT/'outputs/strategy_contract';out.mkdir(exist_ok=True)
    try:
        response=conn.get(endpoint='/api/folders/myPersonalObjects');response.raise_for_status()
        folder=next(f['id'] for f in response.json() if f['name']=='My Objects')
        plan=model_plan(args.path,folder)
        (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
        if args.execute:
            try:result=contract_test(conn,plan)
            except Exception as exc:
                result={'scope':plan['scope'],'passed':False,'error_type':type(exc).__name__}
                (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                raise
            (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps(result,indent=2))
        else:print('Prepared outputs/strategy_contract/plan.json; no objects created.')
    finally:conn.close()

if __name__=='__main__':main()

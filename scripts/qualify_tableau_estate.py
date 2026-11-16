"""Open each candidate in real Desktop and retain an initial-view crosstab/image.

Intentionally reports PARTIAL execution: one rendered worksheet does not validate
all worksheet/dashboard interactions. No AI, undocumented backend calls or fake
Tableau exports. Credentials are read only inside the Windows reader sign-in helper.
"""
import argparse,csv
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import time
from tableau_desktop import open_workbook,authenticate_reader,inspect,capture,crosstab,INIT
from windows_bridge import powershell
ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--estate',type=Path,required=True);p.add_argument('--workbook');args=p.parse_args()
    estate=args.estate.resolve();manifest=json.loads((estate/'source_manifest.json').read_text());results=[]
    prior_path=estate/'desktop_qualification.json'
    if args.workbook and prior_path.exists():results=[r for r in json.loads(prior_path.read_text())['results'] if r.get('source_file') not in [str((estate/w['path']).relative_to(ROOT)) for w in manifest['workbooks'] if w['id']==args.workbook]]
    for workbook in manifest['workbooks']:
        if args.workbook and workbook['id']!=args.workbook:continue
        path=estate/workbook['path'];digest=sha256(path.read_bytes()).hexdigest()
        output=ROOT/'outputs/source_validation'/digest;output.mkdir(parents=True,exist_ok=True)
        result={'source_sha256':digest,'source_file':str(path.relative_to(ROOT)),'vendor':'Genuine Tableau Desktop 2026.3',
                'status':'pending','exports_verified':False,'scope':'Initial active worksheet only; full workbook, dashboards and interactions remain unverified',
                'started_at':datetime.now(timezone.utc).isoformat()}
        print('Opening '+workbook['id'],flush=True)
        try:
            open_workbook(path)
            deadline=time.monotonic()+45
            while True:
                if time.monotonic()>deadline:raise TimeoutError('Native load/sign-in deadline exceeded')
                try:
                    raw=inspect()
                    info=json.loads(raw) if raw else None
                except (RuntimeError,json.JSONDecodeError):
                    time.sleep(.5);continue
                if not info:time.sleep(.5);continue
                windows=info if isinstance(info,list) else [info]
                if not any(path.stem in w['name'] for w in windows):
                    time.sleep(.5);continue
                if any('Unable to complete action'==c['name'] for w in windows for c in w['children']):raise ValueError('Vendor load error')
                if any(c['name']=='Sign In' for w in windows for c in w['children']):
                    authenticate_reader();time.sleep(1);continue
                if any(path.stem in w['name'] for w in windows):break
                if time.monotonic()>deadline:raise TimeoutError('Matching native workbook not available')
                time.sleep(.5)
            time.sleep(1)
            crosstab(output/'initial_view.tsv')
            with (output/'initial_view.tsv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f,delimiter='\t'))
            if len(rows)<2:raise ValueError('Native export contains no records')
            capture(output/'initial_view.png')
            result.update(status='partial_execution',exports_verified=False,initial_view_exported=True,
                          exported_rows=len(rows)-1,source_load_verified=True,
                          artifacts={p.name:sha256(p.read_bytes()).hexdigest() for p in output.iterdir() if p.suffix in ('.png','.tsv')})
            print(workbook['id']+': genuine initial worksheet exported, '+str(len(rows)-1)+' rows',flush=True)
        except Exception as error:
            result.update(status='load_or_export_failed',error_type=type(error).__name__)
            if isinstance(error,ValueError):result['error_detail']=str(error)
            print(workbook['id']+': '+type(error).__name__,flush=True)
        result['completed_at']=datetime.now(timezone.utc).isoformat()
        (output/'attestation.json').write_text(json.dumps(result,indent=2)+'\n');results.append(result)
        # Close only the latest workbook created by this sequential run. Generated
        # files have not been edited through the UI; retain on-disk definitions.
        try:powershell(INIT+r'''$p.CloseMainWindow()|Out-Null;'Closed qualification workbook' ''',timeout=10)
        except Exception:pass
    (estate/'desktop_qualification.json').write_text(json.dumps({'results':results,
        'full_workbook_parity_verified':False,'runtime':'Deterministic Windows UI Automation and native Tableau menus'},indent=2)+'\n')
    if any(r['status']!='partial_execution' for r in results):raise SystemExit(2)


if __name__=='__main__':main()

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
from tableau_desktop import open_workbook,authenticate_reader,inspect,capture,crosstab,quote,INIT
from windows_bridge import powershell
ROOT=Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--estate', type=Path, required=True)
    parser.add_argument('--workbook', action='append', help='Workbook ID, repeat for a subset')
    args = parser.parse_args()
    estate = args.estate.resolve()
    manifest = json.loads((estate/'source_manifest.json').read_text())
    selected = [workbook for workbook in manifest['workbooks']
                if not args.workbook or workbook['id'] in args.workbook]
    if args.workbook and set(args.workbook) != {workbook['id'] for workbook in selected}:
        parser.error('Unknown workbook selection')
    prior_path = estate/'desktop_qualification.json'
    results = []
    if args.workbook and prior_path.exists():
        selected_paths = {str((estate/workbook['path']).relative_to(ROOT)) for workbook in selected}
        results = [record for record in json.loads(prior_path.read_text())['results']
                   if record['source_file'] not in selected_paths]
    for workbook in selected:
        path=estate/workbook['path'];digest=sha256(path.read_bytes()).hexdigest()
        if digest != workbook['sha256']:
            raise ValueError(f'Source revision changed for {workbook["id"]}')
        output=ROOT/'outputs/source_validation'/digest;output.mkdir(parents=True,exist_ok=True)
        if (output/'attestation.json').exists():
            archive = output/'attempts'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
            archive.mkdir(parents=True)
            for filename in ('attestation.json', 'initial_view.tsv', 'initial_view.png'):
                if (output/filename).is_file():
                    (output/filename).rename(archive/('prior_'+filename))
        result={'source_sha256':digest,'source_file':str(path.relative_to(ROOT)),'vendor':'Genuine Tableau Desktop 2026.3',
                'status':'pending','exports_verified':False,'scope':'Initial active worksheet only; full workbook, dashboards and interactions remain unverified',
                'started_at':datetime.now(timezone.utc).isoformat()}
        print('Opening '+workbook['id'],flush=True)
        matching_window=False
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
                windows = [window for window in windows if isinstance(window, dict)]
                matching = [window for window in windows
                            if (window.get('name') or '').startswith('Tableau - '+path.stem+' -')]
                matching_window = bool(matching)
                controls = [control for window in matching or windows for control in window.get('children') or []
                            if isinstance(control, dict) and isinstance(control.get('name'), str)]
                if any('The following will be removed' in c['name'] for c in controls):
                    raise ValueError('Tableau requested repairs to generated workbook')
                if not matching_window:
                    time.sleep(.5);continue
                if any(c['name']=='Unable to complete action' for c in controls):
                    raise ValueError('Vendor load error')
                if any(c['name']=='Sign in to reconnect' for c in controls):
                    authenticate_reader();time.sleep(1);continue
                break
            time.sleep(1)
            capture(output/'initial_view.png')
            crosstab(output/'initial_view.tsv')
            with (output/'initial_view.tsv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f,delimiter='\t'))
            if len(rows)<2:raise ValueError('Native export contains no records')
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
        if matching_window:
            try:powershell(INIT+
                "$prefix="+quote('Tableau - '+path.stem+' -')+
                "; if($p.MainWindowTitle.StartsWith($prefix)) {$p.CloseMainWindow()|Out-Null}",timeout=10)
            except (RuntimeError,TimeoutError):pass
        prior_path.write_text(json.dumps({'results':results, 'full_workbook_parity_verified':False,
            'runtime':'Deterministic Windows UI Automation and native Tableau menus'},indent=2)+'\n')
    selected_paths = {str((estate/workbook['path']).relative_to(ROOT)) for workbook in selected}
    if any(r['status']!='partial_execution' for r in results if r['source_file'] in selected_paths):
        raise SystemExit(2)


if __name__=='__main__':main()

"""Durable CLI pipeline over the existing real vendor adapters; offline plans never deploy."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import csv
import fcntl
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

from .migration import run as extract, AGGREGATE, IDENTIFIER
from .dashboard_translation import plan_dashboard, plan_visual_dashboard
from .strategy_deploy import plan_model
from .console import credentials
from .strategy_sdk import library_base


class PipelineError(ValueError): pass


def now(): return datetime.now(timezone.utc).isoformat()
def digest(path): return sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text())
def write(path, value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(value,indent=2)+'\n');temp.replace(path)


@contextmanager
def locked(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'.lock').open('a') as stream:
        try: fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise PipelineError('Another process is using this run. Inspect its status; do not start a second writer.') from None
        try: yield
        finally: fcntl.flock(stream,fcntl.LOCK_UN)


STAGES = {
 'extract': ('Extract workbook', 'Read Tableau definitions and generate the canonical IR; local files only.'),
 'model': ('Deploy Mosaic model', 'Create, commit and publish a cached model in real Strategy.'),
 'model-check': ('Reconcile Mosaic', 'Query the model and compare it with PostgreSQL and supplied Tableau references.'),
 'dashboard': ('Create target dashboard', 'Create persistent report/dashboard objects with explicit source bindings.'),
 'visual': ('Author native chart(s)', 'Use the headless Library editor, then save and reopen the result.'),
 'dashboard-check': ('Reconcile saved charts', 'Verify persisted metric bindings and compare actual chart values with references.')}


class Pipeline:
    def __init__(self, root, console, runner=None):
        self.root=Path(root).resolve();self.console=console;self.runner=runner or self.execute
        self.runs=self.root/'outputs/runs'

    def path(self, value):
        p=Path(value).expanduser();return (self.root/p).resolve() if not p.is_absolute() else p.resolve()

    def folder(self, name):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}',name):
            raise PipelineError('Run names use 1–64 letters, digits, underscores or hyphens.')
        return self.runs/name

    def load(self, name):
        folder=self.folder(name)
        if not (folder/'run.json').exists():raise PipelineError(f'Unknown run {name!r}. Use ./migrate runs to list available runs.')
        if not (folder/'spec.json').exists():raise PipelineError('This source plan was rejected. Inspect its IR/exceptions and create a new named plan after correcting the source.')
        return folder,read(folder/'spec.json'),self.state(name)

    def state(self,name):
        folder=self.folder(name)
        if not (folder/'run.json').exists():raise PipelineError(f'Unknown run {name!r}. Use ./migrate runs to list available runs.')
        state=read(folder/'run.json');state['target_lifecycle']=self.lifecycle(folder)
        state['target']=self.target_details(folder)
        return state

    def target_details(self,folder):
        details={}
        for path,keys in [(folder/'model/deployment.json',['model_id']),
                          (folder/'dashboard/dashboard.json',['dashboard_id','report_id','library_url'])]:
            if path.exists():
                data=read(path);details.update({k:data[k] for k in keys if data.get(k)})
        values=credentials(self.root)
        if 'library_url' not in details and re.fullmatch(r'[A-Fa-f0-9]{32}',details.get('dashboard_id','')):
            try:
                details['library_url']=library_base(values['STRATEGY_LIBRARY_URL'])+'/app/'+values['STRATEGY_PROJECT_ID']+'/'+details['dashboard_id']
            except (ValueError,KeyError):pass
        return details

    def lifecycle(self,folder):
        ledger=self.root/'outputs/cleanup/retirement_results.json'
        retired={e['id'] for e in (read(ledger).get('events',[]) if ledger.exists() else []) if e.get('deleted')}
        for path,key in [(folder/'model/deployment.json','model_id'),(folder/'dashboard/dashboard.json','dashboard_id')]:
            if path.exists() and read(path).get(key) in retired:return 'retired'
        return 'retained_evidence_only'

    def summaries(self):
        return [{**read(p),'target_lifecycle':self.lifecycle(p.parent)} for p in sorted(self.runs.glob('*/run.json'))]

    def plan(self, source, name, dashboard=None, worksheet=None, route='mosaic', validation=None,
             tableau_export=None, target_name=None, preserve_colors=False, publish=True):
        if route not in ('mosaic','sql'):raise PipelineError('Route must be mosaic or sql.')
        source=self.path(source)
        if not source.is_file() or source.suffix.lower() not in ('.twb','.twbx'):
            raise PipelineError('Select an existing native .twb or .twbx workbook.')
        folder=self.folder(name)
        with locked(folder):
            if (folder/'run.json').exists():raise PipelineError(f'Run {name!r} already exists. Use resume, or select a new --name for a new source revision.')
            # Keep rejected planning attempts visible instead of labeling them migrated.
            source_copy=folder/'source'/('workbook'+source.suffix.lower());source_copy.parent.mkdir(exist_ok=True)
            shutil.copyfile(source,source_copy)
            state={'name':name,'status':'planning','created_at':now(),'updated_at':now(),
                   'route':route,'source':str(source),'source_sha256':digest(source_copy),
                   'full_migration_verified':False,'stages':[]}
            write(folder/'run.json',state)
            try:
                extract(source_copy,folder/'extraction','PG_STC_POC')
                ir=read(folder/'extraction/workbook_ir.json')
                state['source_file_sha256']=state['source_sha256']
                state['source_sha256']=ir['source_sha256']
                dashboards=[d['name'] for d in ir['dashboards']]
                if dashboard is None and len(dashboards)==1:dashboard=dashboards[0]
                if dashboard not in dashboards:raise PipelineError('Choose --dashboard from: '+', '.join(dashboards))
                # Placeholder GUIDs are used only to invoke pure local planners.
                # Their outputs are previews; real scripts resolve all target IDs again.
                planner=plan_visual_dashboard if route=='mosaic' else plan_dashboard
                effective_name=target_name or f'{dashboard} - {name}'
                if (not effective_name.strip() or len(effective_name)>240
                        or any(c in effective_name for c in '\\"[]')
                        or any(ord(c)<32 for c in effective_name)):
                    raise PipelineError('Set --target-name to a nonempty name of at most 240 characters without backslash, double quote or square brackets.')
                visual,_=planner(source_copy,dashboard,'0'*32,'0'*32,effective_name)
                if route=='mosaic':
                    if len(visual['charts'])!=1 or visual.get('fixed_filters'):
                        raise PipelineError('The Mosaic route currently supports one unfiltered native bar. Select a supported dashboard; there is no automatic SQL fallback.')
                    chart=visual['charts'][0]
                    if chart['visualization']!='horizontal_bar':raise PipelineError('The current Mosaic consumer requires a horizontal bar.')
                    if worksheet is None:worksheet=chart['source_worksheet']
                    if worksheet!=chart['source_worksheet']:raise PipelineError('The worksheet must be the selected dashboard\'s single chart.')
                    semantic=plan_model(source_copy,'0'*32,'0'*32,serve_mode='in_memory')
                    accepted={m['source_id'] for m in semantic['metrics']}
                    if chart['metric_source_id'] not in accepted:
                        raise PipelineError('This visual has no qualified cached Mosaic metric. Cached physical text-key COUNT is supported; unsupported rules require review.')
                    write(folder/'planning/model-plan.json',{'preview_only':True,'target_bindings_resolved':False,'plan':semantic})
                    visual.update(target_mode='mosaic',consumes_mosaic_model=True,required_binding='published_mosaic_model',
                                  model_id=None,source_sql=None)
                    visual['limitations']=['Offline source contract only; target IDs are resolved during deployment.',
                                          'Qualified cached Mosaic single bar; no SQL fallback. Full visual/functional/security parity is not established.']
                    visual.pop('plan_sha256',None);visual.pop('name',None)
                    visual['plan_sha256']=sha256(json.dumps(visual,sort_keys=True).encode()).hexdigest()
                    visual['name']=effective_name+' '+visual['plan_sha256'][:8]
                write(folder/'planning/visual-plan.json',{'preview_only':True,'target_bindings_resolved':False,'plan':visual})
                if preserve_colors:
                    from .visual_presentation import requirements
                    presentation=requirements(visual,ir)
                    if any(c['mark_color'] is None for c in presentation['charts']):
                        raise PipelineError('Explicit source mark colors are missing. Set them in Tableau or omit --preserve-colors; no replacement palette was guessed.')
                    write(folder/'planning/presentation-plan.json',presentation)
                if validation and tableau_export:raise PipelineError('Choose --validation or --tableau-export, not both.')
                spec={'schema_version':1,'name':name,'source_original':str(source),'source_snapshot':str(source_copy),
                      'source_sha256':ir['source_sha256'],'source_file_sha256':digest(source_copy),
                      'route':route,'dashboard':dashboard,'worksheet':worksheet,
                      'target_name':effective_name,'preserve_colors':preserve_colors,
                      'publish_to_library':publish,'validation':None,'validation_sha256':None,
                      'validation_inputs':[]}
                if validation:self.attach_profile(folder,spec,self.path(validation))
                elif tableau_export:self.make_profile(folder,spec,ir,visual,self.path(tableau_export))
                if spec['validation']:self.verify_inputs(spec)
                stages=['extract','model','model-check','dashboard','visual','dashboard-check'] if route=='mosaic' else ['extract','dashboard','visual','dashboard-check']
                state.update(status='ready' if spec['validation'] else 'needs_reference',dashboard=dashboard,
                             target_name=spec['target_name'],stages=[{'key':k,'title':STAGES[k][0],
                               'description':STAGES[k][1],'status':'succeeded' if k=='extract' else 'pending'} for k in stages])
                write(folder/'spec.json',spec)
            except Exception as error:
                state.update(status='needs_review',error=self.console.redact(str(error)))
                write(folder/'run.json',state)
                raise
            state['updated_at']=now();write(folder/'run.json',state)
            return state

    def attach_profile(self, folder, spec, profile):
        if not profile.is_file():raise PipelineError('Validation profile not found: '+str(profile))
        content=read(profile)
        if not content.get('tableau_exports'):raise PipelineError('Provide genuine Tableau export references; warehouse-only checks do not qualify this pipeline.')
        # Preserve the profile and each supplied reference at its exact revision.
        inputs=[]
        for i,entry in enumerate(content['tableau_exports'].values()):
            original=self.path(entry['path'])
            if not original.is_file():raise PipelineError(f'Tableau reference missing: {original}. Export the worksheet before running.')
            target=folder/'source'/f'tableau_reference_{i}.tsv';shutil.copyfile(original,target)
            entry['path']=str(target)
            inputs.append({'original':str(original),'snapshot':str(target),'sha256':digest(target)})
        sql_path=self.path(content['reference_sql_file'])
        if not sql_path.is_file():raise PipelineError('Reference SQL file is missing.')
        sql_copy=folder/'source/reference.sql';shutil.copyfile(sql_path,sql_copy);content['reference_sql_file']=str(sql_copy)
        inputs.append({'original':str(sql_path),'snapshot':str(sql_copy),'sha256':digest(sql_copy)})
        target=folder/'source/validation.json';write(target,content)
        spec.update(validation=str(target),validation_sha256=digest(target),validation_inputs=inputs)
        spec['validation_profile_original']={'path':str(profile),'sha256':digest(profile)}

    def make_profile(self, folder, spec, ir, visual, export):
        if spec['route']!='mosaic' or len(visual['metrics'])!=1:
            raise PipelineError('--tableau-export is for the single-COUNT Mosaic exercise; use --validation for other profiles.')
        metric=visual['metrics'][0];match=AGGREGATE.fullmatch(metric['source_formula'].strip())
        if not match or match[1].upper()!='COUNT':raise PipelineError('Automatic reference creation supports direct COUNT only.')
        if not export.is_file():raise PipelineError('Tableau export not found. Use Worksheet > Copy > Crosstab and save a tab-separated UTF-8 file.')
        with export.open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.reader(stream,delimiter='\t'))
        rows=[r for r in rows if r]
        if len(rows)<2 or any(len(r)!=2 for r in rows):raise PipelineError('Expected a two-column Tableau crosstab with a header and data rows.')
        try:
            for row in rows[1:]:Decimal(row[1].replace(',',''))
        except InvalidOperation:raise PipelineError('The crosstab measure must be numeric; remove totals/currency formatting or supply a reviewed validation profile.') from None
        namespace,table=ir['sources'][0]['table'].split('.');key=visual['attribute']['column'];counted=match[2]
        if not all(IDENTIFIER.fullmatch(v) for v in (namespace,table,key,counted)):raise PipelineError('Physical identifiers require a reviewed profile.')
        sql_path=folder/'planning/reference.sql';sql_path.write_text(f'SELECT "{key}", COUNT("{counted}") AS requests FROM "{namespace}"."{table}" GROUP BY "{key}";\n')
        profile={'source_table':namespace+'.'+table,'group_column':key,'filter_context':'All rows; non-distinct non-NULL key COUNT; no filters',
                 'reference_sql_file':str(sql_path),'reference_sql_statement_index':0,'metric_columns':{metric['name']:'requests'},
                 'absolute_tolerances':{'requests':'0'},'tableau_exports':{'requests':{'path':str(export),'header':rows[0]}}}
        path=folder/'planning/generated-validation.json';write(path,profile);self.attach_profile(folder,spec,path)

    def configure(self,name,validation=None,tableau_export=None):
        folder,spec,state=self.load(name)
        with locked(folder):
            if any(s['status']!='pending' for s in state['stages'] if s['key']!='extract'):
                raise PipelineError('Reference changes after deployment starts need a new run; existing evidence must retain its original inputs.')
            if validation and tableau_export:raise PipelineError('Choose one reference input.')
            if validation:self.attach_profile(folder,spec,self.path(validation))
            elif tableau_export:
                ir=read(folder/'extraction/workbook_ir.json');visual=read(folder/'planning/visual-plan.json')['plan']
                self.make_profile(folder,spec,ir,visual,self.path(tableau_export))
            else:raise PipelineError('Supply --validation or --tableau-export.')
            self.verify_inputs(spec)
            state.update(status='ready',updated_at=now());write(folder/'spec.json',spec);write(folder/'run.json',state)
            return state

    def verify_inputs(self,spec):
        for p in [spec['source_snapshot'],spec['source_original']]:
            if not Path(p).is_file() or digest(p)!=spec.get('source_file_sha256',spec['source_sha256']):
                raise PipelineError('The source changed or disappeared. Create a new named plan; this run is tied to the saved source revision.')
        if not spec.get('validation'):raise PipelineError('Reference required. Use ./migrate configure RUN --tableau-export FILE or --validation FILE.')
        if digest(spec['validation'])!=spec['validation_sha256']:raise PipelineError('Validation profile snapshot changed. Create a new run.')
        for item in spec['validation_inputs']:
            if not Path(item['snapshot']).is_file() or digest(item['snapshot'])!=item['sha256']:raise PipelineError('A reference snapshot changed. Create a new run.')
        profile=read(spec['validation']);ir=read(Path(spec['source_snapshot']).parents[1]/'extraction/workbook_ir.json')
        visual=read(Path(spec['source_snapshot']).parents[1]/'planning/visual-plan.json')['plan']
        if (profile['source_table']!=ir['sources'][0]['table'] or profile['group_column']!=visual['attribute']['column']
                or set(profile['metric_columns'])!={m['name'] for m in visual['metrics']}):
            raise PipelineError('Validation profile table, grouping or metrics do not match the selected visual.')
        aliases=set(profile['metric_columns'].values())
        if set(profile['tableau_exports'])!=aliases or set(profile['absolute_tolerances'])!=aliases:
            raise PipelineError('Every visual metric needs a Tableau reference and an explicit tolerance.')

    def commands(self, folder, spec):
        def script(name,*args):return [sys.executable,str(self.root/'scripts'/name),*map(str,args)]
        model=folder/'model';target=folder/'dashboard';source=spec['source_snapshot']
        commands={'model':script('deploy_mosaic.py','--path',source,'--output',model,'--serve-mode','in_memory','--commit','--publish','--publish-timeout','300'),
          'model-check':script('reconcile_mosaic.py','--deployment',model,'--config',spec['validation']),
          'visual':script('author_visual_dashboard.py','--dashboard',target),
          'dashboard-check':script('reconcile_dashboard.py','--dashboard',target,'--config',spec['validation'],'--charts')}
        if spec['publish_to_library']:commands['dashboard-check'].append('--publish-to-own-library')
        if spec['preserve_colors']:commands['visual'].append('--preserve-mark-colors')
        if spec['route']=='mosaic':
            commands['dashboard']=script('deploy_mosaic_visual.py','--deployment',model,'--worksheet',spec['worksheet'],
                  '--source-dashboard',spec['dashboard'],'--target-name',spec['target_name'],'--output',target,'--commit')
        else:
            commands['dashboard']=script('deploy_visual_dashboard.py','--path',source,'--dashboard',spec['dashboard'],
                  '--target-name',spec['target_name'],'--output',target,'--commit')
        return commands

    def reuse_model(self,folder,spec,retired):
        """Reuse one exact, qualified local provenance chain; never guess a remote ID."""
        target=folder/'model'
        if (target/'deployment.json').exists():return
        candidates={}
        paths=list((self.root/'outputs/mosaic').glob('**/deployment.json'))
        paths+=list(self.runs.glob('*/model/deployment.json'))
        for path in paths:
            state=read(path)
            if (path.parent==target or state.get('model_id') in retired
                    or state.get('source_sha256')!=spec['source_sha256']
                    or not all(state.get(k) for k in ('committed','published','query_verified','reconciliation_passed'))):continue
            if any(s.get('status') in ('pending','outcome_unknown') for s in state.get('steps',[])):continue
            prior=read(path.parent/'plan.json')
            if prior.get('serve_mode')!='in_memory':continue
            current=plan_model(spec['source_snapshot'],prior['datasource_id'],prior['folder_id'],serve_mode='in_memory')
            if current['plan_sha256']==state.get('plan_sha256')==prior['plan_sha256']:
                candidates[state['model_id']]=path.parent
        if len(candidates)>1:
            raise PipelineError('Multiple exact qualified models exist. Resolve model provenance before deployment; no semantic identity was chosen automatically.')
        if candidates:
            model_id,source=next(iter(candidates.items()));target.mkdir(exist_ok=True)
            for artifact in source.glob('*.json'):shutil.copyfile(artifact,target/artifact.name)
            write(folder/'model-reuse.json',{'model_id':model_id,'evidence':str(source),
                  'scope':'Exact source/plan and prior qualification; deployment adapter must still verify the real target'})
            self.console.say('Reusing an exact qualified Mosaic model; the adapter will verify its real definition.','info',progress=True)

    def execute(self, command, log, progress):
        """Stream redacted child output to a log; keep terminal output readable."""
        log.parent.mkdir(parents=True,exist_ok=True)
        child=subprocess.Popen(command,cwd=self.root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                               text=True,bufsize=1,start_new_session=True)
        messages=queue.Queue()
        def drain():
            for line in child.stdout:messages.put(line)
            messages.put(None)
        thread=threading.Thread(target=drain,daemon=True);thread.start()
        last=time.monotonic()
        try:
            with log.open('a') as stream:
                while True:
                    try:line=messages.get(timeout=1)
                    except queue.Empty:
                        if time.monotonic()-last>=15:
                            progress('Still running; inspect this run from another terminal for current state.');last=time.monotonic()
                        continue
                    if line is None:break
                    stream.write(self.console.redact(line));stream.flush()
                    if line.startswith(('Browser phase:','UI step:','UI instruction')):progress(line.strip())
            return child.wait()
        except KeyboardInterrupt:
            os.killpg(child.pid,signal.SIGINT)
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGTERM);child.wait()
            raise

    def run(self,name,validate_only=False,until=None,*,only_stage=None,force=False,
            pause_before=(),observer=None):
        folder,spec,state=self.load(name)
        with locked(folder):
            # Reload after acquiring the lock: another writer may have completed
            # between the initial lookup and acquiring this run.
            folder,spec,state=self.load(name)
            self.verify_inputs(spec)
            retired={e['id'] for e in (read(self.root/'outputs/cleanup/retirement_results.json').get('events',[]) if (self.root/'outputs/cleanup/retirement_results.json').exists() else []) if e.get('deleted')}
            for filename,key in [(folder/'model/deployment.json','model_id'),(folder/'dashboard/dashboard.json','dashboard_id')]:
                if filename.exists() and read(filename).get(key) in retired:raise PipelineError('This run references a retired vendor object. Create a new run instead of reviving it.')
            commands=self.commands(folder,spec)
            selected=[s for s in state['stages'] if s['key'] in ('model-check','dashboard-check')] if validate_only else state['stages']
            if only_stage:
                keys=[s['key'] for s in state['stages']]
                if only_stage not in keys or only_stage=='extract':
                    raise PipelineError('Select an executable stage in this route; fork a new run to repeat extraction.')
                predecessors=state['stages'][:keys.index(only_stage)]
                if any(s['status']!='succeeded' for s in predecessors):
                    raise PipelineError('Earlier stages must succeed before executing this stage.')
                selected=[state['stages'][keys.index(only_stage)]]
            if until:
                keys=[s['key'] for s in selected]
                if until not in keys:raise PipelineError('That stage is not part of this route.')
                selected=selected[:keys.index(until)+1]
            if validate_only:
                for path in ([folder/'model/deployment.json'] if spec['route']=='mosaic' else [])+[folder/'dashboard/dashboard.json']:
                    if not path.exists():raise PipelineError('Targets do not exist yet. Run the pipeline before validating.')
                if '--publish-to-own-library' in commands['dashboard-check']:commands['dashboard-check'].remove('--publish-to-own-library')
            pause_request=folder/'debug/pause-request.json'
            if state['status']=='debug_paused' and pause_request.exists():pause_request.unlink()
            state.update(status='running',updated_at=now());write(folder/'run.json',state)
            active_stage=None
            try:
                for stage in selected:
                    if stage['key']=='extract':continue
                    if not validate_only and not force and stage['status']=='succeeded':
                        if stage.get('exit_code',0)!=0:
                            stage.setdefault('attempt_history',[]).append({'prior_failed_exit_code':stage['exit_code'],'scope':'Prior attempt; see retained stage log'})
                            stage['exit_code']=0
                        self.console.say('Already completed: '+stage['title'],'muted',progress=True);continue
                    stops=pause_before() if callable(pause_before) else pause_before
                    if stage['key'] in stops or pause_request.exists():
                        state.update(status='debug_paused',current_stage=stage['key'],updated_at=now())
                        write(folder/'run.json',state)
                        if observer:observer('breakpoint',folder,spec,state,stage)
                        return state
                    active_stage=stage
                    if observer:observer('before',folder,spec,state,stage)
                    if force:
                        # A rerun changes the provenance of every downstream gate.
                        # Preserve journals/attempts; never reset target identities.
                        after=False
                        for downstream in state['stages']:
                            if after:
                                downstream.setdefault('attempt_history',[]).append({**downstream,'attempt_history':[]})
                                downstream.update(status='pending',invalidated_by=stage['key'])
                                for field in ('started_at','finished_at','exit_code','diagnostic','log'):downstream.pop(field,None)
                            if downstream is stage:after=True
                    if stage.get('started_at'):
                        stage.setdefault('attempt_history',[]).append({k:stage[k] for k in ('status','started_at','finished_at','exit_code','diagnostic') if k in stage})
                    for key in ('finished_at','exit_code','diagnostic','invalidated_by'):stage.pop(key,None)
                    stage.update(status='running',started_at=now());state.update(current_stage=stage['key'],updated_at=now());write(folder/'run.json',state)
                    self.console.say(stage['title']+' — '+stage['description'],'title',progress=True)
                    if stage['key']=='model':self.reuse_model(folder,spec,retired)
                    log=folder/'logs'/(stage['key']+'.log')
                    code=self.runner(commands[stage['key']],log,lambda msg:self.console.say(msg,'muted',progress=True))
                    if code:
                        detail=''
                        if log.exists():
                            lines=[line.strip() for line in log.read_text(errors='replace').splitlines() if line.strip()]
                            if lines:detail=self.console.redact(lines[-1])[:800]
                        area=folder/('model' if stage['key']=='model' else 'dashboard')
                        journal=area/('deployment.json' if stage['key']=='model' else 'dashboard.json')
                        vendor_error=area/'last_vendor_error.json'
                        if stage['key'] in ('model','dashboard') and vendor_error.exists() and journal.exists():
                            events=read(journal).get('steps',[])
                            if events and events[-1].get('http_status',0)>=400:
                                error=read(vendor_error);messages=error.get('errors',[error])
                                detail=self.console.redact('; '.join(e.get('message','') for e in messages))[:800] or detail
                        stage.update(status='failed',finished_at=now(),exit_code=code,log=str(log));state.update(status='failed',updated_at=now())
                        stage['diagnostic']=detail
                        write(folder/'run.json',state)
                        if observer:observer('failed',folder,spec,state,stage)
                        raise PipelineError(f'{stage["title"]} stopped (exit {code}). {detail}\nInspect: ./migrate inspect {name} logs --stage {stage["key"]}. Then fix the cause and use ./migrate resume {name}.')
                    stage.update(status='succeeded',finished_at=now(),log=str(log),exit_code=0);stage.pop('diagnostic',None)
                    state['updated_at']=now();write(folder/'run.json',state)
                    if observer:observer('after',folder,spec,state,stage)
                    self.console.say('Passed: '+stage['title'],'good',progress=True)
                state.update(status='succeeded' if all(s['status']=='succeeded' for s in state['stages']) else 'partially_validated' if validate_only else 'awaiting_next_stage',updated_at=now(),current_stage=None,
                    acceptance_note='Configured stages passed. Full visual, functional and security equivalence remains a separate acceptance gate.')
                state['target']=self.target_details(folder)
                write(folder/'run.json',state)
            except KeyboardInterrupt:
                state.update(status='interrupted',updated_at=now())
                for s in state['stages']:
                    if s['status']=='running':s['status']='interrupted'
                write(folder/'run.json',state)
                if observer and active_stage:observer('interrupted',folder,spec,state,active_stage)
                raise PipelineError('Interrupted. Vendor outcomes may need inspection; retained adapter journals guard retries. Use resume after inspection.') from None
            except Exception:
                if state['status']=='running':
                    state.update(status='failed',updated_at=now())
                    for s in state['stages']:
                        if s['status']=='running':s['status']='failed'
                    write(folder/'run.json',state)
                    if observer and active_stage:observer('failed',folder,spec,state,active_stage)
                raise
            return state

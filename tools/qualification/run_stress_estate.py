"""Rule-only estate migration qualification with durable human-review evidence.

Run without --commit to inspect plans/reviews. --commit creates reports/dashboards
and invokes the deterministic headless visual executor. No AI is called at runtime.
"""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import psycopg
from psycopg import sql

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from service.adapters.stage_plans import worker_command
from service.adapters.dashboard_translation import plan_visual_dashboard
from service.adapters.strategy_dashboard import GridDeployment
from service.adapters.strategy_visual_validation import query_charts
from service.adapters.stress_validation import evaluate
from service.application.reconciliation import compare
from service.adapters.strategy_model import require
from service.adapters.migration import normalize
from service.adapters.tableau_xml import parse_workbook
from dataclasses import asdict
from service.adapters.settings import worker_settings as load_settings
from service.adapters.strategy_sdk import connect as connection


def write_csv(path,columns,rows):
    with path.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(columns);w.writerows(rows)


def main():
    p=argparse.ArgumentParser();p.add_argument('--estate',type=Path,default=ROOT/'outputs/stress_estate')
    p.add_argument('--commit',action='store_true');p.add_argument('--dashboard',help='Exact dashboard name, optional subset')
    p.add_argument('--workbook',help='Workbook ID; writes separate summary/review files for independent batch workers')
    p.add_argument('--collect',action='store_true',help='Collect matching retained target results without running vendor operations')
    args=p.parse_args();args.estate=args.estate.resolve();settings=load_settings()
    if args.collect and args.commit:raise ValueError('Collect and commit are separate operations')
    manifest=json.loads((args.estate/'source_manifest.json').read_text())
    if args.workbook and args.workbook not in {w['id'] for w in manifest['workbooks']}:raise ValueError('Unknown workbook ID')
    if args.dashboard and not any(args.dashboard in w['dashboards'] for w in manifest['workbooks']
                                  if not args.workbook or w['id']==args.workbook):raise ValueError('Unknown dashboard selection')
    reports=[];reviews=[];definitions={}
    folders={'My Dashboards':'A'*32,'My Objects':'B'*32}
    if args.collect:
        existing=next((args.estate/'targets').glob('*/*/dashboard_plan.json'),None)
        if existing:folders['My Dashboards']=json.loads(existing.read_text())['folder_id']
    suffix='_'+args.workbook if args.workbook else ''
    if args.workbook and not re.fullmatch('[a-z0-9_]+',args.workbook):raise ValueError('Invalid workbook ID')
    if args.commit:
        conn=connection(settings)
        try:
            folders={f['name']:f['id'] for f in require(conn.get(endpoint='/api/folders/myPersonalObjects'),{200}).json()}
            association='/api/projects/'+settings['STRATEGY_PROJECT_ID']+'/datasources'
            current=require(conn.get(endpoint=association),{200}).json()['datasources']
            if settings['STRATEGY_WAREHOUSE_DATASOURCE_ID'] not in {d['id'] for d in current}:
                raise ValueError('Source datasource not associated with project; use explicit provisioning')
        finally:conn.close()
    def review(wb,dashboard,code,detail,scope='blocks_object'):
        payload={'workbook':wb['id'],'source_sha256':wb['sha256'],'dashboard':dashboard,'code':code,
                 'detail':detail,'scope':scope,'status':'pending_human_review','resolution':None}
        payload['review_id']=sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()[:24]
        reviews.append(payload)
    def save():
        mappings=[]
        for record in reports:
            if not record.get('output'):continue
            journal=ROOT/record['output']/'dashboard.json'
            if not journal.exists():continue
            state=json.loads(journal.read_text())
            if state.get('plan_sha256')!=record['plan_sha256']:continue
            mapped_plan=json.loads((journal.parent/'dashboard_plan.json').read_text())
            for chart in state.get('chart_mappings',[]):
                source_visual=next(c for c in mapped_plan['charts'] if c['source_worksheet']==chart['source_worksheet'])
                mappings.append({'workbook':record['workbook'],'source_sha256':record['source_sha256'],
                                 'source_dashboard':record['dashboard'],'target_dashboard_id':state.get('dashboard_id'),
                                 'target_report_id':state.get('report_id'),'status':record['status'],**chart,
                                 'source_metric_id':source_visual['metric_source_id'],
                                 'source_attribute_id':mapped_plan['attribute']['source_id'],
                                 'target_attribute_id':state['report_attribute']['id'],
                                 'requested_visualization':source_visual['visualization']})
        (args.estate/('object_mappings'+suffix+'.json')).write_text(json.dumps(mappings,indent=2)+'\n')
        summary={'checked_at':datetime.now(timezone.utc).isoformat(),'runtime':'deterministic Python and headless Playwright; no AI',
                 'evidence_mode':'collected_retained' if args.collect else 'live_execution' if args.commit else 'offline_planning',
                 'requested_workbook':args.workbook,'requested_dashboard':args.dashboard,
                 'source_platform_execution_verified':False,'migration_equivalence_verified':False,
                 'workbooks_in_manifest':len(manifest['workbooks']),'dashboard_results':reports,
                 'target_sql_verified':sum(r['status']=='target_sql_verified_source_pending' for r in reports),
                 'target_visuals_sql_verified':sum(r.get('visual_count',0) for r in reports if r['status']=='target_sql_verified_source_pending'),
                 'review_count':len(reviews),'source_generation':'seed-derived candidate; not an independent holdout'}
        (args.estate/('run_summary'+suffix+'.json')).write_text(json.dumps(summary,indent=2)+'\n')
        (args.estate/('review_queue'+suffix+'.json')).write_text(json.dumps(reviews,indent=2)+'\n')
        columns=['review_id','workbook','dashboard','code','scope','status','detail']
        write_csv(args.estate/('review_queue'+suffix+'.csv'),columns,([r.get(c,'') for c in columns] for r in reviews))
        lines=['# Departmental stress execution report','',
               'Evidence mode: '+summary['evidence_mode']+'. Generated source workbooks have not been executed in Tableau.',
               'Target qualification compares actual persisted charts with independent raw-row warehouse references. It does not establish Tableau parity.','',
               f"Verified target dashboards: {summary['target_sql_verified']}; verified target visuals: {summary['target_visuals_sql_verified']}; review findings: {len(reviews)}.",'',
               '| Team workbook | Dashboard | Status | Visuals | Target |',
               '|---|---|---|---:|---|']
        for result in reports:
            label=result['dashboard'].replace('|','\\|')
            link='[Library]('+result['library_url']+')' if result.get('library_url') else '—'
            lines.append('| '+result['workbook']+' | '+label+' | '+result['status']+' | '+str(result.get('visual_count','—'))+' | '+link+' |')
        lines.extend(['','The JSON summary, review CSV, per-target reconciliation, UI evidence and mappings contain the audit details.',
                      'Same-caption metric conflicts are flagged; source definitions remain separate. Formatting normalization and source execution remain open review scopes.',''])
        (args.estate/('REPORT'+suffix+'.md')).write_text('\n'.join(lines))
        return summary
    for wb in manifest['workbooks']:
        if args.workbook and args.workbook!=wb['id']:continue
        path=args.estate/wb['path']
        if sha256(path.read_bytes()).hexdigest()!=wb['sha256']:raise ValueError('Source changed after manifest generation')
        ir=asdict(normalize(parse_workbook(path)))
        review(wb,None,'SOURCE_EXECUTION_PENDING','Candidate not opened/executed in genuine Tableau; SQL-to-target checks cannot establish Tableau parity','blocks_parity_claim')
        review(wb,None,'STYLE_NORMALIZATION','Source team style intent retained as metadata; target automatic tiling/palette/font parity requires review','formatting_gap')
        for field in ir['fields']:
            if field['formula']:
                definitions.setdefault(field['caption'].casefold(),[]).append({
                    'workbook':wb['id'],'source_id':field['id'],'formula':field['formula'],
                    'source_table':ir['sources'][0]['table']})
        for name in wb['dashboards']:
            if args.dashboard and args.dashboard!=name:continue
            record={'workbook':wb['id'],'dashboard':name,'source_sha256':wb['sha256']}
            print('Planning '+name,flush=True)
            try:
                plan,ir=plan_visual_dashboard(path,name,settings['STRATEGY_WAREHOUSE_DATASOURCE_ID'],folders['My Dashboards'],
                                              'STRESS CANDIDATE | '+wb['team']+' | '+name)
            except ValueError as error:
                review(wb,name,'UNSUPPORTED_CONVERSION',str(error))
                reviews[-1]['workbook_risk_flags']=ir['source_risks']
                reviews[-1]['source_ir_path']=str(path.with_suffix('.ir.json'))
                record.update(status='blocked_review',reason=str(error));reports.append(record);save();continue
            slug=re.sub(r'[^a-z0-9]+','_',name.lower()).strip('_')
            output=args.estate/'targets'/wb['id']/slug;output.mkdir(parents=True,exist_ok=True)
            (output/'candidate_plan.json').write_text(json.dumps(plan,indent=2)+'\n')
            (output/'source_ir.json').write_text(json.dumps(ir,indent=2)+'\n')
            record.update(plan_sha256=plan['plan_sha256'],visual_count=len(plan['charts']),
                          output=str(output.relative_to(ROOT)) if output.is_relative_to(ROOT) else str(output))
            if args.collect:
                result_path=output/'target_result.json'
                if result_path.exists():
                    retained=json.loads(result_path.read_text())
                    if retained['source_sha256']==wb['sha256'] and retained['plan_sha256']==plan['plan_sha256']:
                        record=retained
                        if record['status']=='execution_failed_review':review(wb,name,'EXECUTION_FAILED','Retained execution failed; inspect journal and evidence')
                        elif record['status']=='blocked_review':review(wb,name,'DATA_CONTRACT_REVIEW',record['reason'])
                    else:record['status']='stale_result_review'
                else:record['status']='not_executed'
                reports.append(record);save();continue
            if not args.commit:
                record['status']='planned_not_deployed';reports.append(record);save();continue
            try:
                with psycopg.connect(host='127.0.0.1',port=settings.get('PGHOST_PORT','54329'),dbname=settings.get('PGDATABASE','stc_poc'),
                                      user='poc_migration_ro',password=settings['POC_READER_PASSWORD']) as pg:
                    with pg.cursor() as cur:
                        cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                        source=plan['report_source']
                        cur.execute('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s',
                                    (source['namespace'],source['table']));physical=dict(cur.fetchall())
                        for field in ir['fields']:
                            if field['formula']:continue
                            column=field['source_name'].strip('[]');actual=physical.get(column)
                            if not actual:raise ValueError('Physical field missing')
                            if field['datatype']=='string' and actual not in ('text','character varying','character'):raise ValueError('Physical string type differs')
                            if field['datatype'] in ('real','integer','decimal') and actual not in ('numeric','integer','bigint','smallint','double precision','real'):raise ValueError('Physical numeric type differs')
                        for metric in plan['metrics']:
                            for column in metric['required_timestamp_columns']:
                                if physical.get(column)!='timestamp without time zone':raise ValueError('Timestamp semantics require review')
                        cur.execute(sql.SQL('SELECT * FROM {}.{}').format(sql.Identifier(source['namespace']),sql.Identifier(source['table'])))
                        columns=[c.name for c in cur.description];rows=[dict(zip(columns,r)) for r in cur.fetchall()]
                        references=evaluate(ir,plan,rows)
                # Record the independent reference before authoring. No compiled projection SQL is used here.
                (output/'reference_manifest.json').write_text(json.dumps({'source':'Independent Python aggregation over read-only PostgreSQL physical rows',
                    'read_at':datetime.now(timezone.utc).isoformat(),
                    'rows':len(rows),'groups':len(references),'fixed_filters':plan['fixed_filters'],
                    'reference_sha256':sha256(json.dumps(references,default=str,sort_keys=True).encode()).hexdigest()},indent=2)+'\n')
                if not references or any(row['group_key'] is None or not str(row['group_key']).strip()
                                         for row in references):
                    reason = ('Empty source result requires a qualified empty-view contract' if not references else
                              'Null or blank business key requires an explicit mapping')
                    record.update(status='blocked_review', reason=reason)
                    review(wb, name, 'DATA_CONTRACT_REVIEW', reason)
                    (output/'target_result.json').write_text(json.dumps(record,indent=2)+'\n')
                    reports.append(record)
                    save()
                    print(name+': '+record['status'],flush=True)
                    continue
                conn=connection(settings)
                try:
                    worker=GridDeployment(conn,plan,output)
                    worker.state.update(physical_timestamp_types_verified=True,project_datasource_association_verified=True)
                    worker.checkpoint();worker.build(folders['My Objects'], settings.get('STRATEGY_DASHBOARD_TEMPLATE_ID'))
                    record.update(dashboard_id=worker.state['dashboard_id'],report_id=worker.state['report_id'])
                finally:conn.close()
                log=output/'ui_run.log'
                with log.open('w') as stream:
                    run=subprocess.run(worker_command('author_visual_dashboard', '--dashboard', str(output)),
                                       cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,timeout=1200)
                if run.returncode:raise ValueError('Compiled headless UI execution failed; inspect ui_authoring.json')
                conn=connection(settings)
                try:
                    worker=GridDeployment(conn,plan,output)
                    frame=query_charts(worker,plan['attribute']['column'])
                    validation=output/'validation';validation.mkdir(exist_ok=True)
                    checks={}
                    key=plan['attribute']['column']
                    for metric in plan['metrics']:
                        metric_name=metric['name'];token=metric['column_name']
                        actual=validation/(token+'_strategy.csv');expected=validation/(token+'_python.csv')
                        write_csv(actual,[key,metric_name],frame[[key,metric_name]].itertuples(index=False,name=None))
                        write_csv(expected,[key,metric_name],((r['group_key'],r[metric_name]) for r in references))
                        tolerance=Decimal('0') if metric['rule']=='physical_count_v1' else Decimal('0.000001')
                        checks[metric_name]=compare(actual,expected,[key],tolerance)
                    passed=bool(checks) and all(c['passed'] for c in checks.values())
                    ui=json.loads((output/'ui_authoring.json').read_text())
                    passed=passed and ui.get('status')=='saved_and_dom_verified' and ui.get('consumption_reopened') is True
                    reconciliation={'passed':passed,'source_tableau_equivalence_verified':False,
                                    'checked_at':datetime.now(timezone.utc).isoformat(),
                                    'scope':'Actual persisted native charts vs independent raw-row Python reference',
                                    'metric_checks':checks,'source_sha256':wb['sha256'],'plan_sha256':plan['plan_sha256']}
                    worker.save('validation/reconciliation.json',reconciliation)
                    worker.state['visualization_reconciliation_passed']=passed;worker.checkpoint()
                    if not passed:raise ValueError('Target/reference reconciliation failed')
                finally:conn.close()
                record['status']='target_sql_verified_source_pending'
                # Own-library publication makes qualified candidate targets discoverable; no messages sent.
                conn=connection(settings)
                try:
                    from mstrio.project_objects.dashboard import Dashboard
                    from service.adapters.strategy_sdk import library_base
                    Dashboard(conn,id=record['dashboard_id']).publish()
                    record['library_url']=library_base(settings['STRATEGY_LIBRARY_URL'])+'/app/'+settings['STRATEGY_PROJECT_ID']+'/'+record['dashboard_id']
                finally:conn.close()
            except Exception as error:
                record.update(status='execution_failed_review',error_type=type(error).__name__)
                if isinstance(error, ValueError):
                    # Validation errors are local diagnostics; still redact any configured secret.
                    detail=str(error)
                    for key,value in settings.items():
                        if value and re.search('PASSWORD|TOKEN|SECRET|USERNAME',key,re.I):detail=detail.replace(value,'<redacted>')
                    record['validation_error']=detail[:1000]
                # Avoid serializing vendor exceptions that could contain connection/credential details.
                review(wb,name,'EXECUTION_FAILED','Inspect local journal, UI evidence and reconciliation; no automatic semantic or destructive recovery')
                print('Execution failed: '+type(error).__name__,flush=True)
            record['checked_at']=datetime.now(timezone.utc).isoformat()
            (output/'target_result.json').write_text(json.dumps(record,indent=2)+'\n')
            reports.append(record);save()
            print(name+': '+record['status'],flush=True)
    for caption,items in definitions.items():
        variants={(i['source_table'],i['formula']) for i in items}
        if len(variants)>1:
            payload={'workbook':'cross_workbook','source_sha256':None,'dashboard':None,'code':'METRIC_DEFINITION_CONFLICT',
                     'detail':'Same caption has different physical-source/formula definitions; retain separate objects, business owner must choose any consolidation',
                     'caption':caption,'definitions':items,'scope':'blocks_semantic_consolidation','status':'pending_human_review','resolution':None}
            payload['review_id']=sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()[:24];reviews.append(payload)
    summary=save();print(json.dumps(summary,indent=2))
    if args.commit and any(r['status']=='execution_failed_review' for r in reports):raise SystemExit(2)


if __name__=='__main__':main()

"""Execute a live model and compare it with declarative SQL/Tableau references."""
import argparse,csv,json,sys
from decimal import Decimal
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import psycopg
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from service.strategy_query import query_model,normalize_null_key
from service.reconciliation import compare
from strategy_preflight import load_settings,connection


def write_rows(path, columns, rows):
    with path.open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(columns);writer.writerows(rows)


def main():
    p=argparse.ArgumentParser();p.add_argument('--deployment',type=Path,required=True)
    p.add_argument('--config',type=Path,required=True);args=p.parse_args()
    state=json.loads((args.deployment/'deployment.json').read_text())
    plan=json.loads((args.deployment/'plan.json').read_text())
    config=json.loads(args.config.read_text());key=config['group_column']
    if config['source_table']!=plan['namespace']+'.'+plan['table']:
        raise ValueError('Validation profile is for a different physical source')
    from service.migration import IDENTIFIER
    if not IDENTIFIER.fullmatch(key):raise ValueError('Invalid grouping column')
    settings=load_settings();conn=connection(settings);out=args.deployment/'validation'/key
    out.mkdir(parents=True,exist_ok=True)
    try:frame=query_model(conn,state,key,out)
    finally:conn.close()
    if any(m not in frame.columns for m in config['metric_columns']):
        raise ValueError('Requested validation metric is absent from the model')
    frame=frame.rename(columns=config['metric_columns']);frame.to_csv(out/'strategy_raw.csv',index=False)
    sql_path=ROOT/config['reference_sql_file']
    query=sql_path.read_text().split(';')[config['reference_sql_statement_index']].strip()
    with psycopg.connect(host='127.0.0.1',port=settings.get('PGHOST_PORT','54329'),
                          dbname=settings.get('PGDATABASE','stc_poc'),user='poc_migration_ro',
                          password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cur:
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            cur.execute(query);columns=[c.name for c in cur.description];rows=cur.fetchall()
    references=[dict(zip(columns,row)) for row in rows]
    if config.get('null_key_label'):
        frame,references=normalize_null_key(frame,references,key,config['null_key_label'])
    frame.to_csv(out/'strategy.csv',index=False)
    report={'checked_at':datetime.now(timezone.utc).isoformat(),
            'runtime_metric_types':frame.attrs.get('strategy_metric_types',{}),
            'source_sha256':plan['source_sha256'],'model_id':state['model_id'],
            'filter_context':config['filter_context'],'group_column':key,'null_key_label':config.get('null_key_label'),
            'scope':'Deployed semantic subset; unsupported calculations and dashboard operations excluded',
            'metric_columns':config['metric_columns'],
            'validation_profile_sha256':sha256(args.config.read_bytes()).hexdigest(),
            'precision_note':config.get('precision_note'),
            'sql_reference_sha256':sha256(query.encode()).hexdigest(),'sql':{},'tableau':{}}
    for column,tolerance in config['absolute_tolerances'].items():
        actual=out/(column+'_strategy.csv');expected=out/(column+'_sql.csv')
        write_rows(actual,[key,column],frame[[key,column]].itertuples(index=False,name=None))
        write_rows(expected,[key,column],((r[key],r[column]) for r in references))
        report['sql'][column]=compare(actual,expected,[key],Decimal(tolerance))
        if column in config.get('tableau_exports',{}):
            export=config['tableau_exports'][column];source=ROOT/export['path'];normalized=out/(column+'_tableau.csv')
            with source.open(newline='',encoding='utf-8-sig') as f:
                reader=csv.reader(f,delimiter='\t')
                if next(reader)!=export['header']:raise ValueError('Tableau crosstab header differs from profile')
                values=[]
                for row in reader:
                    if not row:continue
                    if len(row)!=2:raise ValueError('Unexpected Tableau crosstab shape')
                    values.append((row[0],row[1].replace(',','')))
            write_rows(normalized,[key,column],values)
            report['tableau'][column]=compare(actual,normalized,[key],Decimal(tolerance))
            report['tableau'][column]['export_sha256']=sha256(source.read_bytes()).hexdigest()
    checks=list(report['sql'].values())+list(report['tableau'].values())
    report['passed']=bool(checks) and all(r['passed'] for r in checks)
    (out/'reconciliation.json').write_text(json.dumps(report,indent=2)+'\n')
    if plan.get('serve_mode','connect_live')=='connect_live':state['publication_status']='not_applicable_connect_live'
    state['query_verified']=True
    state['reconciliation_passed']=report['passed']
    for metric in state['metrics']:
        column=config['metric_columns'].get(metric['name'])
        if column not in report['sql']:
            metric['status']='executed_not_reconciled'
        else:
            passed=report['sql'][column]['passed'] and report['tableau'].get(column,{'passed':True})['passed']
            metric['status']='executed_and_reconciled' if passed else 'executed_reconciliation_failed'
    temporary=args.deployment/'deployment.json.tmp'
    temporary.write_text(json.dumps(state,indent=2)+'\n')
    temporary.replace(args.deployment/'deployment.json')
    print(json.dumps(report,indent=2))
    if not report['passed']:raise SystemExit(2)

if __name__=='__main__':main()

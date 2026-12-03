"""Verify imported snapshot and export SQL references through the reader account."""
import csv
import hashlib
import json
import os
from pathlib import Path
import psycopg

ROOT=Path(__file__).resolve().parents[2]

def main():
    for line in (ROOT/'.env').read_text().splitlines():
        if line and not line.startswith('#') and '=' in line:
            k,v=line.split('=',1);os.environ.setdefault(k,v)
    snapshot=json.loads((ROOT/'outputs/nyc311_snapshot/manifest.json').read_text())
    out=ROOT/'outputs/nyc311_reference';out.mkdir(parents=True,exist_ok=True)
    results={'scope':'PostgreSQL reader references; not vendor results','source_rows':snapshot['rows'],'artifacts':{}}
    with psycopg.connect(host='127.0.0.1',port=os.getenv('PGHOST_PORT','54329'),dbname=os.getenv('PGDATABASE','stc_poc'),user='poc_migration_ro',password=os.environ['POC_READER_PASSWORD']) as conn:
        with conn.cursor() as cur:
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            cur.execute('SELECT count(*),count(DISTINCT unique_key) FROM public_data.nyc311')
            rows,distinct=cur.fetchone()
            if rows!=snapshot['rows'] or rows!=distinct:raise RuntimeError('Snapshot row count/uniqueness failed')
            cur.execute("SELECT has_table_privilege(current_user,'public_data.nyc311','INSERT,UPDATE,DELETE,TRUNCATE')")
            if cur.fetchone()[0]:raise RuntimeError('Reader has write privileges')
            queries=(ROOT/'config/nyc311_validation.sql').read_text().split(';')
            for name,query in zip(['borough','monthly','agency'],queries):
                cur.execute(query)
                records=cur.fetchall();columns=[c.name for c in cur.description]
                path=out/f'{name}.csv'
                with path.open('w',newline='',encoding='utf-8') as f:
                    w=csv.writer(f,lineterminator='\n');w.writerow(columns);w.writerows(records)
                # Every grouping includes all requests once.
                if sum(r[columns.index('requests')] for r in records)!=rows:
                    raise RuntimeError(f'{name} reference does not reconcile')
                results['artifacts'][path.name]={'rows':len(records),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    (out/'manifest.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))

if __name__=='__main__':main()

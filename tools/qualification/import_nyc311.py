"""Import a bounded, cached NYC 311 snapshot. Public service requests, not STC data."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import psycopg

ROOT = Path(__file__).resolve().parents[2]
URL = 'https://data.cityofnewyork.us/resource/erm2-nwe9.json'
FIELDS = ['unique_key','created_date','closed_date','agency','complaint_type','borough','status']


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rows',type=int,default=1000000)
    args=parser.parse_args()
    if not 1 <= args.rows <= 1000000: parser.error('rows must be between 1 and 1000000')
    for line in (ROOT/'.env').read_text().splitlines():
        if line and not line.startswith('#') and '=' in line:
            k,v=line.split('=',1);os.environ.setdefault(k,v)
    cache=ROOT/'outputs/nyc311_snapshot';cache.mkdir(parents=True,exist_ok=True)
    session=requests.Session()
    session.mount('https://',HTTPAdapter(max_retries=Retry(total=4,backoff_factor=1,status_forcelist=[429,500,502,503,504])))
    from concurrent.futures import ThreadPoolExecutor
    def fetch(offset):
        limit=min(50000,args.rows-offset)
        params={'$select':','.join(FIELDS),'$order':':id','$limit':limit,'$offset':offset}
        key=sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()[:20]
        file=cache/f'{key}.json'
        if file.exists(): payload=file.read_bytes()
        else:
            response=session.get(URL,params=params,timeout=120);response.raise_for_status()
            payload=response.content
            records=json.loads(payload)
            if not isinstance(records,list): raise ValueError('Expected record list')
            file.write_bytes(payload)
        records=json.loads(payload)
        ids=[r['unique_key'] for r in records]
        if len(ids)!=len(set(ids)) or any(not i.isdigit() for i in ids):
            raise ValueError('Invalid or duplicate source IDs')
        if len(records)!=limit: raise ValueError('Source returned fewer rows than requested')
        return {'file':file.name,'sha256':sha256(payload).hexdigest(),'rows':len(records),'query':params}
    pages=[];count=0
    with ThreadPoolExecutor(max_workers=4) as executor:
        for page in executor.map(fetch,range(0,args.rows,50000)):
            pages.append(page);count+=page['rows'];print(f'Cached {count:,} public records',flush=True)
    with psycopg.connect(host='127.0.0.1',port=os.getenv('PGHOST_PORT','54329'),dbname=os.getenv('PGDATABASE','stc_poc'),user=os.getenv('PGADMIN_USER','poc_owner'),password=os.environ['PGADMIN_PASSWORD']) as conn:
        with conn.cursor() as cur:
            cur.execute('CREATE SCHEMA IF NOT EXISTS public_data')
            cur.execute('CREATE TABLE IF NOT EXISTS public_data.nyc311 (unique_key text PRIMARY KEY, created_date timestamp NOT NULL, closed_date timestamp, agency text, complaint_type text, borough text, status text)')
            cur.execute('CREATE TEMP TABLE nyc311_stage (LIKE public_data.nyc311 INCLUDING ALL) ON COMMIT DROP')
            with cur.copy('COPY nyc311_stage FROM STDIN') as copy:
                for page in pages:
                    for row in json.loads((cache/page['file']).read_bytes()):
                        copy.write_row(tuple(row.get(f) for f in FIELDS))
            cur.execute('SELECT count(*) FROM nyc311_stage');assert cur.fetchone()[0]==count
            # Dedicated snapshot table replaced atomically; other source tables untouched.
            cur.execute('TRUNCATE public_data.nyc311')
            cur.execute('INSERT INTO public_data.nyc311 SELECT * FROM nyc311_stage')
            cur.execute('CREATE INDEX IF NOT EXISTS nyc311_created_idx ON public_data.nyc311(created_date)')
            cur.execute('ANALYZE public_data.nyc311')
            for role in ['poc_tableau_ro','poc_strategy_ro','poc_migration_ro']:
                from psycopg import sql
                cur.execute(sql.SQL('GRANT USAGE ON SCHEMA public_data TO {}').format(sql.Identifier(role)))
                cur.execute(sql.SQL('GRANT SELECT ON public_data.nyc311 TO {}').format(sql.Identifier(role)))
            cur.execute("SELECT count(*),min(created_date),max(created_date),count(*) FILTER(WHERE closed_date < created_date) FROM public_data.nyc311")
            summary=cur.fetchone()
    manifest={'source':URL,'description':'NYC public service requests, not telecom or STC records','selection':'First requested records by source row ID from the live 2020-present dataset; not a representative random sample','retrieved_utc':datetime.now(timezone.utc).isoformat(),'rows':summary[0],'date_min':str(summary[1]),'date_max':str(summary[2]),'negative_resolution_rows':summary[3],'pages':pages,'snapshot_note':'Cached pages are replayable; upstream live API does not guarantee a transactionally consistent snapshot'}
    (cache/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k!='pages'},indent=2))

if __name__=='__main__':main()

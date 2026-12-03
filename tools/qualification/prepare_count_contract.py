"""Reset an owned PostgreSQL diagnostic fixture and generate an offline TWB.

This is not a Tableau Desktop-authored dashboard. It tests native COUNT semantics
in real Strategy against 100 public source rows plus five duplicate/NULL cases.
"""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import psycopg
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from service.adapters.settings import worker_settings as load_settings


def main():
    settings = load_settings()
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT','54329'),
                         dbname=settings.get('PGDATABASE','stc_poc'), user=settings.get('PGADMIN_USER','poc_owner'),
                         password=settings['PGADMIN_PASSWORD']) as pg:
        with pg.cursor() as cur:
            cur.execute('CREATE SCHEMA IF NOT EXISTS migration_contract')
            cur.execute('CREATE TABLE IF NOT EXISTS migration_contract.nyc311_100 AS SELECT * FROM public_data.nyc311 LIMIT 0')
            cur.execute('TRUNCATE migration_contract.nyc311_100')
            cur.execute('INSERT INTO migration_contract.nyc311_100 SELECT * FROM public_data.nyc311 ORDER BY unique_key LIMIT 100')
            for _ in range(2):
                cur.execute("INSERT INTO migration_contract.nyc311_100 SELECT unique_key,created_date,closed_date,agency,'__count_contract_duplicate__',status,borough FROM public_data.nyc311 ORDER BY unique_key LIMIT 1")
            cur.execute("INSERT INTO migration_contract.nyc311_100 (agency,status,complaint_type) VALUES ('__COUNT_NULL__','Closed','__count_contract_null__'),('__COUNT_NULL__','Closed','__count_contract_null__')")
            cur.execute("INSERT INTO migration_contract.nyc311_100 SELECT unique_key,created_date,closed_date,'__COUNT_OTHER__','__count_contract_other__',status,borough FROM public_data.nyc311 ORDER BY unique_key LIMIT 1")
            cur.execute('GRANT USAGE ON SCHEMA migration_contract TO poc_strategy_ro,poc_tableau_ro,poc_migration_ro')
            cur.execute('GRANT SELECT ON migration_contract.nyc311_100 TO poc_strategy_ro,poc_tableau_ro,poc_migration_ro')
            cur.execute('SELECT COUNT(*),COUNT(unique_key) FROM migration_contract.nyc311_100')
            if cur.fetchone() != (105,103): raise ValueError('Unexpected contract fixture contents')
    root = ET.Element('workbook')
    ds = ET.SubElement(ET.SubElement(root,'datasources'),'datasource',name='publication_contract')
    conn = ET.SubElement(ds,'connection',{'class':'postgres'})
    ET.SubElement(conn,'relation',type='table',table='[migration_contract].[nyc311_100]')
    for name in ['agency','status','unique_key']:
        ET.SubElement(ds,'column',name='['+name+']',datatype='string',role='dimension')
    for name,formula in [('Requests','COUNT([unique_key])'),('Closed Rate','SUM(IF [status] = "Closed" THEN 1 ELSE 0 END)/COUNT([unique_key])')]:
        col = ET.SubElement(ds,'column',name='['+name+']',caption=name,datatype='real',role='measure')
        ET.SubElement(col,'calculation',formula=formula)
    target = ROOT/'inputs/publication_contract_100.twb'; target.parent.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(root).write(target,encoding='utf-8',xml_declaration=True)
    print('Prepared diagnostic fixture: 105 rows, 103 non-NULL COUNT inputs; '+str(target))


if __name__ == '__main__': main()

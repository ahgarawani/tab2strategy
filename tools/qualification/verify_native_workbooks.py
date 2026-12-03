"""Local smoke checks against genuine Tableau-authored starter workbooks."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from service.adapters.tableau_xml import parse_workbook


def main():
    evidence={}
    expected={'nyc311_overview':({'Monthly Requests','Requests by Borough'}, {'NYC311 Overview'}),
              'nyc311_resolution':({'Requests by Agency','Resolution Hours by Agency'}, {'NYC311 Resolution'})}
    for name,(sheets,dashboards) in expected.items():
        p=ROOT/'inputs'/f'{name}.twb'
        inventory=parse_workbook(p)
        if not sheets <= {s['name'] for s in inventory['worksheets']}:raise ValueError('Missing worksheets')
        if not dashboards <= {s['name'] for s in inventory['dashboards']}:raise ValueError('Missing dashboards')
        if not any(d['table']=='public_data.nyc311' and d['connection'].get('class')=='postgres' for d in inventory['datasources']):
            raise ValueError('Native PostgreSQL source mapping absent')
        xml=ET.parse(p).getroot()
        if any('password' in k.lower() and v for n in xml.iter() for k,v in n.attrib.items()):raise ValueError('Password attribute in workbook')
        for sheet in xml.findall('./worksheets/worksheet'):
            if not (sheet.findtext('.//rows') or sheet.findtext('.//cols')):raise ValueError('Empty worksheet shelves')
        evidence[name]={'sha256':sha256(p.read_bytes()).hexdigest(),
                       'worksheet_names':[s['name'] for s in inventory['worksheets']],
                       'dashboard_names':[s['name'] for s in inventory['dashboards']],
                       'calculated_fields':[f['caption'] for f in inventory['fields'] if f['formula']],
                       'source':'Genuine Tableau Desktop 2026.3 authoring; live PostgreSQL',
                       'cloud_publication':'not_performed','strategy_validation':'not_performed'}
        (ROOT/'outputs'/f'{name}_inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    (ROOT/'outputs/native_workbook_evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print('Both native workbooks passed source, sheet, dashboard and credential checks.')

if __name__=='__main__':main()

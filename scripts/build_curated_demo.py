"""Prepare two active native-seed demo workbooks; retain historical sources unchanged.

Generated files must still be opened and exported by real Tableau. No target writes.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]

def main():
    seed=ET.parse(ROOT/'inputs/nyc311_resolution.twb').getroot()
    out=ROOT/'inputs/demo';out.mkdir(exist_ok=True)
    entries=[]
    for id,small in [('nyc311_resolution',False),('mosaic_requests',True)]:
        root=deepcopy(seed)
        selected={'Requests by Agency'} if small else {'Requests by Agency','Resolution Hours by Agency'}
        for s in list(root.find('worksheets')):
            if s.get('name') not in selected:root.find('worksheets').remove(s)
        for d in list(root.find('dashboards')):
            if d.get('name')!='NYC311 Resolution':root.find('dashboards').remove(d)
        dash=root.find('dashboards/dashboard')
        if small:
            dash.set('name','Mosaic Requests')
            # Keep native containers, replacing named worksheet leaves only.
            for parent in dash.iter():
                for child in list(parent):
                    if child.tag=='zone' and child.get('name') and child.get('name') not in selected:parent.remove(child)
            for zone in dash.findall('./zones//zone'):
                if zone.get('name') in selected:zone.set('x','800');zone.set('w','98400')
            for e in root.iter():
                if e.tag=='relation' and e.get('table')=='[public_data].[nyc311]':e.set('table','[migration_contract].[nyc311_100]')
                if e.tag=='datasource' and e.get('caption'):e.set('caption','Mosaic Requests / migration_contract.nyc311_100')
            for ds in root.findall('./datasources/datasource'):
                for col in list(ds.findall('column')):
                    calc=col.find('calculation')
                    if calc is not None and calc.get('formula')!='COUNT([unique_key])':ds.remove(col)
        for window in list(root.find('windows')):
            if window.get('class')=='dashboard':
                if window.get('name')!='NYC311 Resolution':root.find('windows').remove(window)
                elif small:window.set('name','Mosaic Requests')
            elif window.get('name') not in selected:root.find('windows').remove(window)
            elif window.get('name')=='Requests by Agency':window.set('maximized','true')
        for sheet in root.findall('./worksheets/worksheet'):
            # Explicit constant RGB, consumed by the target color adapter.
            style=sheet.find('./table/style')
            if style is None:style=ET.SubElement(sheet.find('table'),'style')
            rule=ET.SubElement(style,'style-rule',element='mark')
            ET.SubElement(rule,'format',attr='mark-color',value='#2563eb')
        data=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        p=out/(id+'.twb')
        if p.exists() and p.read_bytes()!=data:raise ValueError('Curated source revision already exists; preserve it')
        p.write_bytes(data)
        entries.append({'id':id,'path':'../../inputs/demo/'+p.name,'sha256':sha256(data).hexdigest(),'name':dash.get('name'),'dashboards':[dash.get('name')]})
    target=ROOT/'outputs/curated_demo';target.mkdir(exist_ok=True)
    (target/'source_manifest.json').write_text(json.dumps({'workbooks':entries},indent=2)+'\n')
    print('Prepared two curated native-seed workbooks; genuine Desktop execution required.')
if __name__=='__main__':main()

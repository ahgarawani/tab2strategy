"""Expand a complete native seed without reconstructing its datasource object graph.

Still candidate files until each is opened/rendered/exported by genuine Tableau.
No data/model substitution. Uses public NYC311 data and explicit analytical teams.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import uuid
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from service.adapters.tableau_xml import parse_workbook

TEAMS=[('service_assurance','Service Assurance','#2563eb'),('regional_operations','Regional Operations','#059669'),
       ('planning','Capacity Planning','#7c3aed'),('contact_centre','Contact Centre','#d97706'),
       ('compliance','Service Compliance','#dc2626'),('executive_reporting','Executive Reporting','#0891b2'),
       ('quality','Data Quality','#475569'),('field_operations','Field Operations','#be185d')]


def main():
    folder=ROOT/'outputs/native_estate';(folder/'sources').mkdir(parents=True,exist_ok=True)
    seed=ROOT/'inputs/nyc311_resolution.twb';manifest={'revision':'complete-native-seed-v1',
      'seed_sha256':sha256(seed.read_bytes()).hexdigest(),'source_tableau_execution_verified':False,
      'origin':'Complete native-seed mutations; each revision requires genuine Desktop qualification',
      'independent_holdout':False,'workbooks':[]}
    original=ET.parse(seed).getroot()
    for ident,team,color in TEAMS:
        root=deepcopy(original)
        for key in list(root.attrib):
            if 'Fingerprint' in key:del root.attrib[key]
        fmt=root.find('document-format-change-manifest')
        for child in list(fmt):
            if 'Fingerprint' in child.tag:fmt.remove(child)
        thumbs=root.find('thumbnails')
        if thumbs is not None:root.remove(thumbs)
        names={s.get('name'):team+' - '+s.get('name') for s in root.findall('./worksheets/worksheet')+root.findall('./dashboards/dashboard')}
        for node in root.iter():
            for key,value in list(node.attrib.items()):
                if key=='name' and value in names:node.set(key,names[value])
            if node.tag=='simple-id':node.set('uuid','{'+str(uuid.uuid5(uuid.NAMESPACE_URL,ident+'/'+node.get('uuid',''))).upper()+'}')
        # Native style property: retain all semantic and layout definitions intact.
        for sheet in root.findall('./worksheets/worksheet'):
            style=sheet.find('./table/style')
            if style is not None:
                rule=ET.SubElement(style,'style-rule',element='mark')
                ET.SubElement(rule,'format',attr='mark-color',value=color)
        path=folder/'sources'/f'{ident}.twb'
        payload=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        if path.exists() and path.read_bytes()!=payload:raise ValueError('Native source edited or generator changed; preserve it and use a new estate')
        if not path.exists():path.write_bytes(payload)
        inv=parse_workbook(path)
        manifest['workbooks'].append({'id':ident,'department':'Public-service analytics (public NYC311 data)',
          'team':team,'name':team+' Control Pack','path':str(path.relative_to(folder)),
          'sha256':sha256(path.read_bytes()).hexdigest(),'worksheets':len(inv['worksheets']),
          'dashboards':[d['name'] for d in inv['dashboards']],'source_platform_status':'not_executed_in_tableau'})
    (folder/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'workbooks':8,'dashboards':16,'worksheets':32,'tableau_executed':False}))


if __name__=='__main__':main()

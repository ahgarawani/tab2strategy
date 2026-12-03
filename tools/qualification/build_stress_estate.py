"""Build seed-derived Tableau candidates; never claim genuine source execution.

Uses explicit departmental fixture specifications and physical database metadata.
No Desktop control, vendor authoring API, LLM or governance inference is involved.
"""
import argparse
import copy
from dataclasses import asdict
from hashlib import sha256
import json
import re
from pathlib import Path
import sys
import uuid
import xml.etree.ElementTree as ET
import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.adapters.tableau_xml import parse_workbook
from service.adapters.migration import normalize, IDENTIFIER
from service.adapters.settings import worker_settings as load_settings


def create_workbook(seed, spec, columns, settings):
    root = copy.deepcopy(seed)
    for key in list(root.attrib):
        if 'Fingerprint' in key:
            del root.attrib[key]
    for child in list(root):
        if child.tag not in ('preferences','document-format-change-manifest'):
            root.remove(child)
    manifest=root.find('document-format-change-manifest')
    if manifest is not None:
        for feature in list(manifest):
            if 'Fingerprint' in feature.tag:manifest.remove(feature)
    dsid = 'federated.' + uuid.uuid5(uuid.NAMESPACE_URL, spec['id']).hex
    ds = ET.SubElement(ET.SubElement(root, 'datasources'), 'datasource',
                       name=dsid, caption=spec['team']+' / '+spec['table'], inline='true', version='18.1')
    seed_connection = seed.find('./datasources/datasource/connection')
    conn = copy.deepcopy(seed_connection)
    for metadata in conn.findall('./metadata-records'):
        conn.remove(metadata)
    namespace, table = spec['table'].split('.')
    relation = conn.find('./relation')
    relation.set('name', table); relation.set('table', f'[{namespace}].[{table}]')
    for c in conn.findall('./named-connections/named-connection/connection'):
        for key in list(c.attrib):
            if key not in ('class',): del c.attrib[key]
        c.attrib.update(authentication='username-password', dbname=settings.get('PGDATABASE','stc_poc'),
                        port=settings.get('PGHOST_PORT','54329'), server='127.0.0.1', username='poc_tableau_ro')
    ds.append(conn)
    object_id=table+'_'+uuid.uuid5(uuid.NAMESPACE_URL,spec['id']+'/table').hex.upper()
    records=ET.SubElement(conn,'metadata-records')
    for name, datatype in columns:
        if datatype not in ('text','character varying','character','timestamp without time zone','date',
                            'integer','bigint','smallint','numeric','real','double precision'):
            raise ValueError('Physical datatype has no source-generation rule')
        mapped = ('string' if datatype in ('text','character varying','character') else
                  'datetime' if datatype.startswith('timestamp') else 'date' if datatype=='date' else
                  'integer' if datatype in ('integer','bigint','smallint') else 'real')
        ET.SubElement(ds, 'column', name=f'[{name}]', caption=spec.get('group_caption',name) if name==spec['group'] else name,
                      datatype=mapped, role='dimension' if mapped in ('string','datetime','date') or name.endswith('_id') else 'measure',
                      type='nominal' if mapped=='string' else 'ordinal' if mapped in ('date','datetime') else 'quantitative')
        record=ET.SubElement(records,'metadata-record',{'class':'column'})
        remote={'string':'129','integer':'20','real':'5','datetime':'135','date':'133'}[mapped]
        for tag,value in [('remote-name',name),('remote-type',remote),('local-name','['+name+']'),
                          ('parent-name','['+table+']'),('remote-alias',name),('ordinal',str(len(records))),
                          ('local-type',mapped),('aggregation','Count' if mapped=='string' else 'Sum' if mapped in ('integer','real') else 'Year'),
                          ('contains-null','true'),('object-id','['+object_id+']')]:ET.SubElement(record,tag).text=value
    for metric in spec['metrics']:
        column = ET.SubElement(ds,'column',name=f'[{metric["id"]}]',caption=metric['caption'],
                               datatype='real',role='measure',type='quantitative')
        ET.SubElement(column,'calculation',{'class':'tableau','formula':metric['formula']})
    graph=ET.SubElement(ds,'object-graph');objects=ET.SubElement(graph,'objects')
    obj=ET.SubElement(objects,'object',caption=table,id=object_id)
    ET.SubElement(obj,'properties',context='').append(copy.deepcopy(relation))
    sheets=ET.SubElement(root,'worksheets'); dashboards=ET.SubElement(root,'dashboards')
    template=seed.find('./worksheets/worksheet')
    for dash in spec['dashboards']:
        db=ET.SubElement(dashboards,'dashboard',name=dash['name'])
        ET.SubElement(db,'style')
        ET.SubElement(db,'size',maxheight='900',maxwidth='1600',minheight='900',minwidth='1600')
        ET.SubElement(ET.SubElement(db,'datasources'),'datasource',name=dsid,caption=ds.get('caption'))
        zones=ET.SubElement(db,'zones')
        outer=ET.SubElement(zones,'zone',id='1',**{'type-v2':'layout-basic','x':'0','y':'0','w':'100000','h':'100000'})
        for i,chart in enumerate(dash['charts']):
            metric_id,kind = chart[:2]
            options = chart[2] if len(chart)==3 else {}
            group = options.get('group',spec['group'])
            member_filter = options.get('filter',dash.get('filter'))
            metric=next(m for m in spec['metrics'] if m['id']==metric_id)
            title=dash['name']+' / '+metric['caption']
            ws=copy.deepcopy(template);ws.set('name',title)
            view=ws.find('./table/view');view.clear()
            ET.SubElement(ET.SubElement(view,'datasources'),'datasource',name=dsid,caption=ds.get('caption'))
            deps=ET.SubElement(view,'datasource-dependencies',datasource=dsid)
            for column in ds.findall('./column'):deps.append(copy.deepcopy(column))
            for name,datatype in columns:
                column=ds.find(f"./column[@name='[{name}]']")
                if column.get('datatype')=='string':
                    ET.SubElement(deps,'column-instance',column=f'[{name}]',derivation='None',name=f'[none:{name}:nk]',pivot='key',type='nominal')
                elif name==group and column.get('datatype') in ('date','datetime'):
                    ET.SubElement(deps,'column-instance',column=f'[{name}]',derivation='Year',name=f'[yr:{name}:ok]',pivot='key',type='ordinal')
            ET.SubElement(deps,'column-instance',column=f'[{metric_id}]',derivation='User',name=f'[usr:{metric_id}:qk]',pivot='key',type='quantitative')
            if member_filter:
                f=member_filter;node=ET.SubElement(view,'filter',{'class':'categorical','column':f'[{dsid}].[none:{f["column"]}:nk]'})
                members = f.get('members',[f.get('value')])
                parent = node if len(members)==1 else ET.SubElement(node,'groupfilter',function='union')
                for member in members:
                    ET.SubElement(parent,'groupfilter',function='member',level=f'[none:{f["column"]}:nk]',
                                  member=json.dumps(member))
            ET.SubElement(view,'aggregation',value='true')
            group_column=ds.find(f"./column[@name='[{group}]']")
            group_instance=f'yr:{group}:ok' if group_column.get('datatype') in ('date','datetime') else f'none:{group}:nk'
            discrete=f'[{dsid}].[{group_instance}]';continuous=f'[{dsid}].[usr:{metric_id}:qk]'
            ws.find('./table/rows').text=continuous if kind=='vertical_bar' else discrete
            ws.find('./table/cols').text=discrete if kind=='vertical_bar' else continuous
            mark_types={'horizontal_bar':'Bar','vertical_bar':'Bar','pie':'Pie',
                        'line':'Line','text':'Text','area':'Area','circle':'Circle','shape':'Shape'}
            ws.find('.//mark').set('class',mark_types[kind])
            if kind in ('pie','text') and spec.get('native_mark_encodings'):
                ws.find('./table/cols').text = None
                pane = ws.find('./table/panes/pane')
                encodings = pane.find('encodings')
                if encodings is None:
                    encodings = ET.SubElement(pane,'encodings')
                if kind == 'pie':
                    ws.find('./table/rows').text = None
                    ET.SubElement(encodings,'color',column=discrete)
                    ET.SubElement(encodings,'wedge-size',column=continuous)
                else:
                    ET.SubElement(encodings,'text',column=continuous)
            ws.find('simple-id').set('uuid','{'+str(uuid.uuid5(uuid.NAMESPACE_URL,spec['id']+'/'+title)).upper()+'}')
            sheets.append(ws)
            width=100000//len(dash['charts'])
            ET.SubElement(outer,'zone',id=str(i+2),name=title,x=str(i*width),y='0',w=str(width),h='100000')
        device_layouts=copy.deepcopy(seed.find('./dashboards/dashboard/devicelayouts'))
        for device_zone in device_layouts.findall('.//zone'):
            if device_zone.get('name'):device_zone.set('name',dash['name']+' / '+next(m['caption'] for m in spec['metrics'] if m['id']==dash['charts'][0][0]))
        db.append(device_layouts)
        ET.SubElement(db,'simple-id',uuid='{'+str(uuid.uuid5(uuid.NAMESPACE_URL,spec['id']+'/'+dash['name'])).upper()+'}')
    windows=ET.SubElement(root,'windows')
    window_template=seed.find("./windows/window[@class='worksheet']")
    for sheet in sheets:
        window=copy.deepcopy(window_template);window.set('name',sheet.get('name'))
        window.find('simple-id').set('uuid','{'+str(uuid.uuid5(uuid.NAMESPACE_URL,spec['id']+'/window/'+sheet.get('name'))).upper()+'}')
        windows.append(window)
    for dashboard in dashboards:
        window=ET.SubElement(windows,'window',{'class':'dashboard','name':dashboard.get('name')})
        views=ET.SubElement(window,'viewpoints')
        for zone in dashboard.findall('./zones//zone'):
            if zone.get('name'):ET.SubElement(views,'viewpoint',name=zone.get('name'))
        ET.SubElement(window,'active',id='-1')
        ET.SubElement(window,'simple-id',uuid='{'+str(uuid.uuid5(uuid.NAMESPACE_URL,spec['id']+'/window/'+dashboard.get('name'))).upper()+'}')
    return root


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,default=ROOT/'outputs/stress_estate')
    p.add_argument('--catalog',type=Path,default=ROOT/'config/stress_estate.json')
    p.add_argument('--seed',type=Path,default=ROOT/'inputs/demo/mosaic_requests.twb')
    p.add_argument('--split-dashboards',action='store_true',help='Write one workbook per dashboard for individual Desktop qualification')
    args=p.parse_args()
    spec=json.loads(args.catalog.read_text());settings=load_settings()
    workbooks=spec['workbooks']
    if args.split_dashboards:
        workbooks=[{**book,'id':book['id']+'_'+re.sub(r'[^a-z0-9]+','_',dash['name'].lower()).strip('_'),
                    'dashboards':[dash]} for book in workbooks for dash in book['dashboards']]
    seed_path=args.seed;seed=ET.parse(seed_path).getroot()
    args.output.mkdir(parents=True,exist_ok=True)
    previous=args.output/'source_manifest.json'
    if previous.exists():
        for item in json.loads(previous.read_text())['workbooks']:
            path=args.output/item['path']
            if path.exists() and sha256(path.read_bytes()).hexdigest()!=item['sha256']:
                raise ValueError('Source candidate modified; use a new output directory')
    manifest={'revision':spec['revision'],'origin':'Generated mutations of a genuine native workbook seed',
              'seed_sha256':sha256(seed_path.read_bytes()).hexdigest(),
              'source_tableau_execution_verified':False,'source_tableau_api_publication_verified':False,
              'independent_holdout':False,'workbooks':[]}
    with psycopg.connect(host='127.0.0.1',port=settings.get('PGHOST_PORT','54329'),dbname=settings.get('PGDATABASE','stc_poc'),
                          user='poc_migration_ro',password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            for wb in workbooks:
                namespace,table=wb['table'].split('.')
                if not all(IDENTIFIER.fullmatch(x) for x in (namespace,table)):raise ValueError('Invalid physical source')
                cur.execute('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',(namespace,table))
                columns=cur.fetchall()
                if not columns:raise ValueError('Physical source unavailable')
                workbook=create_workbook(seed,wb,columns,settings)
                target=args.output/'sources'/f'{wb["id"]}.twb';target.parent.mkdir(exist_ok=True)
                payload=ET.tostring(workbook,encoding='utf-8',xml_declaration=True)
                if target.exists() and target.read_bytes()!=payload:
                    raise ValueError('Generator revision differs; preserve existing source evidence and use a new --output')
                if not target.exists():target.write_bytes(payload)
                inventory=parse_workbook(target);ir=asdict(normalize(inventory))
                target.with_suffix('.ir.json').write_text(json.dumps(ir,indent=2)+'\n')
                manifest['workbooks'].append({'id':wb['id'],'department':wb['department'],'team':wb['team'],
                    'name':wb['name'],'style_intent':wb['style'],'path':str(target.relative_to(args.output)),
                    'sha256':sha256(target.read_bytes()).hexdigest(),'worksheets':len(inventory['worksheets']),
                    'dashboards':[d['name'] for d in inventory['dashboards']],
                    'source_platform_status':'not_executed_in_tableau','physical_columns':dict(columns)})
    previous.write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'workbooks':len(manifest['workbooks']),'dashboards':sum(len(w['dashboards']) for w in manifest['workbooks']),
                      'worksheets':sum(w['worksheets'] for w in manifest['workbooks']),'tableau_executed':False}))


if __name__=='__main__':main()

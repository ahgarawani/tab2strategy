"""Build the local operations workbook against the existing read-only warehouse."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import uuid
import xml.etree.ElementTree as ET

import psycopg
from psycopg import sql

from build_stress_estate import ROOT, create_workbook
from service.adapters.settings import worker_settings as load_settings
from service.adapters.run_store import write
from service.adapters.tableau_xml import parse_workbook
from service.adapters.zoned_dashboard import page_fingerprints

OUTPUT = ROOT / 'inputs/postgresql_benchmark/Telecom Operations Review.twb'
PERCENT = 'p0.0%'
INTEGER = 'n#,##0'
DECIMAL = 'n#,##0.0'
SLA = '[Resolution Target Hours]'

PAGES = [
    {
        'id': 'finance', 'title': 'Commercial Performance',
        'description': '01  /  BILLING & COLLECTIONS    •    Synthetic warehouse data',
        'table': 'billing.invoice_payments', 'group': 'channel', 'period': 'invoice_date',
        'accent': '#087F73', 'subtitle': 'Select a channel bar to filter the other views.',
        'metrics': {
            'billed': ('Billed amount', 'SUM([billed_amount])', INTEGER),
            'collected': ('Collected amount', 'SUM([collected_amount])', INTEGER),
            'rate': ('Collection rate', 'SUM([collected_amount])/SUM([billed_amount])', PERCENT),
            'unpaid': ('Outstanding balance', 'SUM([billed_amount])-SUM([collected_amount])', INTEGER),
            'invoices': ('Invoices', 'COUNT([invoice_id])', INTEGER),
            'accounts': ('Accounts billed', 'COUNTD([account_id])', INTEGER),
            'writeoffs': ('Write-offs', 'SUM([writeoff_amount])', INTEGER),
        },
        'kpis': ['billed', 'collected', 'rate', 'unpaid'],
        'views': [
            ('Collections over time', 'collected', 'line', 'month'),
            ('Collections by channel', 'collected', 'horizontal_bar', 'channel'),
            ('Billed over time', 'billed', 'area', 'month'),
            ('Invoices by channel', 'invoices', 'vertical_bar', 'channel'),
            ('Accounts by channel', 'accounts', 'text', 'channel'),
            ('Write-offs by channel', 'writeoffs', 'horizontal_bar', 'channel'),
        ],
    },
    {
        'id': 'network', 'title': 'Network Reliability',
        'description': '02  /  SERVICE ASSURANCE    •    Synthetic warehouse data',
        'table': 'networkops.cell_incidents', 'group': 'region', 'period': 'occurred_on',
        'accent': '#315FA8', 'subtitle': 'Select a region bar to filter the other views.',
        'metrics': {
            'incidents': ('Incidents', 'COUNT([incident_id])', INTEGER),
            'critical': ('Critical share', 'AVG(IF [severity] = "Critical" THEN 1 ELSE 0 END)', PERCENT),
            'downtime': ('Downtime hours', 'SUM([minutes_down])/60.0', DECIMAL),
            'impact': ('Subscriber impacts', 'SUM([subscribers_impacted])', INTEGER),
            'sites': ('Affected sites', 'COUNTD([site_id])', INTEGER),
            'mean': ('Mean downtime (min)', 'AVG([minutes_down])', DECIMAL),
        },
        'kpis': ['incidents', 'critical', 'downtime', 'impact'],
        'views': [
            ('Downtime over time', 'downtime', 'line', 'month'),
            ('Downtime by region', 'downtime', 'horizontal_bar', 'region'),
            ('Incidents by severity', 'incidents', 'pie', 'severity'),
            ('Affected sites by region', 'sites', 'vertical_bar', 'region'),
            ('Mean downtime by severity', 'mean', 'text', 'severity'),
            ('Subscriber impacts over time', 'impact', 'area', 'month'),
        ],
    },
    {
        'id': 'it', 'title': 'IT Service Desk',
        'description': '03  /  INCIDENT MANAGEMENT    •    Synthetic warehouse data',
        'table': 'itops.service_tickets', 'group': 'team', 'period': 'opened_at',
        'accent': '#784892', 'subtitle': 'Adjust the resolution target or select a team bar to filter the page.',
        'metrics': {
            'tickets': ('Tickets opened', 'COUNT([ticket_id])', INTEGER),
            'open': ('Open backlog', 'SUM(IF [state] = "Open" THEN 1 ELSE 0 END)', INTEGER),
            'resolution': ('Mean resolution (hrs)', 'AVG(DATEDIFF("hour", [opened_at], [resolved_at]))', DECIMAL),
            'sla': ('Within target', f'AVG(IF NOT ISNULL([resolved_at]) THEN IF DATEDIFF("hour", [opened_at], [resolved_at]) <= [Parameters].{SLA} THEN 1 ELSE 0 END END)', PERCENT),
            'resolved': ('Resolved tickets', 'COUNT([resolved_at])', INTEGER),
        },
        'kpis': ['tickets', 'open', 'resolution', 'sla'],
        'views': [
            ('Ticket arrivals over time', 'tickets', 'line', 'month'),
            ('Ticket volume by team', 'tickets', 'horizontal_bar', 'team'),
            ('Open tickets by priority', 'open', 'vertical_bar', 'priority'),
            ('Target compliance by system', 'sla', 'horizontal_bar', 'system_name'),
            ('Mean resolution by priority', 'resolution', 'text', 'priority'),
            ('Resolved tickets by opening month', 'resolved', 'area', 'month'),
        ],
    },
]

DEMO_TITLE = 'Service Impact Explorer'
DEMO = {
    **PAGES[1],
    'id': 'network-demo',
    'title': DEMO_TITLE,
    'description': '04  /  SERVICE IMPACT    •    Synthetic warehouse data',
    'accent': '#177A72',
    'subtitle': 'Select a region to explore incident severity and downtime patterns.',
    'kpis': ['impact', 'critical'],
    'views': [
        ('Mean downtime by month', 'mean', 'line', 'month'),
        ('Incidents by severity', 'incidents', 'pie', 'severity'),
        ('Downtime by region', 'downtime', 'horizontal_bar', 'region'),
        ('Subscriber impacts by month', 'impact', 'area', 'month'),
    ],
    'layout': [(1400, 10700, 48000, 13100), (50600, 10700, 48000, 13100),
               (1400, 25400, 61600, 34400), (64200, 25400, 34400, 34400),
               (1400, 61600, 46600, 36700), (49200, 61600, 49400, 36700)],
    'selector': 'Downtime by region',
}


def uid(value):
    return '{' + str(uuid.uuid5(uuid.NAMESPACE_URL, 'telecom-operations/' + value)).upper() + '}'


def formats(node, **properties):
    for name, value in properties.items():
        ET.SubElement(node, 'format', attr=name.replace('_', '-'), value=str(value))


def formatted(node, text, color, size, *, bold=False):
    run = ET.SubElement(ET.SubElement(node, 'formatted-text'), 'run',
                        fontcolor=color, fontsize=str(size), fontname='Tableau Medium')
    if bold:
        run.set('bold', 'true')
    run.text = text


def add_zone(parent, identifier, box, **attrs):
    return ET.SubElement(parent, 'zone', id=str(identifier),
                         **dict(zip(('x', 'y', 'w', 'h'), map(str, box))), **attrs)


def make_parameter():
    params = ET.Element('datasource', name='Parameters', hasconnection='false', inline='true', version='18.1')
    ET.SubElement(params, 'aliases', enabled='yes')
    column = ET.SubElement(params, 'column', name=SLA, caption='Resolution Target Hours',
                           datatype='integer', role='measure', type='quantitative',
                           value='48', **{'param-domain-type': 'list'})
    ET.SubElement(column, 'calculation', {'class': 'tableau', 'formula': '48'})
    members = ET.SubElement(column, 'members')
    for hours in (24, 48, 72, 96, 120):
        ET.SubElement(members, 'member', value=str(hours))
    return params


def specialize_sheet(sheet, source, page, unit, metric_id, kind, group, parameters):
    _, formula, number_format = page['metrics'][metric_id]
    table = sheet.find('table')
    view = table.find('view')
    dependency = view.find('datasource-dependencies')
    metric = dependency.find(f"./column[@name='[{metric_id}]']")
    metric.set('default-format', number_format)
    metric_ref = f'[{source}].[usr:{metric_id}:qk]'
    if group == 'month':
        period = f'[{page["period"]}]'
        for old in dependency.findall(f"./column-instance[@column='{period}']"):
            dependency.remove(old)
        instance = f'[tmn:{page["period"]}:qk]'
        ET.SubElement(dependency, 'column-instance', column=period, derivation='Month-Trunc',
                      name=instance, pivot='key', type='quantitative')
        category = f'[{source}].{instance}'
    else:
        category = f'[{source}].[none:{group}:nk]'
    if '[Parameters]' in formula:
        ET.SubElement(view.find('datasources'), 'datasource', name='Parameters')
        param_dep = ET.Element('datasource-dependencies', datasource='Parameters')
        param_dep.append(deepcopy(parameters.find('column')))
        view.insert(list(view).index(dependency), param_dep)

    pane = table.find('./panes/pane')
    mark = pane.find('mark')
    style = table.find('style')
    colors = style.find("./style-rule[@element='mark']")
    colors.clear()
    colors.set('element', 'mark')
    if kind != 'pie':
        formats(colors, mark_color=page['accent'])
    cell = ET.SubElement(table.find('style'), 'style-rule', element='cell')
    formats(cell, background_color='#FFFFFF')
    for element in ('cell', 'label', 'axis'):
        rule = ET.SubElement(style, 'style-rule', element=element)
        ET.SubElement(rule, 'format', attr='text-format', field=metric_ref, value=number_format)
    options = ET.Element('layout-options')
    formatted(ET.SubElement(options, 'title'), unit, '#1C2D40', 12, bold=True)
    sheet.insert(list(sheet).index(table), options)

    encodings = pane.find('encodings')
    if encodings is None:
        encodings = ET.SubElement(pane, 'encodings')
    else:
        encodings.clear()
    rows, cols = table.find('rows'), table.find('cols')
    if kind == 'kpi':
        rows.text = cols.text = None
        mark.set('class', 'Text')
        ET.SubElement(encodings, 'text', column=metric_ref)
        formatted(ET.SubElement(pane, 'customized-label'), f'<{metric_ref}>',
                  page['accent'], 24, bold=True)
        mark_style = ET.SubElement(pane, 'style')
        label = ET.SubElement(mark_style, 'style-rule', element='cell')
        formats(label, text_align='center', vertical_align='center')
    elif kind == 'pie':
        rows.text = cols.text = None
        ET.SubElement(encodings, 'color', column=category)
        ET.SubElement(encodings, 'wedge-size', column=metric_ref)
    elif kind == 'text':
        rows.text, cols.text = category, None
        ET.SubElement(encodings, 'text', column=metric_ref)
    elif kind in ('line', 'area', 'vertical_bar'):
        rows.text, cols.text = metric_ref, category
    else:
        rows.text, cols.text = category, metric_ref


def build_page(seed, page, columns, settings, parameters):
    title = page['title']
    views = [(page['metrics'][metric][0], metric, 'kpi', page['group']) for metric in page['kpis']] + page['views']
    metrics = [{'id': key, 'caption': label, 'formula': formula}
               for key, (label, formula, _) in page['metrics'].items()]
    # Use distinct technical captions to keep the existing seed builder's UUIDs unique.
    chart_specs = []
    for index, (_, metric, kind, group) in enumerate(views):
        key = f'{metric}_{index}'
        label, formula, _ = page['metrics'][metric]
        metrics.append({'id': key, 'caption': key, 'formula': formula})
        chart_specs.append([key, 'text' if kind == 'kpi' else kind,
                            {'group': page['period'] if group == 'month' else group}])
    spec = {
        'id': page['id'], 'table': page['table'], 'team': title, 'group': page['group'],
        'metrics': metrics, 'native_mark_encodings': True,
        'dashboards': [{'name': title, 'charts': chart_specs}],
    }
    book = create_workbook(seed, spec, columns, settings)
    ds = book.find('./datasources/datasource')
    source = ds.get('name')
    named = ds.find('./connection/named-connections/named-connection')
    old_connection = named.get('name')
    connection = 'postgres.' + uuid.uuid5(uuid.NAMESPACE_URL, page['table']).hex
    named.set('name', connection)
    for relation in ds.iter('relation'):
        if relation.get('connection') == old_connection:
            relation.set('connection', connection)
    for key, (_, _, number_format) in page['metrics'].items():
        ds.find(f"./column[@name='[{key}]']").set('default-format', number_format)
    sheet_names = []
    sheets = book.findall('./worksheets/worksheet')
    for index, (sheet, (name, _, kind, group)) in enumerate(zip(sheets, views, strict=True)):
        original_name = sheet.get('name')
        metric, technical = views[index][1], chart_specs[index][0]
        sheet.set('name', title + ' - ' + name)
        for node in sheet.iter():
            for attribute in ('name', 'column'):
                value = node.get(attribute, '')
                if technical in value:
                    node.set(attribute, value.replace(technical, metric))
        dependency = sheet.find('./table/view/datasource-dependencies')
        seen = set()
        for node in list(dependency):
            identifier = node.get('name')
            if node.tag == 'column' and (identifier in seen or identifier.strip('[]') in {s[0] for s in chart_specs}):
                dependency.remove(node)
            else:
                seen.add(identifier)
        specialize_sheet(sheet, source, page, name, metric, kind, group, parameters)
        window = book.find(f"./windows/window[@name='{original_name}']")
        window.set('name', sheet.get('name'))
        sheet_names.append(sheet.get('name'))
    for key, _, _ in chart_specs:
        ds.remove(ds.find(f"./column[@name='[{key}]']"))

    dashboard = book.find('./dashboards/dashboard')
    dashboard.remove(dashboard.find('devicelayouts'))
    size = dashboard.find('size')
    size.attrib.update(maxheight='835', minheight='835', maxwidth='1330', minwidth='1330')
    zones = dashboard.find('zones')
    zones.clear()
    outer = add_zone(zones, 1, (0, 0, 100000, 100000), **{'type-v2': 'layout-basic'})
    heading_width = 72000 if page['id'] == 'it' else 82500
    header = add_zone(outer, 2, (1400, 800, heading_width, 5500), **{'type-v2': 'text'})
    formatted(header, title, '#173149', 24, bold=True)
    subtitle = add_zone(outer, 3, (1450, 6600, heading_width, 3300), **{'type-v2': 'text'})
    formatted(subtitle, page['description'] + '   /   ' + page['subtitle'], '#425B70', 10)
    if page['id'] == 'it':
        add_zone(outer, 4, (74800, 2000, 23200, 7800), mode='compact',
                 param=f'[Parameters].{SLA}', **{'type-v2': 'paramctrl'})
    boxes = [(1400 + 24600 * i, 10700, 23400, 13100) for i in range(4)]
    for y in (25400, 62700):
        boxes.extend([(1400, y, 46600, 35600), (49200, y, 23800, 35600), (74200, y, 24400, 35600)])
    boxes = page.get('layout', boxes)
    for i, (name, box) in enumerate(zip(sheet_names, boxes, strict=True), 5):
        zone = add_zone(outer, i, box, name=name)
        formats(ET.SubElement(zone, 'zone-style'), background_color='#FFFFFF',
                border_color='#CEDBE5', border_style='solid', border_width=1)
    formats(ET.SubElement(outer, 'zone-style'), background_color='#F1F5F9')
    window = book.find("./windows/window[@class='dashboard']")
    viewpoints = window.find('viewpoints')
    viewpoints.clear()
    for name in sheet_names:
        viewpoint = ET.SubElement(viewpoints, 'viewpoint', name=name)
        ET.SubElement(viewpoint, 'zoom', type='entire-view')
    source_sheet = title + ' - ' + page['selector'] if 'selector' in page else sheet_names[5]
    action = ET.Element('action', caption=f'Filter {title}',
                        name='[Action_' + uid(title).strip('{}').replace('-', '') + ']')
    ET.SubElement(action, 'activation', {'auto-clear': 'true', 'type': 'on-select'})
    ET.SubElement(action, 'source', type='sheet', dashboard=title, worksheet=source_sheet)
    command = ET.SubElement(action, 'command', command='tsc:tsl-filter')
    for key, value in (('exclude', source_sheet), ('special-fields', 'all'), ('target', title)):
        ET.SubElement(command, 'param', name=key, value=value)
    return book, action


def append_demo(path, seed, settings):
    workbook = ET.parse(path).getroot()
    if workbook.find(f"./dashboards/dashboard[@name='{DEMO_TITLE}']") is not None:
        return
    sample = next(sheet for sheet in workbook.findall('./worksheets/worksheet')
                  if sheet.get('name') == 'Network Reliability - Downtime by region')
    shared = sample.find('./table/view/datasources/datasource').get('name')
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                         dbname=settings.get('PGDATABASE', 'stc_poc'), user='poc_tableau_ro',
                         password=settings['TABLEAU_READER_PASSWORD']) as database:
        database.execute('SET TRANSACTION READ ONLY')
        columns = database.execute(
            "SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='networkops' "
            "AND table_name='cell_incidents' ORDER BY ordinal_position").fetchall()
    page, action = build_page(seed, DEMO, columns, settings, make_parameter())
    created = page.find('./datasources/datasource').get('name')
    for tag in ('worksheets', 'dashboards', 'windows'):
        for node in page.find(tag):
            for item in node.iter():
                for attribute, value in item.attrib.items():
                    if created in value:
                        item.set(attribute, value.replace(created, shared))
                if item.text and created in item.text:
                    item.text = item.text.replace(created, shared)
            if tag == 'windows' and node.get('class') == 'worksheet':
                node.set('hidden', 'true')
            workbook.find(tag).append(node)
    workbook.find('actions').append(action)
    ET.indent(workbook)
    temporary = path.with_suffix('.tmp')
    temporary.write_bytes(ET.tostring(workbook, encoding='utf-8', xml_declaration=True))
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--append-demo', action='store_true', help='Append Service Impact Explorer to the existing workbook')
    parser.add_argument('--output', type=type(OUTPUT), default=OUTPUT)
    parser.add_argument('--previous-source', type=type(OUTPUT),
                        help='Retain migration evidence for unchanged pages from this earlier workbook')
    args = parser.parse_args()
    settings = load_settings()
    seed = ET.parse(ROOT / 'inputs/demo/mosaic_requests.twb').getroot()
    if args.append_demo:
        append_demo(args.output, seed, settings)
        if args.previous_source:
            current = parse_workbook(args.output)['workbook_sha256']
            previous = parse_workbook(args.previous_source)['workbook_sha256']
            older, newer = page_fingerprints(args.previous_source), page_fingerprints(args.output)
            if not older or not all(signature == newer.get(name) for name, signature in older.items()):
                raise ValueError('The previous workbook contains changed page definitions')
            write(ROOT / 'outputs/source_revisions' / (current + '.json'), {
                'source_sha256': current, 'previous_sha256': previous,
                'previous_path': str(args.previous_source.resolve().relative_to(ROOT)),
            })
        print(json.dumps({'path': str(args.output), 'sha256': sha256(args.output.read_bytes()).hexdigest(),
                          'dashboard': DEMO_TITLE}))
        return
    parameters = make_parameter()
    books, actions, source_counts = [], [], {}
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                         dbname=settings.get('PGDATABASE', 'stc_poc'), user='poc_tableau_ro',
                         password=settings['TABLEAU_READER_PASSWORD']) as database:
        database.execute('SET TRANSACTION READ ONLY')
        for page in PAGES:
            namespace, relation = page['table'].split('.')
            columns = database.execute(
                'SELECT column_name,data_type FROM information_schema.columns '
                'WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',
                (namespace, relation)).fetchall()
            source_counts[page['table']] = database.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(
                sql.Identifier(namespace, relation))).fetchone()[0]
            if not columns or not source_counts[page['table']]:
                raise ValueError(f'Empty or inaccessible warehouse relation {page["table"]}')
            book, action = build_page(seed, page, columns, settings, parameters)
            books.append(book)
            actions.append(action)

    full = books[0]
    full.find('datasources').append(parameters)
    for secondary in books[1:]:
        for tag in ('datasources', 'worksheets', 'dashboards', 'windows'):
            full.find(tag).extend(list(secondary.find(tag)))
    action_nodes = ET.Element('actions')
    action_nodes.extend(actions)
    full.insert(list(full).index(full.find('worksheets')), action_nodes)
    for window in full.findall('./windows/window'):
        if window.get('name') == PAGES[0]['title']:
            window.set('maximized', 'true')
        else:
            window.attrib.pop('maximized', None)
        if window.get('class') == 'worksheet':
            window.set('hidden', 'true')
    windows = full.find('windows')
    opening = windows.find(f"./window[@name='{PAGES[0]['title']}']")
    windows.remove(opening)
    windows.insert(0, opening)

    ET.SubElement(full, 'thumbnails')
    ET.SubElement(ET.SubElement(full, 'external'), 'shapes')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(full)
    payload = ET.tostring(full, encoding='utf-8', xml_declaration=True)
    if args.output.exists() and args.output.read_bytes() != payload:
        raise ValueError(f'Workbook already exists with different content: {args.output}')
    if not args.output.exists():
        args.output.write_bytes(payload)
    print(json.dumps({'path': str(args.output), 'sha256': sha256(payload).hexdigest(),
                      'warehouse_rows': source_counts, 'worksheets': len(full.find('worksheets')),
                      'dashboards': [page['title'] for page in PAGES], 'actions': len(actions)}))


if __name__ == '__main__':
    main()

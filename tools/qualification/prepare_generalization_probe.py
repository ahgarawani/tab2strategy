"""Prepare an explicitly unverified three-chart Tableau candidate and SQL oracles.

This modifies a copy of an existing native workbook. It is not an independently
authored holdout and must be opened/executed in genuine Tableau before acceptance.
The current migration adapter must reject its filters and mixed grouping grains.
"""
import argparse
import copy
import csv
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys
import uuid
import xml.etree.ElementTree as ET

import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.adapters.tableau_xml import _xml_content, parse_workbook
from service.adapters.migration import normalize
from service.adapters.dashboard_translation import plan_dashboard
from service.adapters.settings import worker_settings as load_settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=ROOT / 'inputs/nyc311_resolution.twb')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if (args.output / 'manifest.json').exists():
        raise ValueError('Existing probe evidence; choose a fresh directory')
    args.output.mkdir(parents=True, exist_ok=True)
    source_bytes = _xml_content(args.source)
    root = ET.fromstring(source_bytes)
    # Do not propagate Desktop machine/license fingerprints into new fixtures.
    for key in list(root.attrib):
        if key.startswith('_.fcp.WorkbookFingerprinting'):
            del root.attrib[key]
    for tag in ('windows', 'thumbnails'):
        element = root.find(tag)
        if element is not None:
            root.remove(element)
    sheets = root.find('worksheets')
    wanted = ['Requests by Agency', 'Resolution Hours by Agency', 'Requests by Borough']
    for sheet in list(sheets):
        if sheet.get('name') not in wanted:
            sheets.remove(sheet)
    if {s.get('name') for s in sheets} != set(wanted):
        raise ValueError('Expected source worksheet families are absent')
    source = root.find('./datasources/datasource')
    status = source.find("./column[@name='[status]']")
    if status is None:
        raise ValueError('Status source field missing')
    dsid = source.get('name')
    for sheet in sheets:
        view = sheet.find('./table/view')
        deps = view.find('datasource-dependencies')
        if deps.find("./column[@name='[status]']") is None:
            deps.append(copy.deepcopy(status))
        ET.SubElement(deps, 'column-instance', column='[status]', derivation='None',
                      name='[none:status:nk]', pivot='key', type='nominal')
        filt = ET.Element('filter', {'class': 'categorical', 'column': f'[{dsid}].[none:status:nk]'})
        ET.SubElement(filt, 'groupfilter', function='member', level='[none:status:nk]', member='"Closed"')
        view.insert(len(view) - 1, filt)
        old = sheet.find('simple-id')
        if old is not None:
            old.set('uuid', '{' + str(uuid.uuid5(uuid.NAMESPACE_URL, 'stc-probe/' + sheet.get('name'))).upper() + '}')
    dashboards = root.find('dashboards')
    dashboards.clear()
    dash = ET.SubElement(dashboards, 'dashboard', name='NYC311 Generalization Probe')
    ET.SubElement(dash, 'style')
    ET.SubElement(dash, 'size', maxheight='900', maxwidth='1500', minheight='900', minwidth='1500')
    zones = ET.SubElement(dash, 'zones')
    layout = ET.SubElement(zones, 'zone', {'id': '1', 'type-v2': 'layout-basic',
                                        'x': '0', 'y': '0', 'w': '100000', 'h': '100000'})
    for i, name in enumerate(wanted):
        ET.SubElement(layout, 'zone', id=str(i + 2), name=name,
                      x=str(800 + i * 33000), y='1000', w='32400', h='98000')
    # Sheet-level filters share the same policy; interactive selector authoring
    # and its cross-sheet UI behavior remain a separate, unverified requirement.
    target = args.output / 'nyc311_generalization_candidate.twb'
    ET.ElementTree(root).write(target, encoding='utf-8', xml_declaration=True)
    inventory = parse_workbook(target)
    (args.output / 'inventory.json').write_text(json.dumps(inventory, indent=2))
    (args.output / 'workbook_ir.json').write_text(json.dumps(asdict(normalize(inventory)), indent=2))
    rejection = None
    try:
        plan_dashboard(target, 'NYC311 Generalization Probe', 'A' * 32, 'B' * 32)
    except ValueError as error:
        rejection = str(error)
    if rejection is None:
        raise ValueError('Unqualified filtered/mixed-grain dashboard was silently accepted')
    settings = load_settings()
    sql = {
        'requests_by_agency': 'SELECT agency, COUNT(unique_key) AS requests FROM public_data.nyc311 WHERE status = %s GROUP BY agency',
        'requests_by_borough': 'SELECT borough, COUNT(unique_key) AS requests FROM public_data.nyc311 WHERE status = %s GROUP BY borough',
        'duration_by_agency': "SELECT agency, AVG(CASE WHEN closed_date >= created_date THEN EXTRACT(EPOCH FROM (DATE_TRUNC('minute', closed_date) - DATE_TRUNC('minute', created_date))) / 3600.0 END) AS avg_resolution_hours FROM public_data.nyc311 WHERE status = %s GROUP BY agency",
    }
    with psycopg.connect(host='127.0.0.1', port=settings.get('PGHOST_PORT', '54329'),
                         dbname=settings.get('PGDATABASE', 'stc_poc'), user='poc_migration_ro',
                         password=settings['POC_READER_PASSWORD']) as pg:
        with pg.cursor() as cur:
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            for state, status_value in [('closed', 'Closed'), ('open', 'Open')]:
                for name, query in sql.items():
                    cur.execute(query, [status_value])
                    with (args.output / (state + '_' + name + '.csv')).open('w', newline='') as f:
                        writer = csv.writer(f)
                        writer.writerow([c.name for c in cur.description])
                        writer.writerows(cur.fetchall())
    report = {
        'source_sha256': sha256(source_bytes).hexdigest(),
        'candidate_sha256': sha256(target.read_bytes()).hexdigest(),
        'tableau_opened_and_executed': False, 'schema_validation_passed': None,
        'independent_holdout': False, 'origin': 'Generated mutation of known native source',
        'worksheet_count': len(inventory['worksheets']),
        'shared_filter_policy': 'status = Closed on all three sheets; Open is an alternate test state',
        'interactive_filter_control_verified': False, 'strategy_migrated': False,
        'conversion_status': 'unsupported_explicit', 'adapter_rejection': rejection,
        'additional_requirements': ['Three chart layout', 'Agency and Borough grains',
                                    'Shared filter scope and selection/clear behavior'],
        'source_execution_blocker': 'Windows PowerShell executable returned Permission denied in this session',
        'reference_queries': sql,
        'artifacts': {p.name: sha256(p.read_bytes()).hexdigest()
                      for p in sorted(args.output.iterdir()) if p.is_file()},
    }
    (args.output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('worksheet_count', 'tableau_opened_and_executed',
                                          'strategy_migrated', 'conversion_status', 'adapter_rejection')}, indent=2))


if __name__ == '__main__':
    main()

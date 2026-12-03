"""Prepare course practice files and independently computed local checkpoints.

Does not execute supplied code, load .env, connect to vendors, or alter the warehouse.
Original archive members remain byte-identical; normalized CSVs have explicit policy.
"""
import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]


def file_hash(path):
    digest = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def rows(payload):
    import openpyxl
    workbook = openpyxl.load_workbook(BytesIO(payload), read_only=True, data_only=True)
    try:
        return {sheet.title: list(sheet.iter_rows(values_only=True)) for sheet in workbook}
    finally:
        workbook.close()


def number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('Missing or invalid numeric input in course fixture')
    return Decimal(str(value))


def write_csv(path, columns, data):
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'outputs/course_exercises')
    args = parser.parse_args()
    config = json.loads((ROOT / 'config/study_exercises.json').read_text())
    archive = ROOT / config['archive']
    archive_hash = file_hash(archive)
    args.output.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output / 'manifest.json'
    if manifest_path.exists() and json.loads(manifest_path.read_text())['archive_sha256'] != archive_hash:
        raise ValueError('Different source archive: choose a new output directory')
    payloads, manifest = {}, []
    with ZipFile(archive) as source:
        index = source.infolist()
        for item in config['resources']:
            member = PurePosixPath(item['path'])
            info = source.getinfo(str(member))
            if member.is_absolute() or '..' in member.parts or any(':' in p for p in member.parts):
                raise ValueError('Unsafe archive member')
            if info.file_size > 10 * 1024 * 1024 or (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Oversized or symlink archive member')
            payload = source.read(info)
            target = args.output / 'files' / str(member)
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = sha256(payload).hexdigest()
            if target.exists() and file_hash(target) != digest:
                raise ValueError('Practice source file modified; preserve it and choose a new output directory')
            if not target.exists():
                target.write_bytes(payload)
            payloads[item['id']] = payload
            manifest.append({**item, 'bytes': len(payload), 'sha256': digest})
    prepared = args.output / 'prepared'
    prepared.mkdir(exist_ok=True)
    checkpoints = {}
    restaurant = rows(payloads['restaurant'])['Restaurant Sales']
    restaurant = [r for r in restaurant[1:] if r[0] is not None]
    grouped = defaultdict(Decimal)
    for row in restaurant:
        grouped[row[1]] += number(row[9])
    checkpoints['restaurant'] = {
        'rows': len(restaurant), 'distinct_order_ids': len({r[0] for r in restaurant}),
        'sum_quantity': str(sum((number(r[7]) for r in restaurant), Decimal(0))),
        'total_price': str(sum(grouped.values(), Decimal(0))),
        'by_order_type': {str(k): str(v) for k, v in sorted(grouped.items())},
        'quantity_price_discrepancies': sum(abs(number(r[7]) * number(r[8]) - number(r[9])) > Decimal('.000001') for r in restaurant),
    }
    write_csv(prepared / 'restaurant_by_order_type.csv', ['order_type', 'total_price'], sorted(grouped.items()))

    revenue = next(iter(rows(payloads['yearly_revenue']).values()))
    if tuple(revenue[2][:3]) != ('Day', 'Year', 'Revenue'):
        raise ValueError('Yearly Revenue header moved')
    valid, rejected = [], []
    raw_years, valid_years = defaultdict(list), defaultdict(list)
    for row_number, row in enumerate(revenue[3:], 4):
        if row[0] is None:
            continue
        year, amount = int(row[1]), number(row[2])
        raw_years[year].append(amount)
        if not isinstance(row[0], (date, datetime)):
            rejected.append([row_number, str(row[0]), year, amount, 'Day is not a valid Excel date; no inferred correction'])
            continue
        if row[0].year != year:
            raise ValueError('Date/Year mismatch requires another explicit policy')
        valid.append((row[0].date() if isinstance(row[0], datetime) else row[0], year, amount))
        valid_years[year].append(amount)

    def aggregates(values):
        return {str(year): {'rows': len(amounts), 'sum': str(sum(amounts, Decimal(0))),
                           'average': str(sum(amounts, Decimal(0)) / len(amounts)),
                           'min': str(min(amounts)), 'max': str(max(amounts))}
                for year, amounts in sorted(values.items())}

    days = {r[0] for r in valid}
    minimum, maximum = min(days), max(days)
    missing = []
    day = minimum
    while day <= maximum:
        if day not in days:
            missing.append(day.isoformat())
        day += timedelta(days=1)
    checkpoints['yearly_revenue'] = {
        'header_row': 3, 'raw_rows': sum(map(len, raw_years.values())),
        'valid_date_rows': len(valid), 'unique_valid_days': len(days), 'rejected_rows': rejected,
        'missing_calendar_days': missing, 'raw_by_year': aggregates(raw_years),
        'date_validated_by_year': aggregates(valid_years),
        'policy': 'Original preserved; invalid date quarantined in derived CSV, not silently corrected',
    }
    write_csv(prepared / 'yearly_revenue_valid_dates.csv', ['day', 'year', 'revenue'], valid)
    write_csv(prepared / 'yearly_revenue_exceptions.csv', ['excel_row', 'raw_day', 'year', 'revenue', 'reason'], rejected)
    for label, aggregation in [('raw', raw_years), ('valid_dates', valid_years)]:
        write_csv(prepared / f'yearly_revenue_{label}_by_year.csv',
                  ['year', 'rows', 'revenue', 'average_daily_row', 'minimum_row', 'maximum_row'],
                  [(year, len(v), sum(v, Decimal(0)), sum(v, Decimal(0)) / len(v), min(v), max(v))
                   for year, v in sorted(aggregation.items())])

    forecasts = []
    for key in ['forecast', 'forecast_updated']:
        data = next(iter(rows(payloads[key]).values()))
        values = [(str(int(r[1])), str(r[0]), number(r[2])) for r in data[1:] if r[1] is not None]
        if len({r[0] for r in values}) != len(values):
            raise ValueError('Duplicate quarter key')
        forecasts.append({r[0]: {'label': r[1], 'forecast': str(r[2])} for r in values})
        write_csv(prepared / (key + '.csv'), ['quarter_id', 'quarter', 'forecast'], values)
    old, new = forecasts
    checkpoints['forecast'] = {
        'before_rows': len(old), 'after_rows': len(new),
        'added_keys': sorted(set(new) - set(old)), 'removed_keys': sorted(set(old) - set(new)),
        'changed_existing_keys': [k for k in old if k in new and number(old[k]['forecast']) != number(new[k]['forecast'])],
        'before_total': str(sum((number(r['forecast']) for r in old.values()), Decimal(0))),
        'after_total': str(sum((number(r['forecast']) for r in new.values()), Decimal(0))),
        'before': old, 'after': new,
    }
    car = rows(payloads['car_sales'])
    long_rows, car_summary = [], []
    for title, sheet in car.items():
        categories = sheet[2][2:8]
        data = [r for r in sheet[3:] if isinstance(r[1], (int, float))]
        mismatches = 0
        for row in data:
            for name, amount in zip(categories, row[2:8]):
                long_rows.append((row[0], int(row[1]), name, number(amount)))
            mismatches += sum((number(v) for v in row[2:8]), Decimal(0)) != number(row[8])
        car_summary.append({'sheet': title, 'year_rows': len(data),
                            'total_column_sum': str(sum((number(r[8]) for r in data), Decimal(0))),
                            'component_total_mismatches': mismatches})
    write_csv(prepared / 'car_sales_unpivoted.csv', ['fuel_type', 'year', 'vehicle_type', 'units'], long_rows)
    checkpoints['car_sales'] = {'sheets': car_summary, 'normalized_rows': len(long_rows),
                                'total_units': str(sum((r[3] for r in long_rows), Decimal(0))),
                                'policy': 'Unpivot six component categories; exclude the Total column'}

    branch = next(iter(rows(payloads['branch']).values()))
    data = [r for r in branch[1:] if r[0] is not None]
    groups = defaultdict(lambda: {'people': 0, 'salary': Decimal(0), 'compensation': Decimal(0)})
    for row in data:
        group = groups[row[3]]
        group['people'] += 1
        group['salary'] += number(row[4])
        group['compensation'] += sum((number(v) for v in row[4:8]), Decimal(0))
    checkpoints['branch'] = {'rows': len(data), 'unique_employee_ids': len({r[0] for r in data}),
                             'by_branch': groups,
                             'total_salary': str(sum((g['salary'] for g in groups.values()), Decimal(0))),
                             'total_compensation': str(sum((g['compensation'] for g in groups.values()), Decimal(0)))}
    write_csv(prepared / 'branch_compensation.csv', ['branch', 'employees', 'base_salary', 'total_compensation'],
              [(key, v['people'], v['salary'], v['compensation']) for key, v in sorted(groups.items())])
    loot = json.loads(payloads['loot_json'])
    schema = json.loads(payloads['loot_schema'])
    columns = {c['name'] for c in schema['tables'][0]['columnHeaders']}
    if any(set(row) != columns for row in loot):
        raise ValueError('Push API sample JSON/schema mismatch')
    checkpoints['loot'] = {'rows': len(loot), 'columns': len(columns), 'schema_keys_match': True,
                           'raids_in_json_schema': 'RAIDS' in columns,
                           'note': 'Source XLSX preview has ten columns; JSON/schema have eleven. Do not assume all representations match.'}
    checkpoints['health_variants'] = []
    for key in ['health_import', 'health_grouping']:
        data = next(iter(rows(payloads[key]).values()))
        checkpoints['health_variants'].append({'resource': key, 'data_rows': len(data) - 1,
                                              'boro_values': sorted({str(r[3]) for r in data[1:] if r[3] is not None}),
                                              'sha256': sha256(payloads[key]).hexdigest()})
    (args.output / 'checkpoints.json').write_text(json.dumps(checkpoints, indent=2, default=str) + '\n')

    def cell(source, kind='code'):
        return {'cell_type': kind, 'metadata': {}, 'source': source.splitlines(keepends=True),
                **({'execution_count': None, 'outputs': []} if kind == 'code' else {})}

    notebook = {'nbformat': 4, 'nbformat_minor': 5,
                'metadata': {'kernelspec': {'display_name': 'Project .venv (select manually)', 'language': 'python', 'name': 'python3'}},
                'cells': [
                    cell('# Adapted course exercise: inspect the actual migration demo\nRead-only object/data inspection. Use the project virtual environment. No cells contain credentials; no supplied notebook code is executed.\n', 'markdown'),
                    cell("from pathlib import Path\nimport sys\nPROJECT_ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / 'service/adapters/strategy_dashboard.py').exists())\nsys.path.insert(0, str(PROJECT_ROOT))\nfrom service.adapters.settings import worker_settings as load_settings\nfrom service.adapters.strategy_sdk import connect as connection\nfrom importlib.metadata import version\nprint('mstrio-py', version('mstrio-py'))\nsettings = load_settings()  # Never print this mapping.\n"),
                    cell("conn = connection(settings)\ntry:\n    response = conn.get(endpoint='/api/projects')\n    response.raise_for_status()\n    print('Project discovery HTTP', response.status_code)\n    did = '33471CA28E475A0A4A06AEA40219C956'\n    response = conn.get(endpoint=f'/api/v2/dossiers/{did}/definition')\n    response.raise_for_status()\n    definition = response.json()\n    print([(v['name'], v['visualizationType']) for ch in definition['chapters'] for p in ch['pages'] for v in p.get('visualizations', [])])\nfinally:\n    conn.close()\n"),
                    cell("import json\nfrom service.adapters.strategy_dashboard import GridDeployment\nfrom service.adapters.strategy_visual_validation import query_charts\nplan = json.loads((PROJECT_ROOT / 'outputs/dashboard/nyc311_resolution_automated/dashboard_plan.json').read_text())\nstate = json.loads((PROJECT_ROOT / 'outputs/dashboard/nyc311_resolution_automated/dashboard.json').read_text())\nout = PROJECT_ROOT / 'outputs/course_exercises/notebook_check'\nout.mkdir(parents=True, exist_ok=True)\n(out / 'dashboard.json').write_text(json.dumps(state, indent=2))\nconn = connection(settings)\ntry:\n    worker = GridDeployment(conn, plan, out)\n    frame = query_charts(worker, 'agency')\n    print('Agency groups:', len(frame))\n    print('Total requests:', int(frame['Requests'].sum()))\nfinally:\n    conn.close()\n"),
                    cell('## Explain the result\nExpect two native bar definitions, 17 agency groups and 1,000,000 total Requests. This uses the report-local SQL bar path, not the diagnostic Mosaic model. For numeric acceptance use the full reconciliation lab and equivalent references.\n', 'markdown'),
                ]}
    for i, item in enumerate(notebook['cells']):
        item['id'] = 'study-' + str(i)
    (prepared / 'Presenter_Read_Only_Strategy.ipynb').write_text(json.dumps(notebook, indent=2) + '\n')
    manifest_path.write_text(json.dumps({
        'archive': config['archive'], 'archive_sha256': archive_hash,
        'archive_entries': len(index), 'selected_resources': manifest,
        'source_members_unchanged': True, 'vendor_exercises_executed': False,
        'scripts_from_archive_executed': False, 'database_changed': False,
        'checkpoints_scope': 'Local file inspection and arithmetic only; not platform results',
        'prepared_sha256': {p.name: file_hash(p) for p in sorted(prepared.iterdir()) if p.is_file()},
    }, indent=2) + '\n')
    print(json.dumps({'selected_resources': len(manifest), 'output': str(args.output),
                      'restaurant': checkpoints['restaurant'],
                      'yearly_revenue': checkpoints['yearly_revenue'],
                      'forecast_summary': {k: v for k, v in checkpoints['forecast'].items() if k not in ('before', 'after')},
                      'car_sales': checkpoints['car_sales'], 'branch': checkpoints['branch']}, indent=2, default=str))


if __name__ == '__main__':
    main()

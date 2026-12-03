"""Compare retained Strategy chart values with a hash-bound Desktop crosstab."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.application.reconciliation import compare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path, help='Stress target evidence directory')
    args = parser.parse_args()
    target = args.target.resolve()
    plan = json.loads((target/'dashboard_plan.json').read_text())
    check = json.loads((target/'validation/reconciliation.json').read_text())
    source_ir = json.loads((target/'source_ir.json').read_text())
    if (len(source_ir['worksheets']) != 1 or len(plan['charts']) != 1
            or len(plan['metrics']) != 1 or not check['passed']
            or check['source_sha256'] != plan['source_sha256']
            or check['plan_sha256'] != plan['plan_sha256']):
        raise ValueError('A verified stress target and one source worksheet are required')
    fingerprint = plan['source_sha256']
    directory = ROOT/'outputs/source_validation'/fingerprint
    attestation = json.loads((directory/'attestation.json').read_text())
    export = directory/'initial_view.tsv'
    export_hash = sha256(export.read_bytes()).hexdigest()
    if (attestation['source_sha256'] != fingerprint or not attestation.get('initial_view_exported')
            or attestation['artifacts'].get(export.name) != export_hash):
        raise ValueError('Desktop export fingerprint differs from its attestation')
    with export.open(encoding='utf-8-sig', newline='') as stream:
        header, *rows = csv.reader(stream, delimiter='\t')
    group = plan['attribute']['column']
    metric = plan['metrics'][0]
    if (len(header) != 2 or header[0] not in (group, plan['attribute']['name'])
            or not rows or any(len(row) != 2 for row in rows)):
        raise ValueError('Expected the planned two-column Desktop worksheet crosstab')
    validation = target/'validation'
    tableau = validation/'tableau_chart.csv'
    with tableau.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow([group, metric['name']])
        writer.writerows((key, value.replace(',', '')) for key, value in rows)
    tolerance = Decimal(0) if metric['rule'] == 'physical_count_v1' else Decimal('0.000001')
    actual = validation/(metric['column_name']+'_strategy.csv')
    report = {
        'scope': 'Initial Tableau worksheet data versus persisted Strategy chart data',
        'source_sha256': fingerprint,
        'plan_sha256': plan['plan_sha256'],
        'tableau_export_sha256': export_hash,
        'strategy_chart_csv_sha256': sha256(actual.read_bytes()).hexdigest(),
        'result': compare(tableau, actual, [group], tolerance),
    }
    (validation/'tableau_comparison.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report['result'], indent=2))
    return 0 if report['result']['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())

"""Compare native Tableau crosstabs with independently queried SQL references.

The two-column crosstab has an empty measure header. Mapping is explicit per
worksheet. Tableau exports use en-US thousands separators and six duration decimals.
"""
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from service.application.reconciliation import compare


def main():
    exports=ROOT/'outputs/tableau_exports'
    with (ROOT/'outputs/nyc311_reference/agency.csv').open(newline='') as f:
        reference=list(csv.DictReader(f))
    reports={}
    for basename,column,tolerance in [('agency_requests','requests',Decimal('0')),
                                      ('agency_resolution','avg_resolution_hours',Decimal('0.000001'))]:
        original=exports/f'{basename}.tsv'
        normalized=exports/f'{basename}_normalized.csv'
        expected=exports/f'{basename}_sql.csv'
        with original.open(newline='',encoding='utf-8-sig') as f, normalized.open('w',newline='') as out:
            rows=csv.reader(f,delimiter='\t')
            if next(rows) != ['Agency','']:raise ValueError('Unexpected native crosstab header')
            w=csv.writer(out);w.writerow(['agency',column])
            for row in rows:
                if not row:continue
                if len(row)!=2:raise ValueError('Unexpected crosstab shape')
                w.writerow([row[0],row[1].replace(',','')])
        with expected.open('w',newline='') as out:
            w=csv.writer(out);w.writerow(['agency',column])
            w.writerows((r['agency'],r[column]) for r in reference)
        report=compare(normalized,expected,['agency'],tolerance)
        report['evidence']='Native Tableau Desktop crosstab vs independently queried PostgreSQL reference; not Strategy parity'
        report['tableau_export_sha256']=sha256(original.read_bytes()).hexdigest()
        report['normalization']='Explicit worksheet measure mapping; en-US thousands separators removed'
        reports[basename]=report
    path=exports/'reconciliation.json';path.write_text(json.dumps(reports,indent=2)+'\n')
    print(json.dumps(reports,indent=2))
    if not all(r['passed'] for r in reports.values()):raise SystemExit(2)

if __name__=='__main__':main()

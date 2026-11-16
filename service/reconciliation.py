"""Business-key CSV reconciliation independent of vendor adapters."""
from pathlib import Path
from decimal import Decimal, InvalidOperation
import csv

def _csv_rows(path: Path, keys:list[str]):
    with path.open(newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames: raise ValueError(f'{path} missing header')
        if not set(keys).issubset(reader.fieldnames): raise ValueError(f'{path} missing key columns')
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError('Duplicate CSV column names')
        ret={}
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError('Malformed CSV row')
            if any(not row[k].strip() for k in keys):
                raise ValueError('Empty business key')
            key=tuple(row[k] for k in keys)
            if key in ret: raise ValueError(f'Duplicate business key {key} in {path}')
            ret[key]=row
        return reader.fieldnames, ret


def compare(source:Path, target:Path, keys:list[str], tolerance=Decimal('0.0001')):
    if not keys or any(not k for k in keys) or len(keys) != len(set(keys)):
        raise ValueError('Unique nonempty business keys required')
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError('Tolerance must be finite and nonnegative')
    ac,a=_csv_rows(source,keys)
    bc,b=_csv_rows(target,keys)
    errors=[]
    maximum_difference=Decimal(0);numeric_pairs=0
    for col in sorted(set(ac) ^ set(bc)):
        errors.append({'column':col,'issue':'schema_mismatch'})
    if not a and not b:
        errors.append({'issue':'no_data'})
    for k in sorted(set(a)|set(b)):
        if k not in a or k not in b:
            errors.append({'key':k,'issue':'missing_in_source' if k not in a else 'missing_in_target'});continue
        for col in a[k]:
            if col in keys:continue
            if col not in b[k]:
                errors.append({'key':k,'column':col,'issue':'missing_column'});continue
            x,y=(a[k][col] or '').strip(),(b[k][col] or '').strip()
            try:
                dx,dy=Decimal(x),Decimal(y)
                finite=dx.is_finite() and dy.is_finite()
                if finite:
                    numeric_pairs+=1
                    maximum_difference=max(maximum_difference,abs(dx-dy))
                same=finite and abs(dx-dy)<=tolerance
            except InvalidOperation:
                same=x==y
            if not same:
                errors.append({'key':k,'column':col,'source':x,'target':y,'issue':'value_mismatch'})
    return {'passed':not errors,'source_rows':len(a),'target_rows':len(b),
            'mismatch_count':len(errors),'first_mismatches':errors[:200],
            'tolerance_absolute':str(tolerance),
            'maximum_absolute_difference':str(maximum_difference) if numeric_pairs else None}

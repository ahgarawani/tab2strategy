"""Independent raw-row reference evaluator for the bounded stress contracts.

Does not execute the compiler's generated SQL. No LLM or chosen business mappings.
"""

from collections import defaultdict
from decimal import Decimal
from stc_migration.adapters.translation.dashboard_translation import DURATION
from stc_migration.domain.formulas import AGGREGATE


def evaluate(ir, plan, rows):
    fields = {f["source_name"].strip("[]"): f for f in ir["fields"]}
    selected = [r for r in rows if all(r[f["column"]] == f["value"] for f in plan["fixed_filters"])]
    grouped = defaultdict(list)
    for row in selected:
        grouped[row[plan["attribute"]["column"]]].append(row)
    result = []
    for key, values in sorted(grouped.items(), key=lambda item: str(item[0])):
        record = {"group_key": key}
        for metric in plan["metrics"]:
            match = AGGREGATE.fullmatch(metric["source_formula"].strip())
            if not match:
                raise ValueError("Reference expression not supported")
            op, ref = match[1].upper(), match[2]
            base = fields[ref]
            if base["formula"]:
                duration = DURATION.fullmatch(base["formula"].strip())
                if op != "AVG" or not duration:
                    raise ValueError("Reference dependency not supported")
                eligible = []
                for row in values:
                    start, end = row[duration["start"]], row[duration["end"]]
                    if start is not None and end is not None and end >= start:
                        minutes = (
                            end.replace(second=0, microsecond=0)
                            - start.replace(second=0, microsecond=0)
                        ).total_seconds() / 60
                        eligible.append(Decimal(str(minutes)) / Decimal(60))
                numbers = eligible
            else:
                numbers = [row[ref] for row in values if row[ref] is not None]
            if op == "COUNT":
                value = Decimal(len(numbers))
            else:
                numbers = [Decimal(str(n)) for n in numbers]
                if not numbers:
                    value = None
                elif op == "SUM":
                    value = sum(numbers, Decimal(0))
                elif op == "AVG":
                    value = sum(numbers, Decimal(0)) / len(numbers)
                elif op == "MIN":
                    value = min(numbers)
                elif op == "MAX":
                    value = max(numbers)
                else:
                    raise ValueError("Reference aggregate not supported")
            record[metric["name"]] = value
        result.append(record)
    return result

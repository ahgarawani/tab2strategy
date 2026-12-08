"""Rules that turn one Tableau dashboard measure into warehouse SQL.

Each rule has a versioned name, such as physical_count_v1, that the plan records, so a
run shows which verified rule produced each metric. Formulas are matched as whole
strings; anything else raises ValueError and the item goes to review. These are pure
functions on the workbook IR, so they live in the domain and are tested offline.
"""

import re

from stc_migration.domain.formulas import AGGREGATE, IDENTIFIER
from stc_migration.domain.workbook import sql_identifier

DURATION = re.compile(
    r"IF\s+\[(?P<end>[^\[\]]+)\]\s*>=\s*\[(?P<start>[^\[\]]+)\]\s+THEN\s+"
    r"DATEDIFF\s*\(\s*'minute'\s*,\s*\[(?P=start)\]\s*,\s*\[(?P=end)\]\s*\)"
    r"\s*/\s*60(?:\.0+)?\s+END",
    re.I,
)


HOUR_DIFFERENCE = (
    r"""DATEDIFF\s*\(\s*(?P<quote>['"])hour(?P=quote)\s*,\s*"""
    r"\[(?P<start>[A-Za-z_][A-Za-z_0-9]*)\]\s*,\s*"
    r"\[(?P<end>[A-Za-z_][A-Za-z_0-9]*)\]\s*\)"
)
MEAN_HOUR_DIFFERENCE = re.compile(rf"AVG\s*\(\s*{HOUR_DIFFERENCE}\s*\)", re.I)
RATE_WITHIN_HOUR_LIMIT = re.compile(
    r"AVG\s*\(\s*IF\s+NOT\s+ISNULL\(\s*\[(?P<resolved>[^\[\]]+)\]\s*\)\s+THEN\s+"
    rf"IF\s+{HOUR_DIFFERENCE}\s*<=\s*\[Parameters\]\.\[(?P<parameter>[^\[\]]+)\]"
    r"\s+THEN\s+1\s+ELSE\s+0\s+END\s+END\s*\)",
    re.I,
)


def integer_list_parameter(ir, source_name):
    """Resolve one workbook parameter with an explicit integer list and saved default."""
    matches = [item for item in ir.get("parameters", ()) if item.get("source_name") == source_name]
    if len(matches) != 1:
        raise ValueError(f"No unique Tableau parameter {source_name}")
    item = matches[0]
    if item["datatype"] != "integer" or item["domain_type"] != "list":
        raise ValueError(f"Tableau parameter {source_name} requires a fixed integer list")
    literals = [item["default"], *(member.get("value") for member in item["members"])]
    if any(
        not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,10}", value)
        for value in literals
    ):
        raise ValueError(f"Invalid Tableau integer parameter value in {source_name}")
    default, *values = map(int, literals)
    if default not in values or len(values) != len(set(values)):
        raise ValueError(f"Invalid default or repeated members in Tableau parameter {source_name}")
    return {"name": item["name"], "source_name": source_name, "default": default, "values": values}


def hour_metric_reference(ir, field, scoped, parameter_values):
    formula = (field["formula"] or "").strip()
    average = MEAN_HOUR_DIFFERENCE.fullmatch(formula)
    rate = RATE_WITHIN_HOUR_LIMIT.fullmatch(formula)
    if not (match := average or rate):
        return None
    start, end = match["start"], match["end"]
    for name in (start, end):
        source = scoped.get(name)
        if not source or source["formula"] or source["datatype"] != "datetime":
            raise ValueError("Hour difference requires physical datetime inputs")
    a, b = sql_identifier(start), sql_identifier(end)
    difference = f"EXTRACT(EPOCH FROM (DATE_TRUNC('hour', {b}) - DATE_TRUNC('hour', {a}))) / 3600.0"
    rule = "avg_hour_boundaries_v1"
    parameter = None
    if rate:
        if rate["resolved"] != end:
            raise ValueError("The unresolved-row guard must use the end timestamp")
        parameter = integer_list_parameter(ir, f"[{rate['parameter']}]")
        value = parameter_values.get(parameter["source_name"], parameter["default"])
        if type(value) is not int or value not in parameter["values"]:
            raise ValueError(
                f"Value is outside the Tableau parameter domain for {parameter['name']}"
            )
        parameter["selected"] = value
        # The outer IF excludes unresolved rows; the inner ELSE keeps failed comparisons as zero.
        difference = f"CASE WHEN {b} IS NOT NULL THEN CASE WHEN {difference} <= {value} THEN 1.0 ELSE 0.0 END END"
        rule = "fraction_within_hour_limit_v1"
    return {
        "source_id": field["id"],
        "name": field["caption"],
        "source_formula": field["formula"],
        "sql_expression": f"AVG({difference})",
        "rule": rule,
        "data_type": {"type": "numeric", "precision": 38, "scale": 12},
        "required_timestamp_columns": [start, end],
        **({"parameter": parameter} if parameter else {}),
    }


def compile_dashboard_metric(ir, field_id, *, parameter_values=None):
    """Convert one dashboard measure to SQL, or raise if no verified rule fits.

    Rules: physical_count_v1 (COUNT of a column), physical_numeric_aggregate_v1
    (SUM/AVG/MIN/MAX of a numeric column) and avg_guarded_minute_duration_v1
    (AVG of a calculated hours-between-two-timestamps field). Returns the
    metric's name, SQL expression, rule and Strategy data type. Direct hour
    boundaries and parameterized in-target rates also have SQL reference rules.
    """
    fields = {f["id"]: f for f in ir["fields"]}
    f = fields[field_id]
    scoped = {
        x["source_name"].strip("[]"): x
        for x in ir["fields"]
        if x["datasource_id"] == f["datasource_id"]
    }
    if hour_metric := hour_metric_reference(ir, f, scoped, parameter_values or {}):
        return hour_metric
    match = AGGREGATE.fullmatch((f["formula"] or "").strip())
    if not match or f["unresolved_references"]:
        raise ValueError("Dashboard metric has no verified aggregate rule")
    op, ref = match[1].upper(), match[2]
    base = scoped.get(ref)
    if not base:
        raise ValueError("Unresolved calculation input")
    if op == "COUNT" and not base["formula"] and IDENTIFIER.fullmatch(ref):
        return {
            "source_id": f["id"],
            "name": f["caption"],
            "source_formula": f["formula"],
            "sql_expression": "COUNT(" + sql_identifier(ref) + ")",
            "rule": "physical_count_v1",
            "data_type": {"type": "int64", "precision": 0, "scale": 0},
            "required_timestamp_columns": [],
        }
    if (
        op in ("SUM", "AVG", "MIN", "MAX")
        and not base["formula"]
        and base["datatype"] in ("integer", "real", "decimal")
        and IDENTIFIER.fullmatch(ref)
    ):
        return {
            "source_id": f["id"],
            "name": f["caption"],
            "source_formula": f["formula"],
            "sql_expression": op + "(" + sql_identifier(ref) + ")",
            "rule": "physical_numeric_aggregate_v1",
            "data_type": {"type": "numeric", "precision": 38, "scale": 12},
            "required_timestamp_columns": [],
        }
    duration = DURATION.fullmatch((base["formula"] or "").strip())
    if op != "AVG" or not duration or base["unresolved_references"]:
        raise ValueError("Calculated dependency requires a verified row-to-aggregate rule")
    start, end = duration["start"], duration["end"]
    for name in (start, end):
        column = scoped.get(name)
        if (
            not column
            or column["formula"]
            or column["datatype"] != "datetime"
            or not IDENTIFIER.fullmatch(name)
        ):
            raise ValueError("Duration requires physical datetime inputs")
    a, b = sql_identifier(start), sql_identifier(end)
    row = (
        f"CASE WHEN {b} >= {a} THEN EXTRACT(EPOCH FROM "
        f"(DATE_TRUNC('minute', {b}) - DATE_TRUNC('minute', {a}))) / 3600.0 END"
    )
    return {
        "source_id": f["id"],
        "name": f["caption"],
        "source_formula": f["formula"],
        "row_source_id": base["id"],
        "row_source_formula": base["formula"],
        "sql_expression": "AVG(" + row + ")",
        "rule": "avg_guarded_minute_duration_v1",
        "data_type": {"type": "numeric", "precision": 38, "scale": 12},
        "required_timestamp_columns": [start, end],
    }

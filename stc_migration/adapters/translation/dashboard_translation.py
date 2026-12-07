"""Bounded two-chart dashboard translation from native Tableau metadata.

SQL projection remains an explicit fallback. Chart authoring is a separate,
deterministic UI adapter; no private Strategy API definitions are generated.
"""

from hashlib import sha256
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict
from stc_migration.adapters.tableau.workbook_xml import parse_workbook, _xml_content
from stc_migration.domain.workbook import normalize, sql_identifier
from stc_migration.domain.formulas import AGGREGATE, IDENTIFIER
from stc_migration.adapters.strategy.model import GUID
from pathlib import Path

DURATION = re.compile(
    r"IF\s+\[(?P<end>[^\[\]]+)\]\s*>=\s*\[(?P<start>[^\[\]]+)\]\s+THEN\s+"
    r"DATEDIFF\s*\(\s*'minute'\s*,\s*\[(?P=start)\]\s*,\s*\[(?P=end)\]\s*\)"
    r"\s*/\s*60(?:\.0+)?\s+END",
    re.I,
)


def compile_dashboard_metric(ir, field_id):
    """Convert one dashboard measure to SQL, or raise if no verified rule fits.

    Rules: physical_count_v1 (COUNT of a column), physical_numeric_aggregate_v1
    (SUM/AVG/MIN/MAX of a numeric column) and avg_guarded_minute_duration_v1
    (AVG of a calculated hours-between-two-timestamps field). Returns the
    metric's name, SQL expression, rule and Strategy data type.
    """
    fields = {f["id"]: f for f in ir["fields"]}
    f = fields[field_id]
    scoped = {
        x["source_name"].strip("[]"): x
        for x in ir["fields"]
        if x["datasource_id"] == f["datasource_id"]
    }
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


def direct_postgres_source(ir):
    """Return the workbook's single source and its (schema, table), or raise if it
    is not one direct PostgreSQL table without joins, custom SQL or parameters.
    """
    if len(ir["sources"]) != 1 or ir["parameters"]:
        raise ValueError("One direct source without parameters required")
    source = ir["sources"][0]
    parts = (source["table"] or "").split(".")
    if (
        source["connection"].get("class") != "postgres"
        or source["joins"]
        or source["custom_sql"]
        or len(parts) != 2
        or not all(IDENTIFIER.fullmatch(part) for part in parts)
    ):
        raise ValueError("Direct PostgreSQL schema.table required")
    return source, parts


def plan_dashboard(path, dashboard, datasource_id, folder_id, target_name=None):
    """Plan the original two-chart dashboard: exactly two equal, side-by-side,
    unfiltered bar charts sharing one text grouping.

    Superseded for new work by `plan_visual_dashboard`. Returns (plan, ir).
    """
    path = Path(path)
    if not all(GUID.fullmatch(x) for x in (datasource_id, folder_id)):
        raise ValueError("Valid target datasource and folder IDs required")
    ir = asdict(normalize(parse_workbook(path)))
    source, (namespace, table) = direct_postgres_source(ir)
    worksheets = {sheet["name"]: sheet for sheet in ir["worksheets"]}
    # Select the default desktop layout, excluding duplicate phone layouts.
    root = ET.fromstring(_xml_content(path))
    if root.findall("./datasources/datasource//filter"):
        raise ValueError("Datasource filters require a separate translation rule")
    if root.findall("./actions/action"):
        raise ValueError("Workbook actions require a separate interaction adapter")
    nodes = [d for d in root.findall("./dashboards/dashboard") if d.get("name") == dashboard]
    if len(nodes) != 1:
        raise ValueError("Select exactly one native dashboard")
    zones = nodes[0].find("zones")
    selected = [z for z in zones.iter("zone") if z.get("name")] if zones is not None else []
    if len(selected) != 2 or len({z.get("name") for z in selected}) != 2:
        raise ValueError("This adapter requires exactly two worksheet zones")
    selected.sort(key=lambda z: (int(z.get("y", "0")), int(z.get("x", "0"))))
    a, b = selected
    if int(a.get("y", "0")) != int(b.get("y", "0")) or int(a.get("x", "0")) + int(
        a.get("w", "0")
    ) > int(b.get("x", "0")):
        raise ValueError("This adapter requires two non-overlapping charts side by side")
    if (
        abs(int(a.get("w", "0")) - int(b.get("w", "0"))) > 1000
        or abs(int(a.get("h", "0")) - int(b.get("h", "0"))) > 1000
    ):
        raise ValueError("This UI layout rule requires approximately equal-sized chart zones")
    charts, metrics, dimension = [], [], None
    for index, zone in enumerate(selected):
        sheets = [
            s for s in root.findall("./worksheets/worksheet") if s.get("name") == zone.get("name")
        ]
        if len(sheets) != 1:
            raise ValueError("Dashboard zone must resolve to exactly one worksheet")
        raw_sheet = sheets[0]
        sheet = worksheets[zone.get("name")]
        if raw_sheet.findall(".//sort") or any(list(e) for e in raw_sheet.findall(".//encodings")):
            raise ValueError(
                "Explicit sorts and additional mark encodings require separate translation rules"
            )
        if sheet["filters"] or any(t not in ("Automatic", "Bar") for t in sheet["mark_types"]):
            raise ValueError("Only unfiltered automatic/bar worksheets are supported")
        row = re.fullmatch(r"\[([^\]]+)\]\.\[none:([^:\]]+):nk\]", sheet["rows_expression"])
        col = re.fullmatch(r"\[([^\]]+)\]\.\[usr:([^:\]]+):qk\]", sheet["columns_expression"])
        if not row or not col or row[1] != source["id"] or col[1] != source["id"]:
            raise ValueError("Discrete dimension rows and calculated measure columns required")
        fields = {
            f["source_name"].strip("[]"): f for f in ir["fields"] if f["datasource_id"] == row[1]
        }
        attr = fields.get(row[2])
        if (
            not attr
            or attr["formula"]
            or attr["datatype"] != "string"
            or not IDENTIFIER.fullmatch(row[2])
        ):
            raise ValueError("Physical text grouping required")
        if dimension and dimension["source_id"] != attr["id"]:
            raise ValueError("Both charts must share the same source grouping")
        dimension = {"source_id": attr["id"], "name": attr["caption"], "column": row[2]}
        measure = fields.get(col[2])
        if not measure:
            raise ValueError("Measure binding unresolved")
        metric = compile_dashboard_metric(ir, measure["id"])
        metric["column_name"] = "metric_value" if index == 0 else "metric_value_" + str(index)
        metrics.append(metric)
        charts.append(
            {
                "source_worksheet": sheet["name"],
                "title": sheet["name"],
                "metric_source_id": metric["source_id"],
                "metric_name": metric["name"],
                "group_name": dimension["name"],
                "visualization": "horizontal_bar",
                "source_zone": {k: int(zone.get(k, "0")) for k in ("x", "y", "w", "h")},
            }
        )
    key = sql_identifier(dimension["column"])
    sql = (
        "SELECT "
        + key
        + ' AS "group_key", '
        + ", ".join(
            m["sql_expression"] + " AS " + sql_identifier(m["column_name"]) for m in metrics
        )
        + " FROM "
        + sql_identifier(namespace)
        + "."
        + sql_identifier(table)
        + " GROUP BY "
        + key
    )
    plan = {
        "revision": "two-horizontal-bars-v1",
        "source_sha256": ir["source_sha256"],
        "source_dashboard": dashboard,
        "target_mode": "freeform_sql_projection",
        "consumes_mosaic_model": False,
        "attribute": dimension,
        "metrics": metrics,
        "charts": charts,
        "folder_id": folder_id,
        "report_source": {"datasource_id": datasource_id, "namespace": namespace, "table": table},
        "source_sql": sql,
        "limitations": [
            "SQL projection uses report-local objects; direct Mosaic consumption is unfinished",
            "Chart authoring uses version-sensitive browser UI automation",
            "Unfiltered two-chart desktop layout only; mobile layouts/interactions excluded",
        ],
    }
    if target_name:
        plan["target_name"] = target_name
    digest = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan.update(
        plan_sha256=digest, name=(target_name or dashboard + " Migrated") + " " + digest[:8]
    )
    return plan, ir


def plan_visual_dashboard(path, dashboard, datasource_id, folder_id, target_name=None):
    """V2: one direct source, one shared text grain, 1–4 bars, fixed equal filters.

    Preserve source formulas. This rule never chooses a preferred business definition.
    Unsupported formulas/types/contexts raise for the estate runner's review queue.
    """
    from stc_migration.domain.visual_ir import Visual, instructions

    if not all(GUID.fullmatch(x) for x in (datasource_id, folder_id)):
        raise ValueError("Valid target datasource and folder IDs required")
    ir = asdict(normalize(parse_workbook(path)))
    source, parts = direct_postgres_source(ir)
    root = ET.fromstring(_xml_content(Path(path)))
    if root.findall("./actions/action") or root.findall("./datasources/datasource//filter"):
        raise ValueError("Actions and datasource filters require review")
    nodes = [d for d in root.findall("./dashboards/dashboard") if d.get("name") == dashboard]
    if len(nodes) != 1:
        raise ValueError("Select exactly one dashboard")
    zones = nodes[0].find("zones")
    selected = [z for z in zones.iter("zone") if z.get("name")] if zones is not None else []
    selected.sort(key=lambda z: (int(z.get("y", "0")), int(z.get("x", "0"))))
    if not 1 <= len(selected) <= 4 or len({z.get("name") for z in selected}) != len(selected):
        raise ValueError("One to four unique worksheet zones required")
    fields = {
        f["source_name"].strip("[]"): f for f in ir["fields"] if f["datasource_id"] == source["id"]
    }
    charts, metrics, dimension, filter_contract = [], [], None, None
    for index, zone in enumerate(selected):
        sheets = [
            s for s in root.findall("./worksheets/worksheet") if s.get("name") == zone.get("name")
        ]
        if len(sheets) != 1:
            raise ValueError("Dashboard zone must resolve to exactly one worksheet")
        raw = sheets[0]
        aggregation = raw.find("./table/view/aggregation")
        if (
            aggregation is None
            or aggregation.get("value") != "true"
            or len(raw.findall("./table/panes/pane")) != 1
        ):
            raise ValueError("Explicit aggregate mode and one mark pane required")
        if raw.findall(".//sort") or any(list(e) for e in raw.findall(".//encodings")):
            raise ValueError("Sorts and extra mark encodings require review")
        rows, cols = raw.findtext("./table/rows"), raw.findtext("./table/cols")
        discrete = r"\[([^\]]+)\]\.\[none:([^:\]]+):nk\]"
        continuous = r"\[([^\]]+)\]\.\[usr:([^:\]]+):qk\]"
        row, col = re.fullmatch(discrete, rows or ""), re.fullmatch(continuous, cols or "")
        visual = "horizontal_bar"
        if not row or not col:
            row, col = re.fullmatch(discrete, cols or ""), re.fullmatch(continuous, rows or "")
            visual = "vertical_bar"
        if not row or not col or row[1] != source["id"] or col[1] != source["id"]:
            raise ValueError("One physical text category and one aggregate measure required")
        if any(m.get("class") not in ("Bar", "Automatic") for m in raw.findall(".//mark")):
            raise ValueError("Mark type requires a separately qualified UI rule")
        attr, measure = fields.get(row[2]), fields.get(col[2])
        if (
            not attr
            or attr["formula"]
            or attr["datatype"] != "string"
            or not IDENTIFIER.fullmatch(row[2])
        ):
            raise ValueError("Physical text grouping required")
        if dimension and dimension["source_id"] != attr["id"]:
            raise ValueError("Mixed visual grains require separate datasets and review")
        dimension = {"source_id": attr["id"], "name": attr["caption"], "column": row[2]}
        if not measure:
            raise ValueError("Measure binding unresolved")
        metric = compile_dashboard_metric(ir, measure["id"])
        if any(
            m["source_id"] == metric["source_id"] or m["name"] == metric["name"] for m in metrics
        ):
            raise ValueError("Duplicate metric bindings require a separate UI rule")
        metric["column_name"] = "metric_value" if not index else f"metric_value_{index}"
        metrics.append(metric)
        filters = []
        for filt in raw.findall(".//filter"):
            match = re.fullmatch(discrete, filt.get("column", ""))
            group = list(filt)
            if (
                filt.get("class") != "categorical"
                or not match
                or match[1] != source["id"]
                or set(filt.attrib) != {"class", "column"}
                or len(group) != 1
                or group[0].tag != "groupfilter"
                or set(group[0].attrib) != {"function", "level", "member"}
                or group[0].get("function") != "member"
                or list(group[0])
                or group[0].get("level") != f"[none:{match[2]}:nk]"
            ):
                raise ValueError("Filter expression has no qualified equality rule")
            field = fields.get(match[2])
            if not field or field["formula"] or field["datatype"] != "string":
                raise ValueError("Filter must reference a physical text field")
            try:
                value = json.loads(group[0].get("member", ""))
            except (ValueError, TypeError):
                raise ValueError("Filter member must be a quoted string") from None
            if not isinstance(value, str) or "\x00" in value:
                raise ValueError("Filter member must be a text literal without NUL")
            sql_identifier(match[2])
            filters.append({"column": match[2], "value": value})
        filters.sort(key=lambda f: (f["column"], f["value"]))
        if filter_contract is not None and filters != filter_contract:
            raise ValueError("Different per-chart filters require separate datasets and review")
        filter_contract = filters
        charts.append(
            Visual(
                zone.get("name"),
                zone.get("name"),
                metric["source_id"],
                metric["name"],
                dimension["name"],
                visual,
                {k: int(zone.get(k, "0")) for k in ("x", "y", "w", "h")},
            ).to_dict()
        )
    key = sql_identifier(dimension["column"])
    predicate = " AND ".join(
        sql_identifier(f["column"]) + " = '" + f["value"].replace("'", "''") + "'"
        for f in filter_contract
    )
    sql = (
        "SELECT "
        + key
        + ' AS "group_key", '
        + ", ".join(
            m["sql_expression"] + " AS " + sql_identifier(m["column_name"]) for m in metrics
        )
        + " FROM "
        + ".".join(sql_identifier(p) for p in parts)
        + (" WHERE " + predicate if predicate else "")
        + " GROUP BY "
        + key
    )
    plan = {
        "revision": "visual-bars-v2",
        "source_sha256": ir["source_sha256"],
        "source_dashboard": dashboard,
        "target_mode": "freeform_sql_projection",
        "consumes_mosaic_model": False,
        "attribute": dimension,
        "metrics": metrics,
        "charts": charts,
        "fixed_filters": filter_contract,
        "folder_id": folder_id,
        "report_source": {"datasource_id": datasource_id, "namespace": parts[0], "table": parts[1]},
        "source_sql": sql,
        "target_name": target_name or dashboard,
        "limitations": [
            "Report-local SQL; no cross-team metric consolidation",
            "Layout normalized to Strategy automatic tiling; palette/font parity unverified",
            "Fixed equality filters compiled into dataset SQL; interactive controls not recreated",
        ],
    }
    plan["ui_instructions"] = instructions(plan)
    digest = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan.update(plan_sha256=digest, name=(target_name or dashboard) + " " + digest[:8])
    return plan, ir

"""Compile a single-datasource Tableau page into explicitly positioned native visuals."""

from dataclasses import asdict
from hashlib import sha256
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from stc_migration.domain.workbook import normalize
from stc_migration.domain.metric_rules import compile_dashboard_metric, integer_list_parameter
from stc_migration.adapters.strategy.dashboard import GridDeployment
from stc_migration.adapters.strategy.model import GUID
from stc_migration.adapters.tableau.workbook_xml import (
    TABLEAU_USER,
    _xml_content,
    parse_workbook,
    saved_action_filter,
)

FIELD = re.compile(r"\[([^\]]+)\]\.\[(usr|none|tmn|sum|avg|cnt|ctd):([^:\]]+):(?:nk|qk)\]")
# A measure on a sheet: a calculated field (usr) or Tableau's own aggregation of a column.
AGGREGATED = ("usr", "sum", "avg", "cnt", "ctd")
# Calculations that only style marks: Tableau's "is this the last mark" highlight.
HIGHLIGHT = re.compile(r"\s*LAST\(\)\s*=\s*0\s*", re.I)
COLUMN_COPY = re.compile(r"\s*\[([A-Za-z_][A-Za-z_0-9]*)\]\s*")
# Tableau number formats the editor reproduces, with its Number Format shortcut.
NUMBER_FORMATS = {"n#,##0": "fixed", "n#,##0.0": "fixed", "p0.0%": "percentage"}
# A KPI the browser check can read: whole numbers, or Strategy's default display.
READABLE_KPI_FORMATS = ("n#,##0", None)
LAYOUT_ZONES = {"layout-basic", "layout-flow", "empty"}


def presentation_only(sheet, fields):
    """Encodings that change how marks look but not which numbers a sheet shows, each
    with the difference it leaves: tooltips, and colour by a last-mark highlight."""
    found = {}
    for encoding in sheet["encodings"]:
        column = encoding.get("column", "")
        match = FIELD.fullmatch(column)
        if encoding["channel"] == "tooltip":
            found[column] = "Tooltip contents are Strategy's defaults."
        elif encoding["channel"] == "color" and match and match[2] == "usr":
            field = fields.get((match[1], match[3]))
            if field and HIGHLIGHT.fullmatch(field.get("formula") or ""):
                found[column] = "The latest mark is not highlighted (a Tableau table calculation)."
    return found


def physical_attribute(fields, source_id, name):
    """The workbook field a sheet groups by; a calculated copy of one column
    (Customer = [destination]) stands for that column."""
    field = fields[source_id, name]
    copy = COLUMN_COPY.fullmatch(field.get("formula") or "")
    if copy and (source_id, copy[1]) in fields:
        return fields[source_id, copy[1]]
    return field


def measure_metric_id(fields, measure):
    """The model metric's source ID for a measure pill."""
    from stc_migration.adapters.strategy.onboarded_metrics import implicit_metric_id

    field = fields[measure[1], measure[3]]
    return field["id"] if measure[2] == "usr" else implicit_metric_id(field["id"], measure[2])


def sheet_filter(node):
    """What one worksheet filter is: ("action", action, member, datasource, column) for
    the trace a dashboard filter action leaves (member None when cleared; datasource and
    column None when the action filters on several fields), ("fixed", datasource, column,
    members) for keep-only members of a column, or None when no recipe covers it."""
    saved = saved_action_filter(node)
    if saved is not None:
        return ("action", saved.action, saved.member, saved.datasource, saved.column)
    groups = list(node)
    column = re.fullmatch(r"\[([^\]]+)\]\.\[(?:Action \(.+\))\]", node.get("column", ""))
    if column and len(groups) == 1 and node.get("class") == "categorical":
        group = groups[0]
        action = group.get(TABLEAU_USER + "ui-action-filter")
        if action and group.get(TABLEAU_USER + "ui-enumeration") == "all":
            return ("action", action, None, None, None)
    fixed = re.fullmatch(r"\[([^\]]+)\]\.\[none:([^:\]]+):nk\]", node.get("column", ""))
    if fixed and node.get("class") == "categorical" and len(groups) == 1:
        group = groups[0]
        members = (
            [group]
            if group.get("function") == "member"
            else list(group)
            if group.get("function") == "union"
            else []
        )
        values = [re.fullmatch(r'"([^"\\]*)"', m.get("member", "")) for m in members]
        if (
            members
            and all(m.get("function") == "member" for m in members)
            and all(values)
            and group.get(TABLEAU_USER + "ui-enumeration") == "inclusive"
        ):
            return ("fixed", fixed[1], fixed[2], [value[1] for value in values])
    return None


def page_fingerprints(source):
    """Fingerprint each page and the definitions it actually depends on."""
    root = ET.fromstring(_xml_content(source))
    inventory = parse_workbook(source)
    sheets = {node.get("name"): node for node in root.findall("./worksheets/worksheet")}
    definitions = {node.get("name"): node for node in root.findall("./datasources/datasource")}
    pages = {node.get("name"): node for node in root.findall("./dashboards/dashboard")}
    by_name = {sheet["name"]: sheet for sheet in inventory["worksheets"]}
    actions = root.findall("./actions/action")
    result = {}
    for page in inventory["dashboards"]:
        name = page["name"]
        references = sorted(page["worksheets"])
        sources = {
            source_id for sheet in references for source_id in by_name[sheet]["datasource_ids"]
        }
        scoped_actions = [
            action
            for action in actions
            if any(
                node.get("dashboard") == name or node.get("worksheet") in references
                for node in action.findall("source")
            )
        ]
        # A custom action with no identifiable source can affect any page.
        scoped_actions.extend(action for action in actions if not action.findall("source"))
        nodes = [
            pages[name],
            *(sheets[sheet] for sheet in references),
            *(definitions[key] for key in sorted(sources)),
            *scoped_actions,
        ]
        parts = [
            ET.canonicalize(ET.tostring(node, encoding="unicode").strip(), strip_text=True)
            for node in nodes
        ]
        result[name] = sha256(json.dumps([root.attrib, parts], sort_keys=True).encode()).hexdigest()
    return result


def chart_shape(sheet, presentation=()):
    """Return (visual, category field, measure field) for a worksheet a chart recipe covers.

    presentation lists encoding columns that only style marks (presentation_only); they
    are left out here and recorded by the caller. Raises ValueError naming what no recipe
    covers yet. The zoned compiler and the readiness check both use this, so the
    prediction matches what a run does.
    """
    if sheet["sorts"] or len(sheet["mark_types"]) != 1:
        raise ValueError(f"Sorts or composite marks require a qualified rule on {sheet['name']}")
    expressions = [sheet[key] or "" for key in ("rows_expression", "columns_expression")]
    row, col = (FIELD.fullmatch(expression) for expression in expressions)
    if any(raw and not field for raw, field in zip(expressions, (row, col), strict=True)):
        raise ValueError("Worksheet shelf expression requires a qualified rule")
    encodings = [e for e in sheet["encodings"] if e.get("column", "") not in presentation]
    encoding = {e["channel"]: FIELD.fullmatch(e.get("column", "")) for e in encodings}
    if len(encoding) != len(encodings):
        raise ValueError("Duplicate mark channels require a qualified rule")
    mark = sheet["mark_types"][0]
    attr = None
    if mark in ("Text", "Automatic") and set(encoding) == {"text"} and not col:
        visual, attr, measure = ("grid" if row else "kpi"), row, encoding["text"]
    elif (
        mark == "Automatic"
        and row
        and col
        and row[2] == "none"
        and col[2] in AGGREGATED
        and encoding
        and set(encoding) <= {"color", "text"}
        and all(e and e[0] == col[0] for e in encoding.values())
    ):
        # Tableau draws a measure against a category as bars; colour and label are the
        # same measure. The caller records the labels and colour scale.
        visual, attr, measure = "horizontal_bar", row, col
    elif mark in ("Bar", "Line", "Area") and row and col and not encoding:
        attr, measure = (row, col) if row[2] == "none" else (col, row)
        visual = (
            ("horizontal_bar" if attr is row else "vertical_bar") if mark == "Bar" else mark.lower()
        )
    elif mark == "Pie" and not row and not col and set(encoding) == {"color", "wedge-size"}:
        visual, attr, measure = "pie", encoding["color"], encoding["wedge-size"]
        if not attr:
            raise ValueError("Pie slices require a qualified category")
    else:
        raise ValueError(f"Unsupported visual binding on {sheet['name']}")
    if (
        not measure
        or measure[2] not in AGGREGATED
        or (attr and (attr[1] != measure[1] or attr[2] not in ("none", "tmn")))
    ):
        raise ValueError(f"Unqualified worksheet field binding on {sheet['name']}")
    return visual, attr, measure


CHART_NAMES = {
    "horizontal_bar": "Bar chart (horizontal)",
    "vertical_bar": "Bar chart",
    "line": "Line chart",
    "area": "Area chart",
    "kpi": "Single number",
    "grid": "Table",
    "pie": "Pie chart",
}
# What each verified metric rule rebuilds, and whether it is fully automatic ("ready")
# or still needs a one-time check in Strategy before runs can rely on it ("check").
METRIC_RULES = {
    "physical_count_v1": ("Count of a column", "ready"),
    "physical_numeric_aggregate_v1": ("Total, average, minimum or maximum of a column", "ready"),
    "avg_guarded_minute_duration_v1": ("Average time between two dates", "ready"),
    "avg_hour_boundaries_v1": ("Average hours between two dates", "check"),
    "fraction_within_hour_limit_v1": ("Share within a target", "check"),
}
CHART_PROBLEMS = (
    (
        "Sorts or composite marks",
        "It is sorted or combines chart types; no recipe covers that yet.",
    ),
    ("Worksheet shelf expression", "Its rows or columns use a calculation no recipe places yet."),
    ("Duplicate mark channels", "It uses the same mark setting twice."),
    ("Unsupported visual binding", "No recipe covers this kind of chart yet."),
    ("Pie slices require", "The pie chart has no category for its slices."),
    ("Unqualified worksheet field binding", "Its fields are arranged in a way no recipe covers."),
)
ZONE_NAMES = {
    "filter": "Filter card",
    "color": "Colour legend",
    "legend": "Legend",
    "bitmap": "Image",
    "web": "Web page",
    "layout-basic": "Layout container",
    "layout-flow": "Layout container",
    "title": "Dashboard title",
    "empty": "Blank space",
    "button": "Button",
    "extension": "Extension",
    "highlighter": "Highlighter",
    "paramctrl": "Parameter control",
}
MARK_NAMES = {
    "Bar": "bar",
    "Line": "line",
    "Area": "area",
    "Circle": "circle",
    "Square": "square",
    "Shape": "shape",
    "Text": "text",
    "Map": "map",
    "Pie": "pie",
    "GanttBar": "Gantt bar",
    "Polygon": "polygon",
    "Multipolygon": "map",
}


def mark_name(marks):
    """A plain name for a chart no recipe covers, from its Tableau mark types."""
    names = list(dict.fromkeys(MARK_NAMES.get(m, m.lower()) for m in marks if m != "Automatic"))
    if not names:
        return "Chart (type chosen by Tableau)"
    if len(names) == 1:
        return names[0].capitalize() + " chart"
    return "Combined chart (" + " and ".join(names) + ")"


def dashboard_readiness(source, dashboard):
    """Say, chart by chart and metric by metric, what the tool can rebuild on its own.

    Offline and read-only. Each item is "ready" (automatic), "check" (automatic once a
    one-time check in Strategy is done) or "manual" (needs a person or a new recipe).
    This predicts the dashboard-layout (zoned) route; a run remains the authority.
    """
    source = Path(source)
    inventory = parse_workbook(source)
    ir = asdict(normalize(inventory))
    root = ET.fromstring(_xml_content(source))
    page = next(
        (d for d in root.findall("./dashboards/dashboard") if d.get("name") == dashboard), None
    )
    if page is None:
        raise ValueError("The dashboard is not in its workbook any more. Refresh the inventory.")
    worksheets = {s["name"]: s for s in ir["worksheets"]}
    fields = {(f["datasource_id"], f["source_name"].strip("[]")): f for f in ir["fields"]}
    raw_sheets = {node.get("name"): node for node in root.findall("./worksheets/worksheet")}
    parsed_sheets = {sheet["name"]: sheet for sheet in inventory["worksheets"]}
    charts, metrics, other, sources = [], {}, {}, set()

    def note(name, state, reason):
        entry = other.setdefault(name, {"name": name, "count": 0, "state": state, "reason": reason})
        entry["count"] += 1

    size = page.find("size")
    if size is None or any(
        size.get("max" + axis) != size.get("min" + axis) or not size.get("max" + axis)
        for axis in ("width", "height")
    ):
        note("Dashboard size", "manual", "Only fixed-size dashboards have a layout recipe.")
    seen = set()
    for zone in page.findall("./zones/zone//zone"):
        sheet = worksheets.get(zone.get("name"))
        if sheet and zone.get("type-v2"):
            # Filter cards and legends carry their chart's name; they are not the chart.
            sheet = None
        if sheet and sheet["name"] in seen:
            continue
        if not sheet:
            kind = zone.get("type-v2") or "unknown"
            if kind == "text":
                continue
            if kind == "paramctrl":
                note(
                    "Parameter control",
                    "check",
                    "Becomes a selector in Strategy after a one-time check.",
                )
            else:
                note(ZONE_NAMES.get(kind, kind), "manual", "No recipe covers this object yet.")
            continue
        seen.add(sheet["name"])
        sources.update(parsed_sheets.get(sheet["name"], {}).get("datasource_ids", ()))
        problem, visual = None, None
        if sheet["filters"]:
            nodes = raw_sheets[sheet["name"]].findall(".//filter")
            if len(nodes) != 1 or saved_action_filter(nodes[0]) is None:
                problem = "It has a filter no recipe recreates yet."
        try:
            visual, _, _ = chart_shape(sheet)
        except ValueError as error:
            problem = problem or next(
                (plain for prefix, plain in CHART_PROBLEMS if str(error).startswith(prefix)),
                str(error),
            )
        used = []
        expressions = [
            sheet["rows_expression"] or "",
            sheet["columns_expression"] or "",
            *(e.get("column", "") for e in sheet["encodings"]),
        ]
        for match in (FIELD.search(text) for text in expressions):
            if not match or match[2] != "usr":
                continue
            field = fields.get((match[1], match[3]))
            if field is None:
                continue
            used.append(field["id"])
            if field["id"] in metrics:
                continue
            try:
                rule = compile_dashboard_metric(ir, field["id"])
            except (ValueError, KeyError):
                metrics[field["id"]] = {
                    "name": field["caption"] or match[3],
                    "formula": field["formula"],
                    "kind": None,
                    "state": "manual",
                    "reason": "No rule rebuilds this calculation yet; create it in Mosaic by hand.",
                }
            else:
                kind, state = METRIC_RULES.get(rule["rule"], (rule["rule"], "ready"))
                metrics[field["id"]] = {
                    "name": rule["name"] or match[3],
                    "formula": field["formula"],
                    "kind": kind,
                    "state": state,
                    "reason": None
                    if state == "ready"
                    else "Needs a one-time check in Strategy before runs can rely on it.",
                }
        charts.append(
            {
                "name": sheet["name"].removeprefix(dashboard + " - "),
                "worksheet": sheet["name"],
                "chart": CHART_NAMES.get(visual) or mark_name(sheet["mark_types"]),
                "state": "manual" if problem else "ready",
                "reason": problem,
                "metrics": [metrics[key]["name"] for key in dict.fromkeys(used)],
            }
        )
    if len(sources) > 1:
        note("Data sources", "manual", "The charts use more than one data source.")
    return {"charts": charts, "metrics": list(metrics.values()), "other": list(other.values())}


def _chart(sheet, raw_worksheets, fields, attrs, metrics, worksheet):
    """One sheet's chart: its filters, shape, metric, grouping and recorded extras."""
    filters = {"action": [], "fixed": []}
    nodes = raw_worksheets[sheet["name"]].findall(".//filter") if sheet["filters"] else []
    for node in nodes:
        kind = sheet_filter(node)
        if kind is None or (worksheet is not None and kind[0] == "action"):
            raise ValueError(f"Worksheet filter requires a qualified rule on {sheet['name']}")
        if kind[0] == "action":
            filters["action"].append((kind[1], kind[2:]))
        else:
            _, datasource, column, members = kind
            field = physical_attribute(fields, datasource, column)
            filters["fixed"].append({"attribute": attrs[field["id"]], "members": members})
    presentation = presentation_only(sheet, fields)
    visual, attr, measure = chart_shape(sheet, presentation)
    metric_id = measure_metric_id(fields, measure)
    group = attrs[physical_attribute(fields, attr[1], attr[3])["id"]] if attr else None
    extras = {}
    if presentation:
        extras["differences"] = sorted(set(presentation.values()))
    if visual == "horizontal_bar":
        styled = {
            e["channel"]
            for e in sheet["encodings"]
            if e.get("column") == measure[0] and e["channel"] in ("text", "color")
        }
        if "text" in styled:
            extras["labels"] = True
        if "color" in styled:
            extras["color_by_value"] = True
    return filters, visual, attr, measure, metric_id, group, extras


def compile_zones(
    source, model, dashboard, folder, *, worksheet=None, preview_only=False, partial=False
):
    """Plan a native Strategy dashboard for a Tableau dashboard, zone by zone.

    With partial, a sheet or object no recipe covers is left out and listed in
    plan["omitted"] with its reason, instead of stopping the plan: what remains is
    built by the pipeline, and the rest by hand or a later recipe.
    """
    inventory = parse_workbook(source)
    ir = asdict(normalize(inventory))
    if (
        model["source_sha256"] != ir["source_sha256"]
        or not model.get("published")
        or not model.get("reconciliation_passed")
        or not all(GUID.fullmatch(value) for value in (folder, model["model_id"]))
    ):
        raise ValueError("A published and reconciled Mosaic model for this workbook is required")
    root = ET.fromstring(_xml_content(source))
    pages = [d for d in root.findall("./dashboards/dashboard") if d.get("name") == dashboard]
    if len(pages) != 1:
        raise ValueError("Select one matching source dashboard")
    page = pages[0]
    size = page.find("size")
    if size is None:
        raise ValueError("Fixed Tableau canvas required")
    width, height = (int(size.get("max" + axis, 0)) for axis in ("width", "height"))
    if min(width, height) <= 0 or (width, height) != tuple(
        int(size.get("min" + axis, 0)) for axis in ("width", "height")
    ):
        raise ValueError("Fixed Tableau canvas required")
    worksheets = {s["name"]: s for s in ir["worksheets"]}
    fields = {(f["datasource_id"], f["source_name"].strip("[]")): f for f in ir["fields"]}
    raw_worksheets = {node.get("name"): node for node in root.findall("./worksheets/worksheet")}
    saved_filters = {}
    attrs = {a["source_id"]: a for a in model["attributes"]}
    metrics = {m["source_id"]: m for m in model["metrics"]}
    charts, text, dependencies = [], [], set()
    parameters, missing_metrics, timestamp_month_axes = {}, {}, []
    omitted, seen = [], set()

    def leave_out(name, reason):
        if not partial:
            raise ValueError(reason)
        omitted.append({"name": name, "reason": reason})

    for zone in page.findall("./zones/zone//zone"):
        if worksheet is not None and zone.get("name") != worksheet:
            continue
        sheet = worksheets.get(zone.get("name"))
        kind = zone.get("type-v2")
        if sheet and kind:
            leave_out(
                f"{ZONE_NAMES.get(kind, kind)} of {sheet['name']}",
                f"Unsupported Tableau dashboard zone: {kind}",
            )
            continue
        if sheet and sheet["name"] in seen:
            continue
        if not sheet and kind in LAYOUT_ZONES:
            # Containers only group zones whose positions are already absolute.
            continue
        box = {key: int(zone.attrib[key]) for key in ("x", "y", "w", "h")}
        if worksheet is not None:
            box = {"x": 0, "y": 0, "w": 100000, "h": 100000}
        if not sheet:
            if zone.get("type-v2") == "paramctrl":
                reference = zone.get("param", "")
                if reference.startswith("[Parameters]."):
                    name = reference.removeprefix("[Parameters].")
                    if name in parameters:
                        raise ValueError(f"Duplicate Tableau dashboard controls for {name}")
                    parameters[name] = {**integer_list_parameter(ir, name), "zone": box}
                    continue
            if zone.get("type-v2") != "text":
                leave_out(
                    ZONE_NAMES.get(kind or "unknown", kind or "unknown"),
                    f"Unsupported Tableau dashboard zone: {zone.get('type-v2') or 'unknown'}",
                )
                continue
            runs = [
                {"text": run.text or "", "style": dict(run.attrib)}
                for run in zone.findall(".//run")
            ]
            text.append({"zone": box, "runs": runs})
            continue
        seen.add(sheet["name"])
        try:
            chart = _chart(sheet, raw_worksheets, fields, attrs, metrics, worksheet)
        except (ValueError, KeyError) as error:
            reason = str(error) if isinstance(error, ValueError) else f"No model field {error}"
            if not partial:
                raise
            omitted.append({"name": sheet["name"], "reason": reason})
            continue
        chart_filters, visual, attr, measure, metric_id, group, extras = chart
        saved_filters.update({(sheet["name"], a): m for a, m in chart_filters["action"]})
        source_id = measure[1]
        dependencies.add(source_id)
        metric = metrics.get(metric_id)
        if metric is None:
            if not preview_only or worksheet is not None or not ir["parameters"]:
                leave_out(sheet["name"], f"No reconciled Mosaic metric for {sheet['name']}")
                continue
            reference = compile_dashboard_metric(ir, metric_id)
            if reference["rule"] not in {"avg_hour_boundaries_v1", "fraction_within_hour_limit_v1"}:
                raise ValueError(f"No reconciled Mosaic metric for {sheet['name']}")
            missing_metrics[metric_id] = reference
            metric = {**reference, "id": None}
        grain = "month" if attr and attr[2] == "tmn" else "member" if attr else "total"
        allowed_types = {"date"} if grain == "month" else {"string"}
        if grain == "month" and (
            partial or (preview_only and worksheet is None and ir["parameters"])
        ):
            allowed_types.add("datetime")
        if (
            (visual in ("line", "area") and grain != "month")
            or (grain == "month" and visual not in ("line", "area", "vertical_bar"))
            or (group and group["datatype"] not in allowed_types)
        ):
            leave_out(sheet["name"], f"Unqualified target grain on {sheet['name']}")
            continue
        if grain == "month" and group["datatype"] == "datetime" and not partial:
            # A partial plan is checked by its own live run: the editor makes the month
            # attribute and the validator compares calendar months.
            timestamp_month_axes.append(sheet["name"])
        styles = [fmt for rule in sheet["styles"] for fmt in rule["formats"]]
        color = next((f["value"] for f in styles if f["attr"] == "mark-color"), None)
        number = next((f["value"] for f in styles if f["attr"] == "text-format"), None)
        if number and number not in NUMBER_FORMATS:
            extras.setdefault("differences", []).append(
                f"Number format {number} is shown in Strategy's default format."
            )
        name = sheet["name"]
        charts.append(
            {
                "source_worksheet": name,
                "title": name.removeprefix(dashboard + " - "),
                "visualization": visual,
                "metric_name": metric["name"],
                "metric_id": metric["id"],
                "metric_source_id": metric["source_id"],
                "attribute": group,
                "grain": grain,
                "source_zone": box,
                "color": color,
                "number_format": number,
                **extras,
                **({"fixed_filters": chart_filters["fixed"]} if chart_filters["fixed"] else {}),
            }
        )
    expected_charts = (
        1
        if worksheet is not None
        else len(
            {
                z.get("name")
                for z in page.findall(".//zone[@name]")
                if z.get("name") in worksheets and not z.get("type-v2")
            }
        )
        if partial
        else len(page.findall(".//zone[@name]"))
    )
    built = {c["source_worksheet"] for c in charts}
    left = {o["name"] for o in omitted}
    if len(dependencies) != 1 or len(charts) + len(left & worksheets.keys() - built) != (
        expected_charts
    ):
        raise ValueError(
            "Expected a complete single-datasource dashboard with unique worksheet zones"
        )
    if len({c["title"] for c in charts}) != len(charts):
        raise ValueError("Target visual titles must be unique")
    filters = []
    confirmed_filters = set()
    for action in root.findall("./actions/action") if worksheet is None else ():
        action_source = action.find("source")
        if action_source is None or action_source.get("dashboard") != dashboard:
            continue
        activation, command = action.find("activation"), action.find("command")
        if activation is None or command is None:
            raise ValueError("Incomplete dashboard filter action")
        params = {p.get("name"): p.get("value") for p in command.findall("param")}
        controller = action_source.get("worksheet")
        members = {chart["source_worksheet"]: chart for chart in charts}
        if controller is None:
            # Every sheet of the dashboard filters every other, except those excluded.
            excluded = {node.get("name") for node in action_source.findall("exclude-sheet")}
            if (
                activation.attrib != {"auto-clear": "true", "type": "on-select"}
                or command.get("command") != "tsc:tsl-filter"
                or params.get("special-fields") != "all"
                or params.get("target") != dashboard
                or set(filter(None, (params.get("exclude") or "").split(","))) != excluded
            ):
                leave_out(
                    "Filter action " + (action.get("caption") or action.get("name")),
                    "Dashboard action requires a separate translation rule",
                )
                continue
            sources = [c for c in charts if c["source_worksheet"] not in excluded]
            for chart in sources:
                targets = [c["source_worksheet"] for c in sources if c is not chart]
                if chart["grain"] != "total" and targets:
                    filters.append(
                        {
                            "source_worksheet": chart["source_worksheet"],
                            "targets": targets,
                            "clear": "show_all",
                        }
                    )
            for (sheet_name, name), (member, *_) in saved_filters.items():
                if name == action.get("name"):
                    if member is not None:
                        raise ValueError(
                            "A saved selection of a dashboard-wide action requires qualification."
                        )
                    confirmed_filters.add((sheet_name, name))
            continue
        if (
            activation.attrib != {"auto-clear": "true", "type": "on-select"}
            or command.get("command") != "tsc:tsl-filter"
            or params != {"exclude": controller, "special-fields": "all", "target": dashboard}
            or controller not in members
            or members[controller]["grain"] != "member"
        ):
            raise ValueError("Dashboard action requires a separate translation rule")
        targets = [name for name in members if name != controller]
        rule = {"source_worksheet": controller, "targets": targets, "clear": "show_all"}
        attribute = members[controller]["attribute"]
        selections = {}
        for target in targets:
            saved = saved_filters.get((target, action.get("name")))
            if saved is None:
                continue
            member, datasource, column = saved
            field = fields.get((datasource, column))
            if not field or attrs.get(field["id"]) != attribute:
                raise ValueError(
                    f"Saved Tableau action filter differs from the controller on {target}"
                )
            selections[(target, action.get("name"))] = member
        selected = {value for value in selections.values() if value is not None}
        if selected:
            if len(set(selections.values())) != 1 or {t for t, _ in selections} != set(targets):
                raise ValueError(
                    "The saved Tableau action selection must agree across all its targets."
                )
            if members[controller]["visualization"] != "horizontal_bar":
                raise ValueError(
                    "A saved Tableau action selection requires a horizontal bar controller."
                )
            rule["initial_member"] = selected.pop()
        confirmed_filters.update(selections)
        filters.append(rule)
    # A cleared trace of an action this plan does not rebuild changes no number.
    if any(
        key not in confirmed_filters and (worksheet is not None or member is not None)
        for key, (member, *_) in saved_filters.items()
    ):
        raise ValueError("A saved Tableau filter could not be matched to its dashboard action.")
    plan = {
        "revision": "zoned-mosaic-v1",
        "source_sha256": ir["source_sha256"],
        "source_dashboard": dashboard,
        "folder_id": folder,
        "model_id": model["model_id"],
        "canvas": {"width": width, "height": height},
        "charts": sorted(charts, key=lambda c: (c["source_zone"]["y"], c["source_zone"]["x"])),
        "text": text,
        "filters": filters,
        "target_mode": "mosaic",
        "consumes_mosaic_model": True,
    }
    if partial:
        plan.update(partial=True, omitted=omitted)
    if worksheet is not None:
        plan["qualification_scope"] = "worksheet_only"
    if parameters or missing_metrics or timestamp_month_axes:
        bound_parameters = {
            m["parameter"]["source_name"] for m in missing_metrics.values() if m.get("parameter")
        }
        if not bound_parameters <= parameters.keys():
            raise ValueError("The workbook metric parameter requires a dashboard selector.")
        if not preview_only:
            raise ValueError("Zoned model additions and dashboard selectors require qualification.")
        plan["qualification"] = {
            "parameters": list(parameters.values()),
            "metrics": list(missing_metrics.values()),
            "timestamp_month_axes": timestamp_month_axes,
        }
    digest = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return {**plan, "plan_sha256": digest, "name": f"{dashboard} - Tableau migration {digest[:8]}"}


def save_model_dashboard(conn, plan, output, template):
    if not GUID.fullmatch(template or ""):
        raise ValueError("An explicit empty Grid Strategy template is required")
    worker = GridDeployment(conn, plan, output)
    if worker.state.get("dashboard_id"):
        return worker.state
    definition = worker.request("get", f"/api/v2/dossiers/{template}/definition", {200}).json()
    visualizations = [
        viz
        for ch in definition["chapters"]
        for pg in ch["pages"]
        for viz in pg.get("visualizations", [])
    ]
    if definition.get("datasets") or [v["visualizationType"] for v in visualizations] != ["grid"]:
        raise ValueError("Dashboard template must have one empty Grid and no datasets")
    draft = worker.request(
        "post",
        "/api/dossiers/draft/instances",
        {201},
        timeout=180,
        json={"templateId": template, "datasets": [{"id": plan["model_id"]}]},
    ).json()
    did, mid = draft["id"], draft["mid"]
    draft_def = worker.request(
        "get", f"/api/v2/dossiers/{did}/instances/{mid}/definition", {200}
    ).json()
    if [dataset["id"] for dataset in draft_def["datasets"]] != [plan["model_id"]]:
        raise ValueError("Draft does not bind directly to the verified Mosaic model")
    saved = worker.request(
        "post",
        f"/api/documents/{did}/instances/{mid}/saveAs",
        {201},
        timeout=120,
        json={
            "name": plan["name"],
            "folderId": plan["folder_id"],
            "overwrite": False,
            "description": "Tableau dashboard migration in qualification",
        },
    ).json()
    worker.state.update(
        dashboard_id=saved["id"],
        binding_scope="direct_mosaic_model",
        dashboard_template_id=template,
    )
    worker.checkpoint()
    return worker.state

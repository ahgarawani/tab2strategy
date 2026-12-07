"""Compile a single-datasource Tableau page into explicitly positioned native visuals."""

from dataclasses import asdict
from hashlib import sha256
import json
import re
import xml.etree.ElementTree as ET

from stc_migration.domain.workbook import normalize
from stc_migration.adapters.strategy.dashboard import GridDeployment
from stc_migration.adapters.strategy.model import GUID
from stc_migration.adapters.tableau.workbook_xml import _xml_content, parse_workbook

FIELD = re.compile(r"\[([^\]]+)\]\.\[(usr|none|tmn):([^:\]]+):(?:nk|qk)\]")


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


def compile_zones(source, model, dashboard, folder):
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
    attrs = {a["source_id"]: a for a in model["attributes"]}
    metrics = {m["source_id"]: m for m in model["metrics"]}
    charts, text, dependencies = [], [], set()
    for zone in page.findall("./zones/zone//zone"):
        sheet = worksheets.get(zone.get("name"))
        box = {key: int(zone.attrib[key]) for key in ("x", "y", "w", "h")}
        if not sheet:
            if zone.get("type-v2") != "text":
                raise ValueError("Unsupported non-worksheet Tableau zone")
            runs = [
                {"text": run.text or "", "style": dict(run.attrib)}
                for run in zone.findall(".//run")
            ]
            text.append({"zone": box, "runs": runs})
            continue
        if sheet["filters"] or sheet["sorts"] or len(sheet["mark_types"]) != 1:
            raise ValueError("Worksheet filters, sorts or composite marks require a qualified rule")
        expressions = [sheet[key] or "" for key in ("rows_expression", "columns_expression")]
        row, col = (FIELD.fullmatch(expression) for expression in expressions)
        if any(raw and not field for raw, field in zip(expressions, (row, col), strict=True)):
            raise ValueError("Worksheet shelf expression requires a qualified rule")
        encoding = {e["channel"]: FIELD.fullmatch(e.get("column", "")) for e in sheet["encodings"]}
        if len(encoding) != len(sheet["encodings"]):
            raise ValueError("Duplicate mark channels require a qualified rule")
        mark = sheet["mark_types"][0]
        attr = None
        if mark == "Text" and set(encoding) == {"text"} and not col:
            visual, attr, measure = ("grid" if row else "kpi"), row, encoding["text"]
        elif mark in ("Bar", "Line", "Area") and row and col and not encoding:
            attr, measure = (row, col) if row[2] == "none" else (col, row)
            visual = (
                ("horizontal_bar" if attr is row else "vertical_bar")
                if mark == "Bar"
                else mark.lower()
            )
        elif mark == "Pie" and not row and not col and set(encoding) == {"color", "wedge-size"}:
            visual, attr, measure = "pie", encoding["color"], encoding["wedge-size"]
            if not attr:
                raise ValueError("Pie slices require a qualified category")
        else:
            raise ValueError(f"Unsupported visual binding on {sheet['name']}")
        if (
            not measure
            or measure[2] != "usr"
            or (attr and (attr[1] != measure[1] or attr[2] not in ("none", "tmn")))
        ):
            raise ValueError(f"Unqualified worksheet field binding on {sheet['name']}")
        source_id = measure[1]
        dependencies.add(source_id)
        metric = metrics[fields[source_id, measure[3]]["id"]]
        group = attrs[fields[source_id, attr[3]]["id"]] if attr else None
        grain = "month" if attr and attr[2] == "tmn" else "member" if attr else "total"
        if (visual in ("line", "area")) != (grain == "month") or (
            group and group["datatype"] != ("date" if grain == "month" else "string")
        ):
            raise ValueError(f"Unqualified target grain on {sheet['name']}")
        styles = [fmt for rule in sheet["styles"] for fmt in rule["formats"]]
        color = next((f["value"] for f in styles if f["attr"] == "mark-color"), None)
        number = next((f["value"] for f in styles if f["attr"] == "text-format"), None)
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
            }
        )
    if len(dependencies) != 1 or len(charts) != len(page.findall(".//zone[@name]")):
        raise ValueError(
            "Expected a complete single-datasource dashboard with unique worksheet zones"
        )
    if len({c["title"] for c in charts}) != len(charts):
        raise ValueError("Target visual titles must be unique")
    filters = []
    for action in root.findall("./actions/action"):
        action_source = action.find("source")
        if action_source is None or action_source.get("dashboard") != dashboard:
            continue
        activation, command = action.find("activation"), action.find("command")
        if activation is None or command is None:
            raise ValueError("Incomplete dashboard filter action")
        params = {p.get("name"): p.get("value") for p in command.findall("param")}
        controller = action_source.get("worksheet")
        members = {chart["source_worksheet"]: chart for chart in charts}
        if (
            activation.attrib != {"auto-clear": "true", "type": "on-select"}
            or command.get("command") != "tsc:tsl-filter"
            or params != {"exclude": controller, "special-fields": "all", "target": dashboard}
            or controller not in members
            or members[controller]["grain"] != "member"
        ):
            raise ValueError("Dashboard action requires a separate translation rule")
        filters.append(
            {
                "source_worksheet": controller,
                "targets": [name for name in members if name != controller],
                "clear": "show_all",
            }
        )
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

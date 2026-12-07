"""Bind explicit Tableau mark encodings to a saved Mosaic dataset."""

from hashlib import sha256
import json
import re
import xml.etree.ElementTree as ET

from stc_migration.adapters.strategy.model import GUID
from stc_migration.adapters.tableau.workbook_xml import _xml_content
from stc_migration.domain.visual_ir import instructions

DIMENSION = re.compile(r"\[([^\]]+)\]\.\[none:([A-Za-z0-9_]+):nk\]")
MEASURE = re.compile(r"\[([^\]]+)\]\.\[usr:([A-Za-z0-9_]+):qk\]")


def plan_mixed_dashboard(path, ir, model, dashboard, folder, target_name=None):
    if (
        ir["source_sha256"] != model["source_sha256"]
        or not model.get("published")
        or not model.get("reconciliation_passed")
    ):
        raise ValueError(
            "Mixed dashboard requires a qualified published Mosaic revision for its source"
        )
    root = ET.fromstring(_xml_content(path))
    if root.findall("./actions/action") or root.findall("./datasources/datasource//filter"):
        raise ValueError("Mixed dashboard actions or datasource filters require review")
    dashboards = [d for d in ir["dashboards"] if d["name"] == dashboard]
    if len(dashboards) != 1 or len(ir["sources"]) != 1:
        raise ValueError("One matching dashboard and datasource are required")

    def worksheet_zones(zones):
        for zone in zones:
            if zone.get("name"):
                yield zone
            yield from worksheet_zones(zone.get("children", []))

    zones = sorted(worksheet_zones(dashboards[0]["desktop_zones"]), key=lambda z: (z["y"], z["x"]))
    worksheets = {w.get("name"): w for w in root.findall("./worksheets/worksheet")}
    by_source = {
        f["source_name"]: f for f in ir["fields"] if f["datasource_id"] == ir["sources"][0]["id"]
    }
    attributes = {a["source_id"]: a for a in model["attributes"]}
    metrics = {m["source_id"]: m for m in model["metrics"]}
    charts, fields = [], []
    attribute = None
    for zone in zones:
        title = zone["name"]
        worksheet = worksheets.get(title)
        if worksheet is None:
            raise ValueError("Dashboard zone has no matching worksheet")
        pane = worksheet.findall("./table/panes/pane")
        if (
            len(pane) != 1
            or worksheet.findall(".//filter")
            or worksheet.findall(".//sort")
            or worksheet.find("./table/view/aggregation") is None
            or worksheet.find("./table/view/aggregation").get("value") != "true"
        ):
            raise ValueError(
                "Mixed rule requires one unfiltered aggregate pane with default sorting"
            )
        mark_node = pane[0].find("mark")
        mark = mark_node.get("class") if mark_node is not None else None
        encodings = pane[0].findall("./encodings/*")
        if len({e.tag for e in encodings}) != len(encodings):
            raise ValueError("Duplicate mark encodings require review")
        channels = {e.tag: e.get("column") for e in encodings}
        rows, cols = (worksheet.findtext("./table/" + s) or "" for s in ("rows", "cols"))
        if mark == "Pie" and not rows and not cols and set(channels) == {"color", "wedge-size"}:
            visual, key, value = "pie", channels["color"], channels["wedge-size"]
        elif mark == "Text" and not cols and set(channels) == {"text"}:
            visual, key, value = "grid", rows, channels["text"]
        elif mark in ("Bar", "Automatic") and not channels:
            visual, key, value = (
                ("horizontal_bar", rows, cols)
                if DIMENSION.fullmatch(rows)
                else ("vertical_bar", cols, rows)
            )
        else:
            raise ValueError("Mark encodings do not match a qualified mixed-dashboard rule")
        dim = DIMENSION.fullmatch(key or "")
        measure = MEASURE.fullmatch(value or "")
        if not dim or not measure or {dim[1], measure[1]} != {ir["sources"][0]["id"]}:
            raise ValueError("Visual bindings require one physical text category and one metric")
        key_field = by_source.get(f"[{dim[2]}]", {})
        measure_field = by_source.get(f"[{measure[2]}]", {})
        current = attributes.get(key_field.get("id"))
        metric = metrics.get(measure_field.get("id"))
        if (
            not current
            or current["datatype"] != "string"
            or not metric
            or (attribute and current != attribute)
        ):
            raise ValueError(
                "Views must use the same qualified text attribute and published metrics"
            )
        attribute = current
        fields.append(metric)
        charts.append(
            {
                "source_worksheet": title,
                "title": title,
                "metric_source_id": metric["source_id"],
                "metric_name": metric["name"],
                "visualization": visual,
                "group_name": current["name"],
                "source_zone": {k: int(zone[k]) for k in ("x", "y", "w", "h")},
            }
        )
    if (
        not attribute
        or not 2 <= len(charts) <= 4
        or not all(
            GUID.fullmatch(value)
            for value in [folder, model["model_id"], attribute["id"]] + [m["id"] for m in fields]
        )
    ):
        raise ValueError("Mixed dashboard requires two to four charts and valid target bindings")
    # The qualified recipe tiles visuals in a single row.
    width = charts[0]["source_zone"]["w"]
    if width <= 0 or any(
        c["source_zone"] != {"x": index * width, "y": 0, "w": width, "h": 100000}
        for index, c in enumerate(charts)
    ):
        raise ValueError("Source geometry requires a different layout recipe")
    plan = {
        "revision": "visual-mixed-v1",
        "source_sha256": ir["source_sha256"],
        "source_dashboard": dashboard,
        "folder_id": folder,
        "model_id": model["model_id"],
        "target_mode": "mosaic",
        "consumes_mosaic_model": True,
        "attribute": attribute,
        "metrics": fields,
        "charts": charts,
        "fixed_filters": [],
    }
    plan["ui_instructions"] = instructions(plan)
    if target_name:
        plan["target_name"] = target_name
    digest = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return {**plan, "plan_sha256": digest, "name": (target_name or dashboard) + " " + digest[:8]}

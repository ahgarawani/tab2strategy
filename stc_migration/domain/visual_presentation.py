"""Compile explicit source presentation requirements; never infer missing styles."""

import re


def requirements(plan, ir):
    sheets = {s["name"]: s for s in ir["worksheets"]}
    dashboards = [d for d in ir["dashboards"] if d["name"] == plan["source_dashboard"]]
    if len(dashboards) != 1:
        raise ValueError("Unique source dashboard required")
    result = {
        "source_sha256": ir["source_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "source_canvas": dashboards[0].get("size", {}),
        "source_zones": dashboards[0].get("desktop_zones", []),
        "charts": [],
        "unsupported": [
            "Source canvas/zone positioning, typography, labels, axes, number formats and interactions need separate verified UI rules"
        ],
    }
    for chart in plan["charts"]:
        sheet = sheets[chart["source_worksheet"]]
        colors = [
            f["value"]
            for rule in sheet.get("styles", [])
            if rule.get("element") == "mark"
            for f in rule.get("formats", [])
            if f.get("attr") == "mark-color"
        ]
        color = colors[-1] if colors else None
        if color and not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
            raise ValueError("Explicit RGB source color required")
        if any(e.get("channel") == "color" for e in sheet.get("encodings", [])):
            raise ValueError("Data-driven color needs a palette/domain mapping rule")
        result["charts"].append(
            {
                "source_worksheet": chart["source_worksheet"],
                "title": chart["title"],
                "mark_color": color,
                "status": "explicit_source_property" if color else "source_default_unresolved",
            }
        )
    return result

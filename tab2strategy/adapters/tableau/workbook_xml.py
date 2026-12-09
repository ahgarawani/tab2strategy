"""Read-only, intentionally partial Tableau TWB/TWBX XML extractor.

Real Tableau workbook XML varies across versions. This is a conservative extractor,
not a promise of general-purpose semantic or visual parity.
"""

from __future__ import annotations
import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import NamedTuple

MAX_TWB_BYTES = 12 * 1024 * 1024
MAX_TWBX_BYTES = 120 * 1024 * 1024
TABLEAU_USER = "{http://www.tableausoftware.com/xml/user}"


class SavedActionFilter(NamedTuple):
    action: str
    datasource: str
    column: str
    member: str | None


def saved_action_filter(node: ET.Element) -> SavedActionFilter | None:
    """Read the cleared state or one text member of a Tableau action filter."""
    column = re.fullmatch(r"\[([^\]]+)\]\.\[Action \(([^)]+)\)\]", node.get("column", ""))
    if (
        column is None
        or node.get("class") != "categorical"
        or set(node.attrib) != {"class", "column"}
        or len(node) != 1
    ):
        return None
    group = node[0]
    action = group.get(TABLEAU_USER + "ui-action-filter")
    if (
        group.tag != "groupfilter"
        or len(group)
        or not action
        or group.get("level") != f"[{column[2]}]"
        or group.get(TABLEAU_USER + "ui-marker") != "enumerate"
    ):
        return None
    common = {
        "function",
        "level",
        TABLEAU_USER + "ui-action-filter",
        TABLEAU_USER + "ui-enumeration",
        TABLEAU_USER + "ui-marker",
    }
    enumeration = group.get(TABLEAU_USER + "ui-enumeration")
    function = group.get("function")
    if function == "level-members" and enumeration == "all" and set(group.attrib) == common:
        return SavedActionFilter(action, column[1], column[2], None)
    if (
        function == "member"
        and enumeration == "inclusive"
        and group.get(TABLEAU_USER + "ui-domain") == "database"
        and set(group.attrib) == common | {"member", TABLEAU_USER + "ui-domain"}
    ):
        literal = re.fullmatch(r'"([^"\\]+)"', group.get("member", ""))
        if literal:
            return SavedActionFilter(action, column[1], column[2], literal[1])
    return None


def _xml_content(path: Path) -> bytes:
    if path.suffix.lower() == ".twb":
        if path.stat().st_size > MAX_TWB_BYTES:
            raise ValueError("TWB exceeds maximum demo parsing size")
        return path.read_bytes()
    if path.suffix.lower() == ".twbx":
        if path.stat().st_size > MAX_TWBX_BYTES:
            raise ValueError("TWBX exceeds maximum demo archive size")
        with zipfile.ZipFile(path) as zf:
            members = [
                i for i in zf.infolist() if i.filename.lower().endswith(".twb") and not i.is_dir()
            ]
            if len(members) != 1:
                raise ValueError("TWBX must contain exactly one .twb XML member")
            if members[0].file_size > MAX_TWB_BYTES:
                raise ValueError("Expanded TWB exceeds maximum demo parsing size")
            # Read in-memory: do not extract arbitrary paths or bundled data/secrets.
            return zf.read(members[0])
    raise ValueError("Expected .twb or .twbx")


def _clean_physical_table(t: str) -> str:
    # Tableau commonly expresses physical names as [schema].[table].
    return re.sub(r'[\[\]"`]', "", t or "")


def _styles(node):
    return [
        {"element": r.get("element"), "formats": [dict(f.attrib) for f in r.findall("./format")]}
        for r in node.findall("./style/style-rule")
    ]


def _relations(node):
    """Relations under a connection. Newer Tableau versions write the same relation
    twice, as <_.fcp.ObjectModelEncapsulateLegacy.false...relation> and
    <_.fcp.ObjectModelEncapsulateLegacy.true...relation>; each counts once."""
    seen, found = set(), []
    for element in node.iter():
        if element.tag == "relation" or element.tag.endswith("...relation"):
            key = tuple(sorted(element.attrib.items()))
            if key not in seen:
                seen.add(key)
                found.append(element)
    return found


def _zone(node):
    allowed = ("id", "name", "type-v2", "x", "y", "w", "h", "is-fixed", "param", "mode")
    return {
        **{k: node.get(k) for k in allowed if node.get(k) is not None},
        "children": [_zone(z) for z in node.findall("./zone")],
        "formats": [dict(f.attrib) for f in node.findall("./zone-style/format")],
    }


def parse_workbook(path: str | Path) -> dict:
    """Read a .twb or .twbx file and return its raw definitions as a dict.

    Extracts datasources (physical table, connection class and database, never
    credentials), fields with their formulas, parameters, worksheets (rows,
    columns, filters, marks, sorts), dashboards with their zones, and actions.
    Constructs the tool cannot convert safely, such as joins, custom SQL, LOD
    expressions, table calculations and user functions, are listed in
    `risk_flags`. domain.workbook.normalize turns the result into the IR.
    """
    path = Path(path)
    payload = _xml_content(path)
    if b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        raise ValueError("XML DTD/entity declarations are disallowed in the POC")
    root = ET.fromstring(payload)
    if root.tag != "workbook":
        raise ValueError("Not a Tableau workbook root element")

    wb_hash = hashlib.sha256(payload).hexdigest()
    sources = []
    all_fields = []
    parameters = []
    risky_constructs = []
    for ds in root.findall("./datasources/datasource"):
        ds_name = ds.get("name", "")
        ds_caption = ds.get("caption") or ds_name
        if ds_name.lower() in ("parameters", "parameter"):
            for column in ds.findall(".//column"):
                if column.get("param-domain-type") or column.get("value") or column.get("name"):
                    parameters.append(
                        {
                            "name": column.get("caption") or column.get("name"),
                            "source_name": column.get("name"),
                            "default": column.get("value"),
                            "datatype": column.get("datatype"),
                            "domain_type": column.get("param-domain-type"),
                            "range": dict(column.find("range").attrib)
                            if column.find("range") is not None
                            else None,
                            "members": [dict(m.attrib) for m in column.findall("./members/member")],
                        }
                    )
            continue
        # Tableau repeats physical relations in object-graph metadata. Only
        # the datasource connection tree defines this physical mapping; do not
        # count the object-graph copy as a second source table.
        connection_node = ds.find("./connection")
        relations = _relations(connection_node) if connection_node is not None else []
        if not relations:
            relations = ds.findall("./relation")
        physical = [r for r in relations if r.get("type") == "table"]
        custom = [r for r in relations if r.get("type") in ("text", "custom-sql")]
        joins = [r for r in relations if r.get("type") == "join"]
        connection = ds.find("./connection")
        if connection is not None and connection.get("class") == "federated":
            leaves = connection.findall("./named-connections/named-connection/connection")
            if len(leaves) == 1:
                connection = leaves[0]
        safe_connection = {}
        if connection is not None:
            # Do NOT serialize password, username, token or connection raw XML.
            safe_connection = {
                k: connection.get(k) for k in ("class", "dbname") if connection.get(k)
            }
        if joins:
            risky_constructs.append(
                {
                    "type": "join",
                    "datasource": ds_caption,
                    "detail": "Verify relationship cardinality and grain",
                }
            )
        if custom:
            risky_constructs.append(
                {
                    "type": "custom_sql",
                    "datasource": ds_caption,
                    "detail": "SQL requires manual parsing and target source review",
                }
            )
        if len(physical) != 1:
            risky_constructs.append(
                {
                    "type": "physical_mapping",
                    "datasource": ds_caption,
                    "detail": f"Exactly one direct physical table required; saw {len(physical)}",
                }
            )
        source = {
            "id": ds_name,
            "name": ds_caption,
            "connection": safe_connection,
            "table": _clean_physical_table(physical[0].get("table", ""))
            if len(physical) == 1
            else None,
            "joins": len(joins),
            "custom_sql": bool(custom),
            "field_ids": [],
        }
        for col in ds.findall("./column"):
            formula_element = col.find("./calculation")
            field = {
                "datasource": ds_name,
                "source_name": col.get("name") or "",
                "caption": col.get("caption") or (col.get("name") or "").strip("[]"),
                "role": col.get("role") or "unknown",
                "datatype": col.get("datatype") or "unknown",
                "formula": formula_element.get("formula") if formula_element is not None else None,
                "default_format": col.get("default-format"),
                "semantic_role": col.get("semantic-role"),
                "hidden": col.get("hidden") == "true",
            }
            all_fields.append(field)
            source["field_ids"].append(field["source_name"])
        sources.append(source)

    worksheets = []
    for ws in root.findall("./worksheets/worksheet"):
        filters = [
            f.get("column") or f.get("class") or "unspecified" for f in ws.findall(".//filter")
        ]
        references = sorted(set(re.findall(r"\[[^\]]+\]", ET.tostring(ws, encoding="unicode"))))
        worksheets.append(
            {
                "name": ws.get("name") or "",
                "filters": filters,
                "datasource_ids": list(
                    dict.fromkeys(
                        node.get("name")
                        for node in ws.findall("./table/view/datasources/datasource")
                        if node.get("name")
                    )
                ),
                "filter_details": [
                    {
                        "class": f.get("class"),
                        "column": f.get("column"),
                        "members": [dict(g.attrib) for g in f.findall(".//groupfilter")],
                    }
                    for f in ws.findall(".//filter")
                ],
                "styles": _styles(ws.find("table")) if ws.find("table") is not None else [],
                "sorts": [dict(s.attrib) for s in ws.findall(".//sort")],
                "encodings": [
                    {"channel": e.tag, **dict(e.attrib)}
                    for n in ws.findall(".//encodings")
                    for e in n
                ],
                "rows_expression": ws.findtext("./table/rows"),
                "columns_expression": ws.findtext("./table/cols"),
                "mark_types": [m.get("class") for m in ws.findall(".//mark")],
                "fields_referenced": references[:100],
                "field_reference_scan_truncated": len(references) > 100,
            }
        )
    dashboards = []
    for db in root.findall("./dashboards/dashboard"):
        zones = db.findall(".//zone")
        dashboards.append(
            {
                "name": db.get("name") or "",
                "size": dict(db.find("size").attrib) if db.find("size") is not None else {},
                "styles": _styles(db),
                "desktop_zones": [_zone(z) for z in db.findall("./zones/zone")],
                "device_layout_count": len(db.findall("./devicelayouts/devicelayout")),
                "worksheets": sorted({z.get("name") for z in zones if z.get("name")}),
                "zone_count": len(zones),
            }
        )
    actions = [
        {
            "caption": action.get("caption"),
            "source": dict(source.attrib),
            "command": command.get("command"),
        }
        for action in root.findall("./actions/action")
        for source in action.findall("./source")
        for command in action.findall("./command")
    ]
    if len(sources) > 1:
        risky_constructs.append(
            {
                "type": "multi_source",
                "detail": "Data blends/joins across datasources need supervised mapping",
            }
        )
    if parameters:
        risky_constructs.append(
            {
                "type": "parameter",
                "detail": "Prompt/selector equivalence and default behavior need manual validation",
            }
        )
    for f in all_fields:
        if f["formula"]:
            expr = f["formula"].upper()
            for typ, marker in [
                ("lod", "{"),
                ("table_calculation", "RUNNING_"),
                ("table_calculation", "WINDOW_"),
                ("table_calculation", "LOOKUP("),
                ("identity_security", "USERNAME("),
                ("identity_security", "ISMEMBEROF("),
            ]:
                if marker in expr:
                    risky_constructs.append(
                        {"type": typ, "field": f["caption"], "detail": f["formula"]}
                    )
    return {
        "source_file": path.name,
        "workbook_sha256": wb_hash,
        "workbook_key": "local:"
        + wb_hash[:24],  # replace with site_id:workbook_id:revision on a server
        "tableau_version": root.get("version"),
        "datasources": sources,
        "fields": all_fields,
        "parameters": parameters,
        "worksheets": worksheets,
        "dashboards": dashboards,
        "actions": actions,
        "risk_flags": risky_constructs,
        "limitations": "Best-effort XML extraction. Tableau server and metadata lineage are not represented by this offline example.",
    }

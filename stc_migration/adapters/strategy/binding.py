"""Verify an explicit target datasource binding through refreshed warehouse catalog."""

from urllib.parse import quote
from stc_migration.adapters.strategy.model import GUID, require
from stc_migration.domain.formulas import IDENTIFIER
from stc_migration.adapters.tableau.workbook_xml import parse_workbook


def check_binding(conn, source_path, datasource_id, include_preview=False):
    if not GUID.fullmatch(datasource_id):
        raise ValueError("Explicit Strategy warehouse datasource ID required")
    source = parse_workbook(source_path)
    if len(source["datasources"]) != 1:
        raise ValueError("Only one direct source is supported")
    ds = source["datasources"][0]
    parts = (ds.get("table") or "").split(".")
    if (
        ds["joins"]
        or ds["custom_sql"]
        or len(parts) != 2
        or not all(IDENTIFIER.fullmatch(p) for p in parts)
    ):
        raise ValueError("Direct schema.table source required")
    namespace, table = parts
    required = {
        f["source_name"].strip("[]")
        for f in source["fields"]
        if not f["formula"] and IDENTIFIER.fullmatch(f["source_name"].strip("[]"))
    }
    base = f"/api/datasources/{datasource_id}/catalog/namespaces"
    response = require(conn.get(endpoint=base, params={"refresh": "true"}), {200})
    namespaces = [n for n in response.json()["namespaces"] if n["name"] == namespace]
    if len(namespaces) != 1:
        raise ValueError("Source namespace missing or ambiguous in target datasource")
    ns_id = quote(namespaces[0]["id"], safe="")
    response = require(
        conn.get(endpoint=f"{base}/{ns_id}/tables", params={"refresh": "true"}), {200}
    )
    tables = [t for t in response.json()["tables"] if t["name"] == table]
    if len(tables) != 1:
        raise ValueError("Source table missing or ambiguous in target datasource")
    table_id = quote(tables[0]["id"], safe="")
    response = require(
        conn.get(endpoint=f"{base}/{ns_id}/tables/{table_id}", params={"refresh": "true"}), {200}
    )
    schema = response.json()
    # Deployed tenant returns `columns`; its published TableSchema advertises
    # `columnInfo`. Support these explicit contracts, reject unknown shapes.
    column_info = schema.get("columns", schema.get("columnInfo"))
    if not isinstance(column_info, list):
        raise ValueError("Unrecognized Strategy table column response")
    columns = {c["name"] for c in column_info}
    missing = sorted(required - columns)
    result = {
        "passed": not missing,
        "datasource_id": datasource_id,
        "source_sha256": source["workbook_sha256"],
        "namespace": namespace,
        "table": table,
        "required_columns": sorted(required),
        "missing_columns": missing,
        "catalog_refreshed": True,
        "scope": "Target datasource catalog check only; metric execution and data equality not verified",
    }
    if include_preview and not missing:
        response = require(
            conn.get(
                endpoint=f"{base}/{ns_id}/tables/{table_id}/result",
                params={"includeRowCount": "true"},
            ),
            {200},
        )
        preview = response.json()
        count = preview.get("totalRowCount")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError("Strategy preview did not return a valid totalRowCount")
        result["strategy_preview"] = {
            "total_rows": count,
            "preview_data_arrays": len(preview["data"]),
            "column_names": [c["name"] for c in preview["columns"]],
        }
        result["scope"] = (
            "Real cloud catalog, preview and row count through datasource; semantic parity unverified"
        )
    return result

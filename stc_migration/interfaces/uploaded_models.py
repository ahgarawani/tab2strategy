"""Preview and apply uploads: ./migrate models --serve-mode upload.

The preview reads the workbook's extract locally and the records under
outputs/uploads/<workbook>/; it never contacts Strategy. Applying runs the
upload_extract worker, which uploads each table not yet uploaded and checks totals.
"""

import json
from pathlib import Path

from stc_migration.interfaces.mosaic_models import default_name

EXPLAINED = (
    "Uploaded: the extract rows go straight to Strategy's memory, with no warehouse or "
    "SDS agent; dashboards are fast and work while this machine is off. It is a "
    "dataset of the extract's columns: the workbook's calculated fields are not added."
)


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def preview(root, source, *, tables=None, groups=None, name=None):
    from stc_migration.adapters.workers.upload_extract import planned_tables

    if Path(source).suffix.casefold() != ".twbx":
        raise ValueError("Uploading needs a packaged workbook (.twbx) with extract data.")
    name = name or default_name(source)
    folder = root / "outputs/uploads" / name
    entries = []
    for plan in planned_tables(source, Path(source).stem.split()[0], None, tables):
        output = folder / plan["table"]
        recorded = _read(output / "plan.json")
        state = _read(output / "upload.json") or {}
        report = _read(output / "reconciliation.json")
        problem = None
        if recorded and recorded["plan_sha256"] != plan["plan_sha256"]:
            problem = (
                "Its record is of another upload (the workbook or its columns changed); "
                "use another --folder for a new dataset."
            )
            state, report = {}, None
        if report and report.get("plan_sha256") != plan["plan_sha256"]:
            report = None
        entries.append(
            {
                "table": plan["table"],
                "rows": plan["rows"],
                "metrics": [c["name"] for c in plan["columns"] if c["role"] == "metric"],
                "attributes": [c["name"] for c in plan["columns"] if c["role"] == "attribute"],
                "cube_id": state.get("cube_id"),
                "uploaded": bool(state.get("uploaded")),
                "upload_seconds": state.get("upload_seconds"),
                "checked": None if report is None else report["passed"],
                "groups": groups or (report or {}).get("groups"),
                "problem": problem,
            }
        )
    return {"name": name, "folder": str(folder), "serve_mode": "upload", "tables": entries}


def steps(result, source, groups=None):
    """The worker command that uploads and checks every table still to do."""
    todo = [e for e in result["tables"] if not e["problem"] and e["checked"] is not True]
    if not todo:
        return []
    arguments = ["--source", source, "--output", result["folder"]]
    for entry in todo:
        arguments += ["--table", entry["table"]]
    for group in groups or ():
        arguments += ["--group", group]
    return [("upload_extract", arguments)]


def preview_lines(result, apply=False):
    lines = [f"Uploads for this workbook → {result['folder']}/", "", EXPLAINED, ""]
    for e in result["tables"]:
        lines.append(
            f"{e['table']}: {e['rows']:,} rows; {len(e['metrics'])} metric(s), "
            f"{len(e['attributes'])} attribute(s)"
        )
        if e["problem"]:
            lines.append(f"  ! {e['problem']}")
        elif e["checked"] is True:
            took = f" in {e['upload_seconds']}s" if e.get("upload_seconds") else ""
            lines.append(
                f"  ✓ Uploaded{took} as dataset {e['cube_id']}; totals by "
                f"{', '.join(e['groups'] or ()) or 'no column'} match the extract."
            )
        elif e["checked"] is False:
            lines.append(f"  ✗ Dataset {e['cube_id']}: totals differ from the extract.")
        elif e["uploaded"]:
            lines.append(f"  Uploaded as dataset {e['cube_id']}; its totals are not checked yet.")
        elif e["cube_id"]:
            lines.append(f"  Dataset {e['cube_id']} started; its rows will be uploaded again.")
        else:
            lines.append("  Not uploaded yet.")
    if not apply and any(not e["problem"] and e["checked"] is not True for e in result["tables"]):
        lines += ["", "Add --apply to upload and check them (writes to Strategy)."]
    return lines

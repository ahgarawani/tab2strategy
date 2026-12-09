"""Upload each extract table of a packaged workbook to Strategy, then check its totals.

Per table, outputs/uploads/<workbook>/<table>/ keeps plan.json, upload.json (the
dataset ID and whether its rows went) and reconciliation.json. A rerun reuses a
dataset whose rows went and only checks it again; one whose upload stopped gets its
rows again. A plan that changed (another workbook file, other columns) is refused.
"""

from datetime import datetime, timezone
from hashlib import sha256
import json
import time

from stc_migration.adapters.evidence.run_store import locked, read, write
from stc_migration.adapters.strategy import upload as uploads
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.sdk import connect as connection
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.tableau import extract_import

# How long to wait for Strategy to publish an uploaded dataset.
PUBLISH_TIMEOUT = 1800


def file_sha256(path):
    digest = sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def planned_tables(source, label, folder_id, tables=None):
    """Upload plans for the workbook's extract tables (all, or those named)."""
    source_sha256 = file_sha256(source)
    with extract_import.opened_extracts(source) as get:
        extract = extract_import.plan(source, extract_import.describer(get))
    chosen = [t for t in extract["tables"] if not tables or t["table"] in tables]
    unknown = sorted(set(tables or ()) - {t["table"] for t in chosen})
    if unknown:
        raise ValueError(f"No extract table {', '.join(unknown)} in this workbook")
    return [uploads.make_plan(t, source_sha256, folder_id, label) for t in chosen]


def upload_table(conn, get, plan, output, groups=None, progress=print):
    with locked(output):
        if (output / "plan.json").exists():
            previous = read(output / "plan.json")
            if previous["plan_sha256"] != plan["plan_sha256"]:
                raise ValueError(
                    f"{output} records an upload of another plan (the workbook or its columns "
                    "changed). Use another --folder for a new dataset."
                )
        else:
            write(output / "plan.json", plan)
        journal = output / "upload.json"
        state = read(journal) if journal.exists() else {"plan_sha256": plan["plan_sha256"]}
        progress(f"Reading {plan['rows']} rows from the extract…")
        frame = uploads.extract_frame(get, plan)
        if not state.get("uploaded"):
            if not state.get("cube_id"):
                from mstrio.project_objects.datasets import list_super_cubes

                if list_super_cubes(conn, name=plan["name"], to_dictionary=True):
                    raise ValueError(
                        f"A dataset named {plan['name']!r} exists but this folder has no record "
                        "of it. Review it in Strategy before uploading again."
                    )
            started = time.monotonic()

            def record(cube_id):
                state.update(cube_id=cube_id)
                write(journal, state)

            uploads.upload(conn, frame, plan, state, record, progress)
            state.update(
                uploaded=True,
                upload_seconds=round(time.monotonic() - started),
                uploaded_at=datetime.now(timezone.utc).isoformat(),
            )
            write(journal, state)
        progress("Waiting for Strategy to publish the dataset…")
        deadline = time.monotonic() + PUBLISH_TIMEOUT
        while True:
            ready, info = uploads.loaded(conn, state["cube_id"])
            if ready:
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"Dataset {state['cube_id']} was not published: {info}")
            time.sleep(10)
        state.update(published=True, size_bytes=info.get("size"))
        write(journal, state)
        metrics = [c["name"] for c in plan["columns"] if c["role"] == "metric"]
        chosen = uploads.choose_groups(frame, plan, groups)
        checks = {}
        for group in chosen if metrics else ():
            progress(f"Comparing totals by {group}…")
            checks[group] = uploads.compare_totals(
                uploads.cube_totals(conn, state["cube_id"], group, metrics, output),
                uploads.expected_totals(frame, metrics, group),
                metrics,
            )
        report = {
            "plan_sha256": plan["plan_sha256"],
            "cube_id": state["cube_id"],
            "rows": len(frame),
            "metrics": metrics,
            "groups": chosen,
            "checks": checks,
            "passed": bool(not metrics or chosen)
            and all(not c["mismatches"] and not c["group_differences"] for c in checks.values()),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        write(output / "reconciliation.json", report)
        return state, report


def upload_extract(*, source, output, label=None, tables=None, groups=None):
    settings = load_settings()
    conn = connection(settings)
    results = {}
    try:
        folders = require(conn.get(endpoint="/api/folders/myPersonalObjects"), {200}).json()
        folder = next(item["id"] for item in folders if item["name"] == "My Objects")
        plans = planned_tables(source, label or source.stem.split()[0], folder, tables)
        with extract_import.opened_extracts(source) as get:
            for plan in plans:
                state, report = upload_table(
                    conn,
                    get,
                    plan,
                    output / plan["table"],
                    groups,
                    lambda message, t=plan["table"]: print(f"{t}: {message}", flush=True),
                )
                results[plan["table"]] = {"state": state, "report": report}
    finally:
        conn.close()
    print(json.dumps(results, indent=2, default=str))
    if not all(r["report"]["passed"] for r in results.values()):
        raise SystemExit(1)
    return results

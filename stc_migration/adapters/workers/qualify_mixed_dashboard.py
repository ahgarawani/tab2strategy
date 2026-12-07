"""Reconcile the shared Mosaic revision and build its mixed native dashboard."""

import csv
from decimal import Decimal
from hashlib import sha256
import json

import psycopg

from stc_migration.adapters.translation.mixed_dashboard import plan_mixed_dashboard
from stc_migration.adapters.evidence.run_store import locked, write
from stc_migration.application.reconciliation import compare
from stc_migration.adapters.strategy.dashboard import GridDeployment
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.query import query_model
from stc_migration.adapters.strategy.visual_validation import query_charts
from stc_migration.adapters.tableau.workbook_xml import _xml_content
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def check_frame(frame, query, key, output, settings, rates):
    with psycopg.connect(
        host="127.0.0.1",
        port=settings.get("PGHOST_PORT", "54329"),
        dbname=settings.get("PGDATABASE", "stc_poc"),
        user="poc_migration_ro",
        password=settings["POC_READER_PASSWORD"],
    ) as db:
        db.read_only = True
        with db.cursor() as cursor:
            cursor.execute(query)
            header = [column.name for column in cursor.description]
            rows = cursor.fetchall()
    if header[0] != key or set(header) != set(frame.columns):
        raise ValueError("Reference grain or measures differ from target")
    checks = {}
    for index, name in enumerate(header[1:], start=1):
        left, right = output / f"{index}_strategy.csv", output / f"{index}_sql.csv"
        frame[[key, name]].to_csv(left, index=False)
        with right.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([key, name])
            writer.writerows((row[0], row[index]) for row in rows)
        checks[name] = compare(
            left, right, [key], Decimal("0.000001") if name in rates else Decimal(0)
        )
    write(output / "checks.json", checks)
    if not all(result["passed"] for result in checks.values()):
        raise ValueError(f'{key} does not reconcile. Inspect {output / "checks.json"}')
    return checks


def check_tableau(manifest_path, plan, output, sql_order):
    manifest = json.loads(manifest_path.read_text())
    if manifest["source_sha256"] != plan["source_sha256"] or set(
        manifest["exports"]
    ) != {metric["name"] for metric in plan["metrics"]}:
        raise ValueError(
            "Tableau crosstabs must cover the exact source revision and every chart metric"
        )
    key = plan["attribute"]["column"]
    results = {}
    for index, name in enumerate(sql_order, start=1):
        spec = manifest["exports"][name]
        export = manifest_path.parent / spec["path"]
        if sha256(export.read_bytes()).hexdigest() != spec["sha256"]:
            raise ValueError("Tableau export differs from its recorded fingerprint")
        with export.open(encoding="utf-8-sig", newline="") as stream:
            header, *rows = csv.reader(stream, delimiter="\t")
        if (
            len(header) != 2
            or header[0].casefold() != key.casefold()
            or not rows
            or any(len(row) != 2 for row in rows)
        ):
            raise ValueError("Tableau worksheet export has the wrong shape or grouping")
        expected = output / f"{index}_tableau.csv"
        with expected.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([key, name])
            writer.writerows((group, value.replace(",", "")) for group, value in rows)
        results[name] = compare(
            output / f"{index}_strategy.csv",
            expected,
            [key],
            Decimal(spec["absolute_tolerance"]),
        )
        results[name]["export_sha256"] = spec["sha256"]
    write(output / "tableau_checks.json", results)
    if not all(result["passed"] for result in results.values()):
        raise ValueError(
            "A Tableau sheet does not agree with its saved Strategy visualization"
        )
    return results


def qualify_mixed_dashboard(
    *,
    model,
    references,
    operation,
    dashboard,
    grain,
    source,
    name,
    target_name,
    tableau_manifest,
    publish,
):
    journal = model / "deployment.json"
    queries = [
        query.strip() for query in references.read_text().split(";") if query.strip()
    ]
    settings = load_settings()
    lock_dir = model if operation == "model-check" else dashboard
    with locked(lock_dir):
        state = json.loads(journal.read_text())
        if not state.get("published"):
            raise ValueError("Published model required")
        rates = {
            m["name"]
            for m in state["metrics"]
            if m.get("rule") == "conditional_row_rate"
            or m.get("target_data_type", {}).get("type") == "numeric"
        }
        conn = connection(settings)
        try:
            if operation == "model-check":
                state["reconciliation_passed"] = False
                write(journal, state)
                for key, query in zip(
                    grain or ("agency", "status"), queries, strict=True
                ):
                    dest = model / "validation" / key
                    check_frame(
                        query_model(conn, state, key, dest),
                        query,
                        key,
                        dest,
                        settings,
                        rates,
                    )
                state.update(
                    reconciliation_passed=True,
                    query_verified=True,
                    reconciliation_profile_sha256=sha256(
                        references.read_bytes()
                    ).hexdigest(),
                )
                write(journal, state)
            elif operation == "build":
                if (
                    not source
                    or sha256(_xml_content(source)).hexdigest()
                    != state["source_sha256"]
                ):
                    raise ValueError(
                        "Use the qualified model revision’s exact source workbook"
                    )
                ir = json.loads((model / "source_ir.json").read_text())
                folders = {
                    f["name"]: f["id"]
                    for f in require(
                        conn.get(endpoint="/api/folders/myPersonalObjects"), {200}
                    ).json()
                }
                plan = plan_mixed_dashboard(
                    source, ir, state, name, folders["My Dashboards"], target_name
                )
                worker = GridDeployment(conn, plan, dashboard)
                worker.save("source_ir.json", ir)
                worker.build(
                    folders["My Objects"],
                    settings.get("STRATEGY_DASHBOARD_TEMPLATE_ID"),
                )
                print(worker.state["dashboard_id"])
            else:
                plan = json.loads((dashboard / "dashboard_plan.json").read_text())
                if (
                    not state.get("reconciliation_passed")
                    or plan["model_id"] != state["model_id"]
                ):
                    raise ValueError(
                        "Published qualified model does not match saved dashboard plan"
                    )
                ui = json.loads((dashboard / "ui_authoring.json").read_text())
                if (
                    not ui.get("consumption_reopened")
                    or ui["plan_sha256"] != plan["plan_sha256"]
                ):
                    raise ValueError(
                        "Require fresh Playwright save and reopen evidence"
                    )
                worker = GridDeployment(conn, plan, dashboard)
                dest = dashboard / "validation"
                dest.mkdir(exist_ok=True)
                frame = query_charts(worker, plan["attribute"]["column"])
                checks = check_frame(
                    frame,
                    queries[0],
                    plan["attribute"]["column"],
                    dest,
                    settings,
                    rates,
                )
                tableau = (
                    check_tableau(tableau_manifest, plan, dest, checks)
                    if tableau_manifest
                    else {}
                )
                layout = ui.get("geometry") or {}
                worksheet_only = plan.get("qualification_scope") == "worksheet_only"
                report = {
                    "passed": (
                        bool(tableau)
                        if worksheet_only
                        else layout.get("passed") is True
                    ),
                    "qualification_scope": (
                        "worksheet_only" if worksheet_only else "dashboard"
                    ),
                    "source_sha256": plan["source_sha256"],
                    "plan_sha256": plan["plan_sha256"],
                    "model_id": plan["model_id"],
                    "dashboard_id": worker.state["dashboard_id"],
                    "metric_checks": checks,
                    "tableau": tableau,
                    "geometry": ui.get("geometry"),
                }
                write(dest / "reconciliation.json", report)
                if not report["passed"]:
                    raise ValueError(
                        "The reopened visual layout did not pass its geometry check"
                    )
                if publish:
                    from mstrio.project_objects.dashboard import Dashboard

                    Dashboard(conn, id=worker.state["dashboard_id"]).publish()
                    report["published_to_library"] = True
                    write(dest / "reconciliation.json", report)
        finally:
            conn.close()

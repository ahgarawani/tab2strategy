"""Human-facing CLI for inventory, planned execution, evidence inspection and review."""

from stc_migration.workspace import DEFAULT_WORKSPACE
from stc_migration.adapters.strategy.settings import settings_path
import argparse
from stc_migration.adapters.execution.stage_plans import worker_command
import importlib.util
import json
from pathlib import Path
import shutil
import os
import sys
import textwrap

from stc_migration.interfaces.console import Console, credentials
from stc_migration.adapters.evidence.inventory import Control
from stc_migration.bootstrap import Pipeline
from stc_migration.domain.errors import PipelineError
from stc_migration.adapters.evidence.run_store import read

ROOT = DEFAULT_WORKSPACE
STATES = {
    "observed_on_platform": "Present in platform snapshot; not migration-validated",
    "not_migrated": "Not started",
    "target_created_unverified": "Target created; checks incomplete",
    "target_verified_source_or_parity_pending": "Numbers checked; full parity pending",
    "migrated": "All recorded acceptance gates passed",
    "query_verified": "Model query checked",
    "committed_not_fully_verified": "Model saved; qualification pending",
    "pending_human_review": "Needs human review",
    "deferred": "Review deferred",
    "resolved_keep_separate": "Separate definitions approved",
    "ready": "Ready to deploy",
    "needs_reference": "Needs Tableau reference",
    "needs_review": "Plan needs review",
    "running": "Running",
    "succeeded": "Configured stages passed",
    "failed": "Stopped on a failure",
    "interrupted": "Interrupted; inspect before resuming",
    "pending": "Not started",
}
STATES["partially_validated"] = "Checks passed; other stages incomplete"
STATES["awaiting_next_stage"] = "Stopped at requested stage; ready to resume"
STATES["debug_paused"] = "Paused before a stage; inspect or step to continue"
STATES.update(
    {
        "inventoried": "Discovered; not yet qualified",
        "candidate": "Rule recognized; target unverified",
        "manual_review": "Needs semantic review",
        "blocked_dependency": "Blocked by a calculation dependency",
        "target_manual_review": "Target rule needs qualification",
        "created": "Created; reconciliation pending",
        "executed_and_reconciled": "Executed and reconciled",
        "executed_not_reconciled": "Queried; reconciliation pending",
    }
)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise PipelineError(message)


ARTIFACTS = {
    "ir": ["extraction/workbook_ir.json", "source_ir.json", "source/workbook_ir.json"],
    "model-plan": ["model/plan.json", "planning/model-plan.json", "plan.json"],
    "visual-plan": [
        "dashboard/dashboard_plan.json",
        "planning/visual-plan.json",
        "dashboard_plan.json",
    ],
    "visual-recipe": ["dashboard/visual-recipe.json", "visual-recipe.json"],
    "exceptions": ["extraction/exceptions.json", "source/exceptions.json", "exceptions.json"],
    "model": ["model/deployment.json", "deployment.json"],
    "dashboard": ["dashboard/dashboard.json", "dashboard.json"],
    "validation": [
        "dashboard/validation/reconciliation.json",
        "validation/reconciliation.json",
        "model/validation/agency/reconciliation.json",
    ],
    "spec": ["spec.json"],
    "state": ["run.json"],
    "source": ["source/workbook.twb", "source/workbook.twbx"],
    "screenshot": ["dashboard/dashboard.png", "dashboard.png"],
}


def build_parser():
    p = Parser(
        prog="./migrate",
        description="Tableau → Strategy migration control. Plan offline, inspect artifacts, then explicitly run real deployment.",
        epilog="Start: ./migrate plan --source FILE.twb --name my-run --tableau-export FILE.tsv\nThen:  ./migrate inspect my-run ir   |   ./migrate run my-run",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Machine-readable output; progress goes to stderr, no ANSI colors",
    )
    p.add_argument(
        "--color",
        choices=["auto", "always", "never"],
        default="auto",
        help="Color policy; may appear before or after a mode",
    )
    p.add_argument(
        "--no-color", action="store_true", help="Disable ANSI colors (also respects NO_COLOR)"
    )
    sub = p.add_subparsers(dest="command", metavar="MODE")
    sub.add_parser(
        "modes", help="Explain operating modes and whether they contact/write vendor platforms"
    )
    sub.add_parser(
        "sync",
        help="Refresh the local inventory from sources and retained evidence; no vendor calls",
    )
    s = sub.add_parser("status", help="View estate status or a named pipeline run")
    s.add_argument(
        "run", nargs="?", help="Run name; leave blank for retained estate-wide inventory"
    )
    sub.add_parser("runs", help="List planned/running/completed pipeline runs")
    assessment = sub.add_parser(
        "assess", help="Check a workbook’s dashboard routes offline before planning a run"
    )
    assessment.add_argument("--source", required=True, help="Native .twb or .twbx file")
    assessment.add_argument("--dashboard", help="Limit the assessment to one exact dashboard name")
    workbook_run = sub.add_parser(
        "run-workbook", help="Check existing Mosaic table bindings and run each qualified dashboard"
    )
    workbook_run.add_argument("--source", required=True, help="Native .twb or .twbx file")
    workbook_run.add_argument("--name", required=True, help="Name for the retained workbook run")
    workbook_run.add_argument(
        "--profiles",
        help="Optional JSON object mapping dashboard names to mixed validation profile paths",
    )
    workbook_run.add_argument(
        "--semantic-evidence",
        help="Optional directory containing per-table semantic reconciliation evidence",
    )
    workbook_run.add_argument(
        "--zoned",
        action="store_true",
        help="Run eligible native zoned dashboards without a mixed profile",
    )
    zoned_plan = sub.add_parser("plan-zoned", help="Preview a native dashboard migration offline")
    zoned_plan.add_argument("--source", required=True)
    zoned_plan.add_argument("--dashboard", required=True)
    zoned_plan.add_argument("--worksheet", help="Plan one standalone worksheet from this dashboard")
    zoned_plan.add_argument(
        "--partial",
        action="store_true",
        help="Build the charts recipes cover and list the rest as left out",
    )
    zoned_plan.add_argument("--name", required=True)
    zoned_run = sub.add_parser("run-zoned", help="Execute a saved native dashboard migration plan")
    zoned_run.add_argument("run", help="Saved zoned run name")
    plan = sub.add_parser(
        "plan", help="Extract and check a workbook offline; create a durable named run"
    )
    plan.add_argument("--source", required=True, help="Native .twb or .twbx file")
    plan.add_argument("--name", required=True, help="Your run name, e.g. requests-lab")
    plan.add_argument("--dashboard", help="Source dashboard; inferred when only one exists")
    plan.add_argument(
        "--worksheet", help="Source worksheet; inferred for the single-chart Mosaic route"
    )
    plan.add_argument(
        "--route",
        choices=["mosaic", "sql", "mixed"],
        default="mosaic",
        help="Mixed extends an existing Mosaic model and builds a multi-visual dashboard from a mixed profile",
    )
    refs = plan.add_mutually_exclusive_group()
    refs.add_argument("--validation", help="Existing reconciliation profile JSON")
    refs.add_argument(
        "--tableau-export",
        help="Actual two-column Tableau crosstab; automatic profile for the single-COUNT Mosaic lab",
    )
    plan.add_argument(
        "--target-name", help="Display name in Strategy; defaults to dashboard plus run name"
    )
    plan.add_argument(
        "--preserve-colors",
        action="store_true",
        help="Require explicit source mark colors; missing color rules stop authoring",
    )
    plan.add_argument(
        "--no-publish",
        action="store_true",
        help="Do not add the numerically verified dashboard to your own Library",
    )
    c = sub.add_parser("configure", help="Attach Tableau references before deployment begins")
    c.add_argument("run", help="Existing run name from ./migrate runs")
    r = c.add_mutually_exclusive_group(required=True)
    r.add_argument("--validation", help="Reviewed validation-profile JSON file")
    r.add_argument(
        "--tableau-export", help="Actual two-column Tableau crosstab TSV for the COUNT exercise"
    )
    for name, help_text in [
        ("run", "Run pending stages; creates real Strategy objects"),
        ("resume", "Resume an interrupted/failed run with existing journals"),
        (
            "validate",
            "Re-query existing model/charts and reconcile; does not create persistent models/dashboards or publish",
        ),
    ]:
        q = sub.add_parser(name, help=help_text)
        q.add_argument(
            "run", help="Existing run name from ./migrate runs; not a vendor dashboard ID"
        )
        if name != "validate":
            q.add_argument(
                "--until",
                choices=["model", "model-check", "dashboard", "visual", "dashboard-check"],
                help="Stop after this stage, e.g. model-check for semantic-only execution",
            )
    debug = sub.add_parser(
        "debug",
        help="Stage debugger: inspect, step, breakpoints, immutable replay and isolated forks",
    )
    debug.add_argument("run", help="Existing pipeline run name")
    debug.add_argument(
        "action",
        nargs="?",
        default="status",
        choices=[
            "status",
            "checkpoint",
            "step",
            "continue",
            "pause",
            "breakpoints",
            "replay",
            "rerun",
            "fork",
        ],
    )
    debug.add_argument(
        "--stage",
        choices=["extract", "model", "model-check", "dashboard", "visual", "dashboard-check"],
        help="Select a stage for replay or explicit rerun",
    )
    debug.add_argument(
        "--breakpoints", help="Comma-separated stages; empty string clears breakpoints"
    )
    debug.add_argument("--snapshot", type=int, help="Saved boundary ID for immutable replay")
    debug.add_argument(
        "--object",
        dest="object_id",
        help="Inventory ID or exact source name to inspect; forks accept dashboard/worksheet IDs",
    )
    debug.add_argument(
        "--artifact",
        help="Relative artifact path to read from the saved boundary, not its current file",
    )
    debug.add_argument(
        "--name", help="New isolated run name for fork; never resets existing journals"
    )
    debug.add_argument("--dashboard", help="Select a source dashboard when forking")
    debug.add_argument("--worksheet", help="Select a source worksheet when forking")
    debug.add_argument(
        "--allow-writes",
        action="store_true",
        help="Explicitly permit rerunning a target-writing stage using retained adapter journals",
    )
    debug.add_argument("--pager", action="store_true", help="Page long debugger contexts/replays")
    d = sub.add_parser(
        "doctor",
        help="Check local configuration/dependencies; --live adds real read-only Strategy discovery",
    )
    d.add_argument("--live", action="store_true")
    listing = sub.add_parser("list", help="Browse objects with readable state descriptions")
    listing.add_argument(
        "--kind",
        choices=[
            "workbook",
            "datasource",
            "field",
            "calculation",
            "worksheet",
            "dashboard",
            "strategy_dashboard",
            "mosaic_model",
            "semantic_attribute",
            "semantic_metric",
        ],
    )
    listing.add_argument("--state", help="Exact stored state; use show to see raw values")
    listing.add_argument("--search", help="Search names/IDs")
    listing.add_argument(
        "--limit", type=int, default=30, help="Maximum displayed rows; 0 means all"
    )
    inventory = sub.add_parser("inventory", help="Alias for listing all inventory objects")
    inventory.add_argument("--kind")
    inventory.add_argument("--limit", type=int, default=30)
    inventory.add_argument("--search")
    inventory.add_argument("--state")
    show = sub.add_parser("show", help="Read full inventory object details")
    show.add_argument("id", help="Framework object ID printed by ./migrate list --json")
    settings = sub.add_parser("settings", help="List the settings in .env, or check and change one")
    settings.add_argument(
        "key",
        nargs="?",
        help="Setting name, for example STRATEGY_PROJECT_ID; leave out to list all",
    )
    settings.add_argument(
        "value",
        nargs="?",
        help="New value. For a password use --stdin, so it stays out of your shell history",
    )
    settings.add_argument(
        "--stdin", action="store_true", help="Read the new value from standard input"
    )
    settings.add_argument("--clear", action="store_true", help="Empty the setting")
    models = sub.add_parser(
        "models",
        help="Preview, then create, the Mosaic models a workbook's dashboards need",
    )
    models.add_argument("--source", required=True, help="The workbook (.twb or .twbx)")
    models.add_argument(
        "--table",
        action="append",
        help="Only this warehouse table, as schema.table; repeat for more. Default: all",
    )
    models.add_argument(
        "--group",
        action="append",
        help="A column to compare numbers by; give two, with one --table. "
        "Default: the dashboards' own category columns",
    )
    models.add_argument(
        "--folder", help="Folder under outputs/mosaic/. Default: from the workbook's file name"
    )
    models.add_argument(
        "--serve-mode",
        choices=("in-memory", "live", "upload"),
        help="How new models serve data: in-memory (the default) loads the table into "
        "Strategy; live queries the warehouse and skips the load; upload sends a .twbx's "
        "extract rows straight to Strategy as a dataset, with no warehouse. A started "
        "model keeps its mode",
    )
    models.add_argument(
        "--apply",
        action="store_true",
        help="Create and check the models in the configured Strategy project (writes)",
    )
    imported = sub.add_parser(
        "import-extract",
        help="Copy a packaged workbook's extract data into a PostgreSQL database of its own",
    )
    imported.add_argument("--source", required=True, help="The packaged workbook (.twbx)")
    imported.add_argument(
        "--database", help="Database name. Default: wb_ and the workbook's file name"
    )
    imported.add_argument(
        "--apply",
        action="store_true",
        help="Create the database in the local warehouse and write the workbook copy",
    )
    imported.add_argument(
        "--replace", action="store_true", help="With --apply: drop and reload an imported database"
    )
    imported.add_argument(
        "--datasource",
        action="store_true",
        help="Create the database's Strategy datasource through SDS (writes to Strategy)",
    )
    translate = sub.add_parser(
        "translate",
        help="Check, then save, your own translation of a calculation the tool cannot convert",
    )
    translate.add_argument("--source", required=True, help="The workbook (.twb or .twbx)")
    translate.add_argument(
        "--metric", required=True, help="The calculation's name in Tableau, as the preview shows it"
    )
    translate.add_argument(
        "--strategy", help="The Strategy metric formula; write {column} for each column"
    )
    translate.add_argument(
        "--sql",
        help="A PostgreSQL expression giving the same number; write {column} for each column",
    )
    translate.add_argument(
        "--example",
        action="append",
        help="A value Tableau shows: :NUMBER for the whole table, or COLUMN=VALUE:NUMBER "
        "for one group (join conditions with &). Repeat for more",
    )
    translate.add_argument(
        "--type", choices=("decimal", "integer"), default="decimal", help="The metric's type"
    )
    translate.add_argument(
        "--evidence",
        choices=("tableau-desktop", "tableau-log", "none"),
        default="tableau-desktop",
        help="Where the --example values come from: read in Tableau Desktop, replayed from "
        "Tableau's log (./migrate tableau-readings), or none. Without Tableau evidence the "
        "translation is provisional: used, but never a permanent rule",
    )
    translate.add_argument("--reviewed-by", help="Your name, recorded with the translation")
    translate.add_argument("--reason", help="Why this translation is right, in a sentence")
    translate.add_argument(
        "--save",
        action="store_true",
        help="Save it to rules/metric_translations.json when every example matches",
    )
    readings = sub.add_parser(
        "tableau-readings",
        help="Replay the SQL Tableau Desktop logged for a workbook, to get Tableau's numbers",
    )
    readings.add_argument("--source", required=True, help="The workbook Tableau Desktop opened")
    readings.add_argument(
        "--log",
        help="Tableau Desktop's log file or Logs folder (Documents/My Tableau Repository/"
        "Logs); default outputs/tableau_logs, then Tableau Desktop's own Logs folder",
    )
    readings.add_argument(
        "--save", action="store_true", help="Save them under outputs/tableau_readings/"
    )
    readings.add_argument(
        "--refresh",
        action="store_true",
        help="Replay again even if these logs were already read",
    )
    translations = sub.add_parser(
        "translations", help="List the saved operator translations, or remove one"
    )
    translations.add_argument("--remove", metavar="ID", help="Remove this translation")
    supported = sub.add_parser(
        "supported",
        help="List the Mosaic metric rules and chart recipes the tool supports so far",
    )
    supported.add_argument(
        "--area", choices=("mosaic", "chart", "dashboard"), help="Only this part of the list"
    )
    supported.add_argument(
        "--markdown", action="store_true", help="Print docs/supported.md, generated from the list"
    )
    progress = sub.add_parser(
        "progress", help="Show a dashboard's migration steps and what can be automated"
    )
    progress.add_argument(
        "dashboard",
        nargs="?",
        help="Dashboard name or ID from ./migrate list --kind dashboard; "
        "leave it out for the status of every dashboard",
    )
    sub.add_parser("reviews", help="Show pending review reasons and decision history")
    t = sub.add_parser("review-template", help="Generate a revision-bound decision template")
    t.add_argument("id", help="Review ID printed by ./migrate reviews")
    t.add_argument(
        "--output", required=True, help="Destination JSON file for the human to complete"
    )
    a = sub.add_parser("review-apply", help="Record a supplied human decision; does not deploy")
    a.add_argument(
        "--file", required=True, help="Completed decision JSON supplied by an actual reviewer"
    )
    o = sub.add_parser(
        "review-overlay", help="Export approved names for explicit semantic deployment"
    )
    o.add_argument("--output", required=True, help="Destination JSON file for approved naming")
    for name, help_text in [
        ("artifacts", "List retained artifacts for a run or outputs directory"),
        ("inspect", "View IR, plans, evidence, logs or another retained artifact"),
    ]:
        a = sub.add_parser(name, help=help_text)
        a.add_argument("subject", help="Run name, inventory object ID, or directory under outputs")
        if name == "inspect":
            a.add_argument(
                "artifact",
                nargs="?",
                default="ir",
                help="ir, model-plan, visual-plan, visual-recipe, exceptions, validation, model, dashboard, state, spec, screenshot, logs, or a relative artifact path",
            )
            a.add_argument(
                "--path", dest="json_path", help="Select a JSON property, e.g. fields.0.formula"
            )
            a.add_argument("--stage", help="Log stage, e.g. model or visual")
            a.add_argument("--tail", type=int, default=60)
            a.add_argument(
                "--pager", action="store_true", help="Read a long artifact in terminal-sized pages"
            )
    parity = sub.add_parser(
        "parity",
        help="Compare genuine equal-size source/target screenshots; no inferred numerical/function/security acceptance",
    )
    for name in ["source", "target", "source-sha256", "plan-sha256", "output"]:
        parity.add_argument("--" + name, required=True)
    parity.add_argument("--max-changed-fraction", type=float, default=0.0)
    parity.add_argument("--pixel-tolerance", type=int, default=0)
    glossary = sub.add_parser("glossary", help="Explain terminology, states and acceptance gates")
    glossary.add_argument(
        "term", nargs="?", help="Exact term/state or search text; omit to browse all"
    )
    glossary.add_argument("--section", choices=["all", "terms", "states"], default="all")
    glossary.add_argument("--pager", action="store_true")
    help_mode = sub.add_parser("help", help="Read CLI command help (also available from the TUI)")
    help_mode.add_argument(
        "topic",
        nargs="?",
        choices=list(sub.choices),
        help="Command to explain; omit for overall help",
    )
    return p


def resolve_subject(root, pipeline, engine, subject):
    # Run names take precedence over relative output paths.
    if (pipeline.runs / subject / "run.json").is_file():
        folder = (pipeline.runs / subject).resolve()
    elif ":" in subject and not Path(subject).exists():
        obj = next((o for o in engine.objects() if o["id"] == subject), None)
        if obj is None:
            raise PipelineError("Unknown object ID. Use ./migrate list.")
        evidence = (
            obj.get("evidence")
            or next((t.get("evidence") for t in obj.get("targets", []) if t.get("evidence")), None)
            or obj.get("last_attempt", {}).get("evidence")
        )
        if not evidence:
            raise PipelineError(
                "This object has no target artifacts yet. Plan its workbook to inspect generated IR."
            )
        folder = (root / evidence).resolve()
        if folder.is_file():
            folder = folder.parent
    else:
        folder = pipeline.path(subject)
    if not folder.is_relative_to((root / "outputs").resolve()) or not folder.is_dir():
        raise PipelineError(
            "Artifact browsing is limited to existing run/output directories. It cannot display .env or arbitrary system files."
        )
    return folder


def artifact_path(folder, name):
    candidates = ARTIFACTS.get(name, [name])
    for candidate in candidates:
        p = (folder / candidate).resolve()
        if not p.is_relative_to(folder.resolve()):
            raise PipelineError("Artifact path must remain inside the selected directory.")
        if p.is_file():
            return p
    if name == "validation":
        candidates = list(folder.glob("**/reconciliation.json"))
        if len(candidates) == 1:
            return candidates[0]
    raise PipelineError(
        f"Artifact {name!r} is not available yet. Use ./migrate artifacts with this run/directory to see what exists."
    )


def inspect(args, root, pipeline, engine, console):
    folder = resolve_subject(root, pipeline, engine, args.subject)
    if args.command == "artifacts":
        paths = [p for p in sorted(folder.rglob("*")) if p.is_file() and not p.name.startswith(".")]
        rows = [{"path": str(p.relative_to(folder)), "bytes": p.stat().st_size} for p in paths]
        if console.json_mode:
            console.emit({"directory": str(folder), "artifacts": rows})
        else:
            console.say("Artifacts — " + str(folder), "title")
            console.table(["FILE", "BYTES"], [(r["path"], r["bytes"]) for r in rows])
            console.say(
                "Inspect: ./migrate inspect "
                + args.subject
                + " ir   (or use a listed relative filename)",
                "muted",
            )
        return
    if args.artifact == "logs":
        stage = args.stage or (
            read(folder / "run.json").get("current_stage")
            if (folder / "run.json").exists()
            else None
        )
        if not stage:
            logs = sorted((folder / "logs").glob("*.log"), key=lambda p: p.stat().st_mtime)
            if not logs:
                raise PipelineError("No stage logs yet. Run the pipeline first.")
            path = logs[-1]
        else:
            if not stage.replace("-", "").isalnum():
                raise PipelineError("Invalid stage name.")
            path = artifact_path(folder, "logs/" + stage + ".log")
        content = "\n".join(path.read_text(errors="replace").splitlines()[-max(1, args.tail) :])
    else:
        path = artifact_path(folder, args.artifact)
        if path.suffix.lower() in (".png", ".pdf", ".zip", ".twbx"):
            console.emit(
                {
                    "artifact": str(path),
                    "bytes": path.stat().st_size,
                    "note": "Open this file with its native viewer; binary data is not printed.",
                }
            ) if console.json_mode else console.say("Open artifact: " + str(path), "info")
            return
        if path.suffix.lower() == ".json":
            content = read(path)
        else:
            content = path.read_text(errors="replace")
    if args.json_path:
        for part in args.json_path.split("."):
            try:
                content = content[int(part)] if isinstance(content, list) else content[part]
            except (KeyError, IndexError, ValueError, TypeError):
                raise PipelineError("JSON path not found: " + args.json_path) from None
    if console.json_mode:
        console.emit(content)
    else:
        console.say(str(path), "title")
        if args.artifact == "exceptions":
            console.say(
                "These findings belong to the offline semantic compiler. Check visual-plan for the separate visual adapter's supported operations.",
                "warning",
            )
        console.document(content, args.pager)


def run_view(state, console):
    if console.json_mode:
        console.emit(state)
        return
    status = state["status"]
    console.say(
        state["name"] + " — " + STATES.get(status, status),
        "good"
        if status == "succeeded"
        else "bad"
        if status in ("failed", "needs_review")
        else "warning",
    )
    console.say(
        "Route: " + state.get("route", "unknown") + " | Source: " + state.get("source", ""), "muted"
    )
    if state.get("target_lifecycle") == "retired":
        console.say(
            "Target retired. This is historical execution evidence; create a new plan for a new target.",
            "warning",
        )
    elif state.get("target", {}).get("library_url"):
        console.say("Open in Strategy: " + state["target"]["library_url"], "info")
    if state.get("error"):
        console.say(state["error"], "bad")
    for index, stage in enumerate(state.get("stages", []), 1):
        status_text = (
            "Passed"
            if stage["status"] == "succeeded"
            else STATES.get(stage["status"], stage["status"])
        )
        style = (
            "good"
            if stage["status"] == "succeeded"
            else "bad"
            if stage["status"] in ("failed", "interrupted")
            else "warning"
            if stage["status"] == "running"
            else "muted"
        )
        console.say(f"{index}. {stage['title']} — {status_text}", style)
        console.say(
            textwrap.fill(
                stage["description"],
                width=min(100, shutil.get_terminal_size((120, 30)).columns),
                initial_indent="   ",
                subsequent_indent="   ",
            )
        )
        if stage.get("diagnostic"):
            console.say("   " + stage["diagnostic"], "bad")
    if status == "succeeded":
        console.say(
            "Configured checks passed. Full visual, functional and security acceptance is still separate.",
            "warning",
        )
    if status == "needs_reference":
        console.say(
            f"Next: ./migrate configure {state['name']} --tableau-export YOUR_EXPORT.tsv", "info"
        )
    elif status in ("ready", "failed", "interrupted", "awaiting_next_stage", "partially_validated"):
        console.say(
            f"Next: ./migrate {'run' if status == 'ready' else 'resume'} {state['name']}", "info"
        )
    console.say(f"Inspect: ./migrate inspect {state['name']} ir --pager", "muted")


def doctor(root, console, pipeline, live):
    values = credentials(root)
    checks = []
    for module in ["psycopg", "yaml", "jsonschema", "mstrio", "playwright"]:
        checks.append(
            {
                "check": module,
                "available": importlib.util.find_spec(module) is not None,
                "detail": "Installed Python dependency",
            }
        )
    checks.append(
        {
            "check": "Settings file (.env)",
            "available": settings_path(root).is_file(),
            "detail": "Values are never displayed. Change them on the TUI's Settings tab "
            "or with ./dev env",
        }
    )
    for key in [
        "STRATEGY_LIBRARY_URL",
        "STRATEGY_PROJECT_ID",
        "STRATEGY_WAREHOUSE_DATASOURCE_ID",
        "POC_READER_PASSWORD",
    ]:
        value = values.get(key) or ""
        placeholder = value.startswith("REPLACE_")
        checks.append(
            {
                "check": key,
                "available": bool(value) and not placeholder,
                "detail": (
                    "Still the .env.example placeholder; run ./dev env --review"
                    if placeholder
                    else "Configured"
                    if value
                    else "Missing; set it on the Settings tab, or with ./dev env"
                ),
            }
        )
    auth = bool(
        values.get("STRATEGY_API_TOKEN")
        or values.get("STRATEGY_USERNAME")
        and values.get("STRATEGY_PASSWORD")
    )
    checks.append(
        {
            "check": "Strategy authentication",
            "available": auth,
            "detail": (
                "Credentials configured; not a successful live login"
                if auth
                else "Missing; set it with ./dev env --only strategy"
            ),
        }
    )
    checks.append(
        {
            "check": "Docker executable",
            "available": bool(shutil.which("docker")),
            "detail": "Executable only; warehouse/SDS availability must be checked separately",
        }
    )
    if live:
        from stc_migration.adapters.strategy.library_ui import check_browser

        try:
            check_browser()
        except PipelineError as error:
            checks.append({"check": "Chromium", "available": False, "detail": str(error)})
        else:
            checks.append(
                {"check": "Chromium", "available": True, "detail": "Headless browser launched"}
            )
        log = root / "outputs/control/doctor-live.log"
        code = pipeline.runner(
            worker_command("strategy_preflight"), log, lambda m: console.say(m, progress=True)
        )
        reason = None
        if code:
            # Name the cause when the worker gave one, such as the wrong project.
            lines = (
                log.read_text(encoding="utf-8", errors="replace").splitlines()
                if log.exists()
                else []
            )
            reason = next(
                (x for x in reversed(lines) if x.startswith("Strategy project check")), None
            )
        checks.append(
            {
                "check": "Live Strategy discovery",
                "available": code == 0,
                "detail": (reason + " Log: " if reason else "Read-only discovery; see ") + str(log),
            }
        )
    from stc_migration.interfaces.operator_warnings import BLOCKING, operator_warnings

    warnings = operator_warnings(root)
    if console.json_mode:
        console.emit(
            {
                "warnings": warnings,
                "checks": checks,
                "scope": "Local checks"
                + (" plus live Strategy discovery" if live else "; no vendor contact"),
            }
        )
    else:
        if warnings:
            console.say("What would stop or limit work", "title")
            for w in warnings:
                mark = "STOPS " if w["severity"] == BLOCKING else "LIMITS"
                console.say(f"{mark} {w['problem']}", "warning")
                console.say(f"       Affects: {w['stops']} Fix: {w['fix']}", "muted")
            console.say()
        console.say("Environment checks", "title")
        for c in checks:
            console.say(
                ("OK   " if c["available"] else "MISS ") + c["check"] + " — " + c["detail"],
                "good" if c["available"] else "warning",
            )
        console.say(
            "No dependency is installed and no container is started automatically.", "muted"
        )
    passed = all(c["available"] for c in checks if c["check"] != "Docker executable")
    return 0 if passed and not any(w["severity"] == BLOCKING for w in warnings) else 2


def workbook_path(root, given):
    source = Path(given).expanduser()
    if not source.is_absolute():
        source = (Path.cwd() / source) if (Path.cwd() / source).is_file() else root / source
    if not source.is_file():
        raise PipelineError(f"No workbook at {given}.")
    return source


def import_extract_command(root, console, args):
    """Preview, then create, a database holding a packaged workbook's extract data."""
    from datetime import date
    import re

    from stc_migration.adapters.tableau import extract_import
    from stc_migration.adapters.tableau.workbook_xml import parse_workbook
    from stc_migration.adapters.warehouse import databases

    source = workbook_path(root, args.source)
    if source.suffix.lower() != ".twbx":
        raise PipelineError("Only a packaged workbook (.twbx) carries extract data.")
    if args.database and not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", args.database):
        raise PipelineError("A database name is lower-case letters, digits and _, up to 48.")
    try:
        import tableauhyperapi  # noqa: F401
    except ImportError:
        raise PipelineError("The extract reader is not installed: run ./dev setup.") from None
    settings = credentials(root)
    lines = []
    say = lines.append
    with extract_import.opened_extracts(source) as get:
        try:
            planned = extract_import.plan(source, extract_import.describer(get), args.database)
        except ValueError as error:
            raise PipelineError(str(error)) from None
        database = planned["database"]
        entry = databases.registry(root).get(database, {})
        copy = Path(planned["workbook_copy"])
        say(f"{source.name} → PostgreSQL database {database}")
        for table in planned["tables"]:
            say("")
            say(
                f"{table['schema']}.{table['table']}: {table['rows']:,} rows from "
                f"{table['hyper_schema']}.{table['hyper_table']} in {table['file']}"
            )
            for column in table["columns"]:
                renamed = (
                    f"{column['remote']} → {column['name']}"
                    if column["remote"] != column["name"]
                    else column["name"]
                )
                say(f"  {renamed} ({column['pg_type']})")
            for note in table["notes"]:
                say(f"  ! It {note}.")
        say("")
        say(
            f"Workbook copy that reads the database: {copy.relative_to(root) if copy.is_relative_to(root) else copy}"
        )
        if entry.get("loaded"):
            say(f"Imported {entry['loaded']}.")
        if entry.get("datasource_id"):
            say(f"Strategy datasource: {entry['datasource_name']} ({entry['datasource_id']}).")
        result = {"plan": planned, "registry": entry}
        fingerprint = databases.fingerprint(source)

        def write_the_copy():
            text = extract_import.workbook_member(source)[1]
            rewritten = extract_import.rewrite(text, planned, settings)
            extract_import.write_copy(
                source,
                planned["member"],
                rewritten,
                copy,
                {t["file"] for t in planned["tables"]},
            )
            read_back = parse_workbook(copy)
            return {
                s["table"]
                for s in read_back["datasources"]
                if s["connection"].get("class") == "postgres"
                and s["connection"].get("dbname") == database
            }

        load = bool(args.apply)
        if args.apply and entry.get("loaded") and not args.replace:
            if not databases.exists(settings, database):
                say(
                    f"{database} was imported on {entry['loaded']} but no longer exists; "
                    "loading it again."
                )
            elif entry.get("source_sha256") not in (None, fingerprint):
                raise PipelineError(
                    f"{source.name} changed since it was imported on {entry['loaded']}. "
                    "Add --replace to load it again (this replaces the database)."
                )
            else:
                load = False
                if not copy.exists():
                    write_the_copy()
                    say(f"Wrote the workbook copy again: {copy.name}.")
                say(
                    f"Already imported on {entry['loaded']} from this same workbook; skipped. "
                    "Add --replace to load it again."
                )
        if load:
            if not entry.get("loaded") and databases.exists(settings, database):
                raise PipelineError(
                    f"A database named {database} exists but was not made by this tool. "
                    "Choose another name with --database."
                )
            console.say(f"Copying the data into {database}…", progress=True)
            checks = databases.create(
                settings,
                planned,
                get,
                lambda message: console.say(message, progress=True),
                replace=args.replace or bool(entry.get("loaded")),
            )
            wanted = {f"{t['schema']}.{t['table']}" for t in planned["tables"]}
            # Recorded before the copy is written: the database is the tool's from now on.
            databases.record(
                root,
                database,
                source=str(source),
                source_sha256=fingerprint,
                workbook_copy=str(copy),
                tables=sorted(wanted),
                loaded=date.today().isoformat(),
                checks=checks["tables"],
            )
            bound = write_the_copy()
            entry = databases.registry(root)[database]
            for check in checks["tables"]:
                mark = "✓" if check["matches_extract"] else "✗"
                say(
                    f"{mark} {check['table']}: {check['rows']:,} rows"
                    + (
                        ""
                        if check["matches_extract"]
                        else "; value counts differ in " + ", ".join(check["differences"])
                    )
                )
            say(
                f"{'✓' if wanted <= bound else '✗'} The workbook copy reads "
                + (", ".join(sorted(bound)) or "no table of the database")
                + "."
            )
            if not checks["readers"]:
                say("! No read-only users exist yet; run ./init to create them.")
        if args.datasource and entry.get("datasource_id") and not load:
            say(
                f"Strategy datasource {entry['datasource_name']} ({entry['datasource_id']}) "
                "already made for this database; skipped."
            )
        elif args.datasource:
            if not entry.get("loaded"):
                raise PipelineError("Import the data first (--apply), then add --datasource.")
            from stc_migration.adapters.strategy.datasource import SDSPostgres, provision
            from stc_migration.adapters.strategy.sdk import connect

            for key in ("STRATEGY_SDS_AGENT_ID", "STRATEGY_SDS_AGENT_NAME"):
                if not settings.get(key):
                    raise PipelineError(f"Set {key} on the Settings tab first (docs/sds-setup.md).")
            config = SDSPostgres(
                agent_id=settings["STRATEGY_SDS_AGENT_ID"],
                agent_name=settings["STRATEGY_SDS_AGENT_NAME"],
                database=database,
                name=f"STC_{database}_SDS",
            )
            conn = connect(settings)
            try:
                created = provision(conn, config)
            finally:
                conn.close()
            databases.record(
                root,
                database,
                datasource_id=created["datasource_id"],
                datasource_name=config.name,
            )
            entry = databases.registry(root)[database]
            say(
                ("Created" if created["created"] else "Reusing")
                + f" the Strategy datasource {config.name} ({created['datasource_id']})."
            )
        if not args.apply and not args.datasource:
            say(
                "This was a preview. --apply creates the database in the local warehouse and "
                "writes the workbook copy; --datasource then creates its Strategy datasource "
                "(writes to Strategy)."
            )
        elif entry.get("loaded") and not entry.get("datasource_id"):
            say("Next: --datasource, so that Strategy can read the database through SDS.")
        elif entry.get("datasource_id"):
            say(
                "Next: ./migrate models --source "
                f'"{Path(entry["workbook_copy"]).name}" (from inputs/), then migrate its '
                "dashboards from the copy."
            )
    if console.json_mode:
        console.emit({**result, "registry": entry, "messages": lines})
    else:
        for line in lines:
            console.say(line)
    return 0


def translate_command(root, console, args):
    """Check an operator's translation of one calculation; with --save, record it."""
    from stc_migration.adapters.environment import settings_file
    from stc_migration.adapters.strategy import operator_translations as ot
    from stc_migration.adapters.strategy.onboarded_metrics import rule_name
    from stc_migration.adapters.tableau.workbook_xml import parse_workbook
    from stc_migration.domain.workbook import normalize
    from stc_migration.interfaces.mosaic_models import warehouse_evaluator

    source = workbook_path(root, args.source)
    workbook = normalize(parse_workbook(source))
    tables = {s.id: s.table for s in workbook.sources if s.table}
    calculations = [f for f in workbook.fields if f.formula and f.datasource_id in tables]
    found = [f for f in calculations if f.caption == args.metric]
    if len(found) != 1:
        names = ", ".join(sorted({f.caption for f in calculations})) or "none"
        what = "Several calculations are" if found else "No calculation on a warehouse table is"
        raise PipelineError(f"{what} named {args.metric!r}. Calculations: {names}.")
    field = found[0]
    table = tables[field.datasource_id]
    formula = field.formula.strip()
    report = {"metric": field.caption, "table": table, "tableau": ot.normalized(formula)}
    lines = [f"{field.caption} on {table}", f"Tableau: {report['tableau']}"]

    def finish(code, *more):
        if console.json_mode:
            console.emit({**report, "messages": [*lines[2:], *more]})
        else:
            for line in (*lines, *more):
                console.say(line)
        return code

    rule = rule_name(formula)
    if rule:
        return finish(0, f"The built-in rule {rule} already converts it; nothing to translate.")
    saved = ot.load()
    existing = saved.get(ot.key(formula))
    if existing:
        report["existing"] = existing["id"]
        lines.append(
            f"Already translated as {existing['id']} by {existing['reviewed_by']}. To replace "
            f"it, remove it first: ./migrate translations --remove {existing['id']}"
        )
    try:
        columns = ot.columns_of(field, workbook)
    except ValueError as error:
        raise PipelineError(f"{field.caption} cannot be translated yet: {error}") from None
    report["columns"] = columns
    lines.append("Columns it reads: " + ", ".join(f"{{{c}}} ({t})" for c, t in columns.items()))
    if not (args.strategy or args.sql):
        return finish(
            0,
            "",
            "Write the same number twice, with {column} for each column:",
            "  --strategy  the Strategy metric formula. The built-in rules write, for example,",
            '              Sum({amount}) / Sum({billed}) or Avg(Case({state} = "Open", 1, 0)).',
            "  --sql       a PostgreSQL expression for the same number, for example",
            "              SUM({amount}::numeric) / NULLIF(SUM({billed}::numeric), 0).",
            "  --example   a value read from Tableau: :NUMBER for the whole table, or",
            "              COLUMN=VALUE:NUMBER for one group. Give at least one; two is better.",
            "Then add --reviewed-by, --reason and --save.",
        )
    problems = ot.check_text(args.strategy, args.sql, columns)
    if problems:
        raise PipelineError(" ".join(problems))
    physical = {
        f.source_name.strip("[]"): f.datatype
        for f in workbook.fields
        if f.datasource_id == field.datasource_id and not f.formula
    }
    try:
        examples = [ot.parse_example(text, physical) for text in args.example or ()]
    except ValueError as error:
        raise PipelineError(str(error)) from None
    results = []
    if examples:
        settings = credentials(root)
        try:
            results = ot.check_examples(warehouse_evaluator(settings), table, args.sql, examples)
        except OSError as error:
            raise PipelineError(f"The warehouse could not check the examples: {error}") from None
    report["examples"] = results
    lines.append("")
    for result in results:
        where = " & ".join(f"{k}={v}" for k, v in result["where"].items()) or "whole table"
        mark = "✓" if result["passed"] else "✗"
        lines.append(
            f"{mark} {where}: Tableau {result['tableau']}, warehouse {result['warehouse']}"
        )
    passed = bool(results) and all(r["passed"] for r in results)
    provisional = args.evidence == "none"
    if provisional:
        lines.append(
            "Without Tableau evidence this translation is provisional: models use it, but it "
            "is never a permanent rule."
        )
    if not args.save:
        if not results and not provisional:
            return finish(0, "Checked the text only. Add --example with values read from Tableau.")
        if not results:
            return finish(0, "Nothing saved. Add --reviewed-by, --reason and --save to keep it.")
        return finish(
            0 if passed else 1,
            "Nothing saved. Add --reviewed-by, --reason and --save to keep it."
            if passed
            else "The SQL does not give Tableau's numbers; nothing saved.",
        )
    missing = [
        flag
        for flag, value in (("--reviewed-by", args.reviewed_by), ("--reason", args.reason))
        if not (value or "").strip()
    ]
    if existing or missing or not (passed or (provisional and not results)):
        reason = (
            "it is already translated"
            if existing
            else f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} missing"
            if missing
            else "every --example must match Tableau"
            if results
            else "give at least one --example read from Tableau, or --evidence none"
        )
        return finish(1, f"Not saved: {reason}.")
    new = ot.entry(
        field,
        source.name,
        columns,
        args.strategy,
        args.sql,
        args.type,
        results,
        args.reviewed_by,
        args.reason,
        {t["id"] for t in saved.values()},
    )
    new["evidence"] = args.evidence
    new["provisional"] = provisional
    saved[new["formula_sha256"]] = new
    ot.save(saved)
    report["saved"] = new["id"]
    return finish(
        0,
        f"Saved as {new['id']} in rules/metric_translations.json; commit it to share it.",
        "./migrate models now converts this calculation. Strategy's numbers are checked "
        "against the warehouse when the model is created (--apply).",
    )


def tableau_readings_command(root, console, args):
    """Find the SQL Tableau Desktop logged for a workbook and run it again."""
    from contextlib import nullcontext
    from datetime import date
    import zipfile

    from stc_migration.adapters.tableau import extract_import, query_log
    from stc_migration.adapters.tableau.workbook_xml import parse_workbook
    from stc_migration.adapters.warehouse import databases

    source = workbook_path(root, args.source)
    if args.log:
        log = Path(args.log).expanduser()
        files = query_log.log_files(log)
    else:
        # Copies in outputs/tableau_logs first, then Tableau Desktop's own folder.
        candidates = [root / "outputs/tableau_logs", *query_log.desktop_log_folders()]
        log, files = candidates[0], []
        for folder in candidates:
            files = query_log.log_files(folder)
            if files:
                log = folder
                break
        if files and log != candidates[0]:
            console.say(f"Reading Tableau Desktop's logs in {log}")
    if not files:
        raise PipelineError(
            f"No Tableau Desktop log at {log}, nor in Tableau Desktop's own Logs folder. "
            "Open the workbook in Tableau Desktop first, or give --log."
        )
    # A workbook and its PostgreSQL copy share their readings: Tableau may have shown
    # either, the extract (replayed on the extract) or the copy (replayed on PostgreSQL).
    original = source
    for entry in databases.registry(root).values():
        if (
            entry.get("workbook_copy")
            and Path(entry["workbook_copy"]).resolve() == source.resolve()
        ):
            original = Path(entry["source"])
    copy = next(
        (
            Path(e["workbook_copy"])
            for e in databases.registry(root).values()
            if e.get("source") and Path(e["source"]).resolve() == original.resolve()
        ),
        None,
    )
    names = {source.stem, original.stem} | ({copy.stem} if copy else set())
    tables = set()
    captions = {}
    for workbook in {source, original} | ({copy} if copy and copy.exists() else set()):
        if not workbook.exists():
            continue
        parsed = parse_workbook(workbook)
        tables |= {
            s["table"]
            for s in parsed["datasources"]
            if s["connection"].get("class") == "postgres" and s["table"]
        }
        for field in parsed["fields"]:
            captions.setdefault(field["source_name"].strip("[]"), field["caption"])
    tables = sorted(tables)
    hyper = original.suffix.lower() == ".twbx" and original.exists()
    if hyper:
        with zipfile.ZipFile(original) as archive:
            members = archive.namelist()
        hyper = any(m.lower().endswith(".hyper") for m in members)
    fingerprints = {str(f): query_log.digest(f) for f in files}
    folder = root / "outputs/tableau_readings" / original.stem
    saved_path = folder / "readings.json"
    saved = json.loads(saved_path.read_text()) if saved_path.exists() else None
    if (
        saved
        and not args.refresh
        and set(fingerprints.values()) <= set((saved.get("logs") or {}).values())
    ):
        readings = saved["queries"]
        matched = sum(1 for r in readings if r["matches_log"])
        lines_out = [
            f"Already read these logs on {saved['captured']}: {len(readings)} queries, "
            f"{matched} replayed with the row count Tableau logged; skipped. "
            "Add --refresh to replay them again.",
            f"Readings: {saved_path.relative_to(root)}",
        ]
        if console.json_mode:
            console.emit({**saved, "skipped": True, "messages": lines_out})
        else:
            for line in lines_out:
                console.say(line)
        return 0 if readings and matched == len(readings) else 1
    found = []
    for file in files:
        with open(file, encoding="utf-8", errors="replace") as lines:
            found += query_log.queries(lines, tables=tables, workbook=names)
    unique = {}
    for item in found:
        unique[(item["protocol"], " ".join(item["sql"].split()))] = item
    found = list(unique.values())
    settings = credentials(root)
    runners = {"postgres": query_log.runner(settings)}
    opened = extract_import.opened_extracts(original) if hyper else nullcontext()
    with opened as get:
        if hyper:
            runners["hyper"] = query_log.hyper_runner(get, members)
        readings = query_log.replay(runners, found)
    for reading in readings:
        reading["fields"] = [
            captions.get(query_log.field_of(c), query_log.field_of(c)) for c in reading["columns"]
        ]
    matched = sum(1 for r in readings if r["matches_log"])
    report = {
        "workbook": original.name,
        "workbook_names": sorted(names),
        "database": settings.get("PGDATABASE"),
        "tables": tables,
        "logs": fingerprints,
        "captured": date.today().isoformat(),
        "queries": readings,
    }
    lines_out = [
        f"{len(found)} quer{'y' if len(found) == 1 else 'ies'} Tableau ran for "
        + (" or ".join(sorted(names)))
        + f" in {len(files)} log file{'s' if len(files) != 1 else ''}; "
        + f"{matched} replayed with the row count Tableau logged."
    ]
    for reading in readings:
        mark = (
            "✓"
            if reading["matches_log"]
            else "?"
            if reading["matches_log"] is None and not reading.get("error")
            else "✗"
        )
        detail = (
            reading.get("error")
            or reading.get("skipped")
            or (
                f"{reading['replayed_rows']} rows"
                + (
                    ""
                    if reading["logged_rows"] is None
                    else f", Tableau logged {reading['logged_rows']}"
                )
                + (" (uses today's date)" if reading.get("depends_on_today") else "")
            )
        )
        where = "extract" if reading["protocol"] == "hyper" else reading["protocol"]
        lines_out.append(
            f"{mark} [{where}] {', '.join(reading['fields']) or ' '.join(reading['sql'].split())[:80]} — {detail}"
        )
    if not found:
        lines_out.append(
            "Open the workbook in Tableau Desktop, show each sheet once, then run this again "
            "with the newest log."
        )
    if args.save and found:
        folder.mkdir(parents=True, exist_ok=True)
        saved_path.write_text(json.dumps(report, indent=2, default=str) + "\n")
        lines_out.append(f"Saved: {saved_path.relative_to(root)}")
    if console.json_mode:
        console.emit({**report, "messages": lines_out})
    else:
        for line in lines_out:
            console.say(line)
    return 0 if found and matched == len(found) else 1


def translations_command(root, console, args):
    """List the saved operator translations, or remove one."""
    from stc_migration.adapters.strategy import operator_translations as ot
    from stc_migration.interfaces.supported import usage

    saved = ot.load()
    if args.remove:
        match = [k for k, t in saved.items() if t["id"] == args.remove]
        if not match:
            raise PipelineError(f"No translation {args.remove}. See ./migrate translations.")
        del saved[match[0]]
        ot.save(saved)
        console.say(
            f"Removed {args.remove}. Models already created with it keep their metric.", "good"
        )
        return 0
    used = usage(root)
    rows = sorted(saved.values(), key=lambda t: t["id"])
    if console.json_mode:
        console.emit([{**t, "used": used["mosaic-operator", t["id"]]} for t in rows])
        return 0
    if not rows:
        console.say("No operator translations yet. Add one with ./migrate translate.", "muted")
        return 0
    console.table(
        ["ID", "NAME", "TABLEAU", "EVIDENCE", "REVIEWED BY", "IN YOUR WORK"],
        [
            (
                t["id"] + (" (provisional)" if t.get("provisional") else ""),
                t["name"],
                t["tableau_formula"],
                t.get("evidence", "tableau-desktop"),
                t["reviewed_by"],
                str(used["mosaic-operator", t["id"]] or "—"),
            )
            for t in rows
        ],
    )
    return 0


def upload_command(root, console, pipeline, args, source):
    """Preview a .twbx's extract uploads; with --apply, upload and check them."""
    from stc_migration.interfaces import uploaded_models

    def look():
        return uploaded_models.preview(
            root, source, tables=args.table, groups=args.group, name=args.folder
        )

    try:
        result = look()
    except ValueError as error:
        raise PipelineError(str(error)) from None
    if not args.apply:
        if console.json_mode:
            console.emit(result)
        else:
            for line in uploaded_models.preview_lines(result):
                console.say(line)
        return 0
    failed = None
    log = Path(result["folder"]) / "logs/upload_extract.log"
    for worker, arguments in uploaded_models.steps(result, source, args.group):
        console.say("Uploading the extract and checking its totals…", progress=True)
        code = pipeline.execute(
            worker_command(worker, *arguments),
            log,
            lambda message: console.say(message, progress=True),
        )
        if code:
            lines = log.read_text(errors="replace").strip().splitlines() if log.exists() else []
            failed = lines[-1].strip() if lines else "no output"
    after = look()
    if console.json_mode:
        console.emit({**after, "failed": failed})
    else:
        for line in uploaded_models.preview_lines(after, apply=True):
            console.say(line)
        if failed:
            console.say(f"The upload stopped: {failed}\n  Full log: {log}", "warning")
        elif all(e["checked"] for e in after["tables"]):
            console.say("Every extract table was uploaded and its totals matched.", "good")
    return 1 if failed else 0


def models_command(root, console, pipeline, args):
    """Preview the Mosaic models a workbook needs; with --apply, create and check them."""
    from stc_migration.interfaces import mosaic_models

    settings = credentials(root)
    source = workbook_path(root, args.source)
    if args.serve_mode == "upload":
        return upload_command(root, console, pipeline, args, source)

    def look():
        return mosaic_models.preview(
            root,
            source,
            tables=args.table,
            groups=args.group,
            name=args.folder,
            settings=settings,
            warehouse=mosaic_models.warehouse_probe(settings),
            serve_mode={"in-memory": "in_memory", "live": "connect_live"}.get(args.serve_mode),
        )

    try:
        result = look()
    except ValueError as error:
        raise PipelineError(str(error)) from None
    if not args.apply:
        if console.json_mode:
            console.emit(result)
        else:
            for line in mosaic_models.preview_lines(result):
                console.say(line)
        return 0
    if not result["datasource_id"]:
        raise PipelineError("Set the warehouse datasource ID on the Settings tab first.")
    outcomes = []
    logs = root / "outputs/mosaic" / result["name"] / "logs"
    for entry, commands in mosaic_models.steps(result, source):
        table = entry["table"]
        for worker, arguments in commands:
            what = (
                "creating the model"
                if worker == "onboard_mosaic_table"
                else ("adding the metrics and checking their numbers")
            )
            console.say(f"{table}: {what}…", progress=True)
            log = logs / f"{table}-{worker}.log"
            code = pipeline.execute(
                worker_command(worker, *arguments),
                log,
                lambda message: console.say(message, progress=True),
            )
            if code:
                lines = log.read_text(errors="replace").strip().splitlines() if log.exists() else []
                reason = lines[-1].strip() if lines else "no output"
                outcomes.append(
                    {"table": table, "status": "failed", "log": str(log), "reason": reason}
                )
                break
        else:
            outcomes.append({"table": table, "status": "succeeded"})
    engine = Control(root)
    engine.sync()
    engine.close()
    after = look()
    failed = [o for o in outcomes if o["status"] == "failed"]
    if console.json_mode:
        console.emit({**after, "outcomes": outcomes})
    else:
        for line in mosaic_models.preview_lines(after, apply=True):
            console.say(line)
        for outcome in failed:
            console.say(
                f"{outcome['table']} stopped: {outcome['reason']}\n  Full log: {outcome['log']}",
                "warning",
            )
        if not outcomes:
            console.say("Nothing to create.", "good")
        elif not failed:
            only = {e["table"] for e in after["tables"] if e["attributes_only"]}
            done = {o["table"] for o in outcomes}
            if done <= only:
                console.say(
                    "Every model was created, with attributes only: there were no metrics to "
                    "check against the warehouse.",
                    "good",
                )
            elif done & only:
                console.say(
                    "Every model was created. Those with metrics matched the warehouse; "
                    + ", ".join(sorted(done & only))
                    + " have attributes only.",
                    "good",
                )
            else:
                console.say(
                    "Every model was created and its numbers matched the warehouse.", "good"
                )
    return 1 if failed else 0


def supported_command(root, console, args):
    """What the tool can rebuild so far, and how often this project's checked work uses it."""
    from stc_migration.interfaces.supported import markdown, supported

    if args.markdown:
        sys.stdout.write(markdown())
        return 0
    rows = supported(root, args.area)
    if console.json_mode:
        console.emit(rows)
        return 0
    console.table(
        ["AREA", "RULE OR RECIPE", "STATUS", "IN YOUR WORK"],
        [(r["area_label"], r["name"], r["status_label"], r["used_label"]) for r in rows],
    )
    console.say(
        "Anything not listed goes to review. Each item in full: docs/supported.md, or "
        "./migrate --json supported.",
        "muted",
    )
    return 0


def settings_command(root, console, args):
    """List the settings, show one, or check and save a new value: the Settings tab's rules."""
    from stc_migration.adapters.environment import settings_file

    path = settings_path(root)
    values = settings_file.read(path)

    def describe(setting):
        value = values.get(setting.key, "")
        problem = settings_file.check(setting, value) if value else None
        return {
            "key": setting.key,
            "label": settings_file.LABELS[setting.key],
            "group": setting.group,
            # Secrets are never printed, not even in JSON.
            "value": ("set" if value else "") if setting.is_secret else value,
            "secret": setting.is_secret,
            "problem": problem,
            "read_only": setting.group in settings_file.READ_ONLY_GROUPS,
            "help": setting.help,
        }

    if not args.key:
        if args.value or args.stdin or args.clear:
            raise PipelineError("Name the setting to change, for example STRATEGY_PROJECT_ID.")
        rows = [describe(s) for s in settings_file.SETTINGS]
        if console.json_mode:
            console.emit(rows)
        else:
            console.table(
                ["SETTING", "NAME", "VALUE", "CHECK"],
                [
                    (
                        r["key"],
                        r["label"],
                        ("hidden, set" if r["value"] else "not set")
                        if r["secret"]
                        else r["value"] or "not set",
                        f"! {r['problem']}" if r["problem"] else "ok" if r["value"] else "empty",
                    )
                    for r in rows
                ],
            )
            if not path.is_file():
                console.say(
                    "There is no .env yet. Run ./init, or ./dev env, to create it.", "warning"
                )
        return 0
    setting = settings_file.BY_KEY.get(args.key.upper())
    if setting is None:
        raise PipelineError(f"Unknown setting {args.key}. ./migrate settings lists them all.")
    changes = sum(bool(x) for x in (args.value is not None, args.stdin, args.clear))
    if changes > 1:
        raise PipelineError("Give the new value one way: as an argument, --stdin or --clear.")
    if not changes:
        row = describe(setting)
        if console.json_mode:
            console.emit(row)
        else:
            shown = (
                ("hidden, set" if row["value"] else "not set") if row["secret"] else row["value"]
            )
            console.say(f"{row['label']} ({row['key']}): {shown or 'not set'}")
            console.say(row["help"], "muted")
            if row["problem"]:
                console.say(f"Problem: {row['problem']}", "warning")
        return 0
    if args.stdin:
        value = sys.stdin.readline().rstrip("\r\n")
    else:
        value = "" if args.clear else args.value
    problem = settings_file.update(path, setting.key, value)
    label = settings_file.LABELS[setting.key]
    if problem:
        raise PipelineError(f"{label} not saved: {problem}.")
    result = {"saved": setting.key, "backup": str(path.with_name(path.name + ".backup"))}
    if console.json_mode:
        console.emit(result)
    else:
        console.say(f"Saved {label}. The previous file is kept as .env.backup.", "good")
        if setting.key in os.environ:
            console.say(
                f"An exported {setting.key} still replaces this value in this terminal.", "warning"
            )
    return 0


def tui(root, console):
    from stc_migration.interfaces.terminal_menu import launch

    return launch(build_parser(), STATES, lambda argv: main(argv, root), console)


def assessment_view(result, console):
    if console.json_mode:
        console.emit(result)
        return
    source = result["source"]
    console.say(Path(source["path"]).name + " — offline migration assessment", "title")
    console.say(
        f"Dashboards assessed {len(result['dashboards'])}/{source['dashboard_count']} · "
        f"Worksheets {source['worksheet_count']} · Calculations {source['calculation_count']}"
    )
    sources = ", ".join(ds["connection"].get("class", "unknown") for ds in source["datasources"])
    console.say("Source connections · " + (sources or "none"), "muted")
    for item in result["dashboards"]:
        console.say("\n" + item["name"], "title")
        for sheet in item["worksheets"]:
            marks = ", ".join(mark or "unspecified" for mark in sheet["marks"]) or "unspecified"
            console.say(f"  {sheet['name']} · {marks}")
        for route, outcome in item["routes"].items():
            if route != "mixed":
                label = STATES[outcome["status"]]
                line = f"  {route} · {label}. {outcome['reason']}"
                console.say(
                    textwrap.fill(
                        line,
                        width=min(110, shutil.get_terminal_size((120, 30)).columns),
                        subsequent_indent="    ",
                    )
                )
    if result["planning_blockers"]:
        console.say("\nPlanning blockers by dashboard count", "title")
        for blocker in result["planning_blockers"]:
            console.say(f"  {blocker['dashboard_count']} · {blocker['reason']}")
    if result["dashboards"]:
        console.say("\nMixed route evaluation requires a mixed validation profile.", "muted")


def main(argv=None, root=None):
    """Run one command. A workbook that reads an imported database switches the database
    settings for this command only (adapters/warehouse/databases.py)."""
    from stc_migration.adapters.warehouse.databases import SWITCHED

    saved = {key: os.environ.get(key) for key in SWITCHED}
    try:
        return _main(argv, root)
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _command_workbook(root, args):
    """The workbook a command works on, if it names one."""
    given = getattr(args, "source", None)
    if args.command == "run-zoned" and getattr(args, "run", None):
        try:
            given = read(root / "outputs/zoned_runs" / args.run / "plan.json").get("source")
        except (OSError, ValueError):
            given = None
    if not given or args.command == "import-extract":
        return None
    for candidate in (Path(given).expanduser(), Path.cwd() / given, root / given):
        if candidate.is_file():
            return candidate
    return None


def _main(argv=None, root=None):
    root = Path(root or ROOT).resolve()
    argv = list(sys.argv[1:] if argv is None else argv)
    # Output flags work before or after the subcommand; JSON is always ANSI-free.
    color = "auto"
    json_mode = False
    clean = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--json":
            json_mode = True
        elif arg == "--no-color":
            color = "never"
        elif arg == "--color":
            i += 1
            if i >= len(argv) or argv[i] not in ("auto", "always", "never"):
                print("--color requires auto, always or never", file=sys.stderr)
                return 2
            color = argv[i]
        elif arg.startswith("--color="):
            color = arg.split("=", 1)[1]
            if color not in ("auto", "always", "never"):
                print("Invalid color mode", file=sys.stderr)
                return 2
        else:
            clean.append(arg)
        i += 1
    console = Console(root, color, json_mode)
    parser = build_parser()
    try:
        args = parser.parse_args(clean)
    except PipelineError as error:
        console.emit(
            {"error": "Invalid arguments", "message": str(error), "next": "./migrate --help"}
        ) if json_mode else console.say(
            "Check command: " + str(error) + "\nUse ./migrate --help.", "bad"
        )
        return 2
    pipeline = Pipeline(root, console)
    workbook = _command_workbook(root, args)
    if workbook:
        from stc_migration.adapters.strategy.settings import credentials as current
        from stc_migration.adapters.warehouse.databases import activate

        activate(root, workbook, current(root))
    if args.command is None:
        from stc_migration.interfaces.interface_catalog import catalog

        if json_mode:
            console.emit(
                {
                    "actions": [a.command for a in catalog(parser)],
                    "tui": "./migrate",
                    "help": "./migrate --help",
                }
            )
        elif sys.stdin.isatty() and console.out.isatty():
            try:
                return tui(root, console)
            except (KeyboardInterrupt, EOFError):
                return 130
        else:
            console.say(
                "Launch the tabbed interface in an interactive terminal: ./migrate", "title"
            )
            parser.print_help()
        return 0
    engine = None
    try:
        if args.command == "help":
            from stc_migration.interfaces.interface_catalog import catalog

            selected = next((a.parser for a in catalog(parser) if a.command == args.topic), parser)
            text = selected.format_help()
            console.emit({"command": args.topic, "help": text}) if json_mode else console.say(text)
            return 0
        if args.command == "glossary":
            from stc_migration.interfaces.glossary import lookup

            rows = lookup(STATES, args.term, args.section)
            if not rows:
                raise PipelineError(
                    "No glossary match. Use ./migrate glossary without a search to browse all terms and states."
                )
            if json_mode:
                console.emit(rows)
            else:
                text = "\n\n".join(
                    r["title"]
                    + " ["
                    + r["section"]
                    + "]\n"
                    + textwrap.fill(r["description"], width=100)
                    for r in rows
                )
                console.document(text, args.pager)
            return 0
        if args.command == "modes":
            from stc_migration.interfaces.interface_catalog import catalog

            rows = [
                {
                    "mode": a.command,
                    "page": a.page,
                    "effects": a.effect,
                    "description": a.description,
                }
                for a in catalog(parser)
            ]
            console.emit(rows) if json_mode else console.table(
                ["MODE", "PAGE", "EFFECTS"], [(r["mode"], r["page"], r["effects"]) for r in rows]
            )
            return 0
        if args.command == "doctor":
            return doctor(root, console, pipeline, args.live)
        writes = (
            args.command in ("run", "resume", "run-workbook", "run-zoned")
            or (args.command == "models" and args.apply)
            or (args.command == "import-extract" and args.datasource)
            or (
                args.command == "debug"
                and getattr(args, "action", None) in ("step", "continue", "rerun")
            )
        )
        if writes:
            from stc_migration.interfaces.operator_warnings import BLOCKING, operator_warnings

            for warning in operator_warnings(root):
                if warning["severity"] == BLOCKING:
                    console.say(
                        f"Warning: {warning['problem']} {warning['fix']}", "warning", progress=True
                    )
        if args.command == "assess":
            from stc_migration.interfaces.workbook_assessment import assess_workbook

            assessment_view(assess_workbook(pipeline.path(args.source), args.dashboard), console)
            return 0
        if args.command in ("plan-zoned", "run-zoned"):
            from stc_migration.interfaces.zoned_workflow import STAGE_SECONDS, plan_zoned, run_zoned

            if args.command == "plan-zoned":
                result = plan_zoned(
                    pipeline,
                    args.source,
                    args.dashboard,
                    args.name,
                    worksheet=args.worksheet,
                    partial=args.partial,
                )
            else:
                result = run_zoned(pipeline, args.run)
                if result["status"] == "succeeded":
                    console.migration_progress(
                        STAGE_SECONDS, result["steps"], "inventory", "Refresh inventory"
                    )
                    console.say(
                        "Refreshing the Strategy inventory after acceptance.", progress=True
                    )
                    code = pipeline.execute(
                        worker_command("refresh_platform_inventory"),
                        root / "outputs/zoned_runs" / args.run / "logs/inventory.log",
                        lambda message: console.say(message, progress=True),
                    )
                    if code:
                        result["inventory_warning"] = (
                            "Live inventory refresh failed. See logs/inventory.log for this run."
                        )
                    else:
                        console.migration_progress(
                            STAGE_SECONDS, {**result["steps"], "inventory": "succeeded"}
                        )
                engine = Control(root)
                engine.sync()
                engine.close()
            if json_mode:
                console.emit(result)
            else:
                console.say(f"{result['dashboard']} · {result['status']}")
                for item in result["steps"]:
                    console.say(item["description"] if isinstance(item, dict) else item)
                if result.get("reason"):
                    console.say(result["reason"])
                if result.get("review_path"):
                    console.say("Review details: " + result["review_path"])
            # 0: ready or done; 3: a plan that needs review; 2: an error or failed run.
            if result["status"] in ("planned", "succeeded"):
                return 0
            return 3 if result["status"] == "needs_review" else 2
        if args.command == "run-workbook":
            from stc_migration.interfaces.workbook_run import run_workbook

            report = run_workbook(
                pipeline,
                args.source,
                args.name,
                read(pipeline.path(args.profiles)) if args.profiles else None,
                args.semantic_evidence,
                zoned=args.zoned,
            )
            engine = Control(root)
            engine.sync()
            if json_mode:
                console.emit(report)
            else:
                console.table(
                    ["DASHBOARD", "STATE", "REASON"],
                    [
                        (
                            item["dashboard"],
                            STATES.get(item["status"], item["status"]),
                            item["reason"],
                        )
                        for item in report["dashboards"]
                    ],
                )
                for item in report["dashboards"]:
                    console.say(item["dashboard"] + " — " + item["reason"])
            return 0 if report["status"] == "succeeded" else 2
        if args.command == "plan":
            state = pipeline.plan(
                args.source,
                args.name,
                args.dashboard,
                args.worksheet,
                args.route,
                args.validation,
                args.tableau_export,
                args.target_name,
                args.preserve_colors,
                not args.no_publish,
            )
            engine = Control(root)
            engine.sync()
            run_view(state, console)
            return 0
        if args.command == "configure":
            run_view(pipeline.configure(args.run, args.validation, args.tableau_export), console)
            return 0
        if args.command == "debug":
            from stc_migration.bootstrap import Debugger

            debugger = Debugger(pipeline)
            allowed = {
                "status": set(),
                "checkpoint": set(),
                "step": set(),
                "continue": set(),
                "pause": set(),
                "breakpoints": {"breakpoints"},
                "replay": {"stage", "snapshot", "object_id", "artifact"},
                "rerun": {"stage", "allow_writes"},
                "fork": {"name", "dashboard", "worksheet", "object_id"},
            }
            for option in (
                "stage",
                "snapshot",
                "object_id",
                "artifact",
                "breakpoints",
                "name",
                "dashboard",
                "worksheet",
                "allow_writes",
            ):
                if (
                    getattr(args, option) not in (None, False)
                    and option not in allowed[args.action]
                ):
                    raise PipelineError(
                        "--"
                        + option.replace("_", "-")
                        + " does not apply to debug "
                        + args.action
                        + ". No operation was started."
                    )
            if args.snapshot is not None and args.snapshot < 1:
                raise PipelineError("Snapshot IDs start at 1.")
            if args.action == "status":
                data = debugger.status(args.run)
            elif args.action == "checkpoint":
                data = debugger.checkpoint(args.run)
            elif args.action == "breakpoints":
                if args.breakpoints is None:
                    raise PipelineError(
                        "Supply --breakpoints STAGE,STAGE (or an empty string to clear)."
                    )
                data = debugger.breakpoints(
                    args.run,
                    []
                    if args.breakpoints == "none"
                    else [s.strip() for s in args.breakpoints.split(",") if s.strip()],
                )
            elif args.action == "pause":
                data = debugger.pause(args.run)
            elif args.action == "replay":
                data = debugger.replay(
                    args.run, args.stage, args.snapshot, args.object_id, args.artifact
                )
            elif args.action == "fork":
                data = debugger.fork(
                    args.run, args.name, args.dashboard, args.worksheet, args.object_id
                )
                engine = Control(root)
                engine.sync()
            else:
                data = debugger.execute(args.run, args.action, args.stage, args.allow_writes)
            if json_mode:
                console.emit(data)
            elif args.action == "fork":
                run_view(data, console)
            elif args.action == "replay":
                console.document(data, args.pager)
            else:
                console.say(
                    "Debugger — " + args.run + " | " + STATES.get(data["status"], data["status"]),
                    "title",
                )
                console.say(
                    "Next stage: "
                    + str(data["next_stage"] or "None")
                    + " | Breakpoints: "
                    + (", ".join(data["breakpoints"]) or "None"),
                    "info",
                )
                console.table(
                    ["STAGE", "STATE", "DESCRIPTION"],
                    [
                        (s["key"], STATES.get(s["status"], s["status"]), s["description"])
                        for s in data["stages"]
                    ],
                )
                console.table(
                    ["SNAPSHOT", "STAGE", "BOUNDARY", "ARTIFACTS"],
                    [
                        (s["id"], s["stage"], s["phase"], s["artifact_count"])
                        for s in data["snapshots"]
                    ],
                )
                console.say(
                    "Step executes one stage. Replay reads saved evidence only. Rerun preserves target journals and invalidates downstream checks.",
                    "muted",
                )
            return 0
        if args.command in ("run", "resume", "validate"):
            from stc_migration.bootstrap import Debugger

            result = pipeline.run(
                args.run,
                args.command == "validate",
                getattr(args, "until", None),
                observer=Debugger(pipeline).capture,
            )
            run_view(result, console)
            engine = Control(root)
            engine.sync()
            return 0
        if args.command == "runs":
            rows = pipeline.summaries()
            console.emit(rows) if json_mode else console.table(
                ["RUN", "STATE", "ROUTE", "TARGET"],
                [
                    (
                        r["name"],
                        STATES.get(r["status"], r["status"]),
                        r.get("route"),
                        "Retired"
                        if r.get("target_lifecycle") == "retired"
                        else "Retained evidence",
                    )
                    for r in rows
                ],
            )
            return 0
        if args.command == "status" and args.run:
            run_view(pipeline.state(args.run), console)
            return 0
        engine = Control(root)
        if args.command in ("sync", "status"):
            data = engine.sync() if args.command == "sync" else engine.summary()
            if json_mode:
                console.emit(data)
            else:
                console.say("Migration inventory — retained evidence", "title")
                console.say(
                    "This view does not make a fresh vendor probe. Refresh local files with ./migrate sync.",
                    "muted",
                )
                console.table(["OBJECT TYPE", "COUNT"], list(data["objects_by_kind"].items()))
                console.table(
                    ["DASHBOARD STATE", "COUNT"],
                    [(STATES.get(k, k), v) for k, v in data["dashboards_by_state"].items()],
                )
                console.say(
                    "Review items: " + str(sum(data["reviews_by_status"].values())), "warning"
                )
                console.say(
                    "Next: ./migrate list --kind dashboard | ./migrate reviews | ./migrate runs",
                    "info",
                )
        elif args.command in ("list", "inventory"):
            if args.limit < 0:
                raise PipelineError("--limit must be zero or greater.")
            rows = engine.objects(args.kind, args.state)
            if args.search:
                rows = [
                    r
                    for r in rows
                    if args.search.casefold() in (r["name"] + " " + r["id"]).casefold()
                ]
            if json_mode:
                console.emit(rows)
            else:
                shown = rows[: args.limit] if args.limit else rows
                console.table(
                    ["NAME", "KIND", "STATE", "ID"],
                    [
                        (r["name"], r["kind"], STATES.get(r["state"], r["state"]), r["id"])
                        for r in shown
                    ],
                )
                console.say(
                    f"{len(shown)} of {len(rows)} items. Use --limit 0 for all; --json for exact IDs.",
                    "muted",
                )
                console.say(
                    "Details: ./migrate show OBJECT_ID | Artifacts: ./migrate artifacts OBJECT_ID",
                    "info",
                )
        elif args.command == "show":
            data = next((o for o in engine.objects() if o["id"] == args.id), None)
            if data is None:
                raise PipelineError(
                    "Unknown object ID. Refresh with ./migrate sync and copy an ID from ./migrate list --json."
                )
            console.emit(data) if json_mode else console.document(data)
        elif args.command == "models":
            return models_command(root, console, pipeline, args)
        elif args.command == "import-extract":
            return import_extract_command(root, console, args)
        elif args.command == "translate":
            return translate_command(root, console, args)
        elif args.command == "translations":
            return translations_command(root, console, args)
        elif args.command == "tableau-readings":
            return tableau_readings_command(root, console, args)
        elif args.command == "supported":
            return supported_command(root, console, args)
        elif args.command == "settings":
            return settings_command(root, console, args)
        elif args.command == "progress":
            from stc_migration.interfaces.dashboard_progress import (
                dashboard_progress,
                dashboard_statuses,
                render_lines,
            )
            from stc_migration.domain.progress import STATUSES

            objects = engine.objects()
            if not args.dashboard:
                statuses = dashboard_statuses(root, objects)
                if json_mode:
                    console.emit(statuses)
                else:
                    names = {o["id"]: o["name"] for o in objects}
                    console.table(
                        ["DASHBOARD", "STATUS"],
                        [
                            (names[key], f"{STATUSES[value].mark} {STATUSES[value].label}")
                            for key, value in statuses.items()
                        ],
                    )
                return 0
            matches = [
                o
                for o in objects
                if o["kind"] == "dashboard" and args.dashboard in (o["id"], o["name"])
            ]
            if len(matches) != 1:
                raise PipelineError(
                    "Several dashboards have that name; use its ID from ./migrate list --kind dashboard --json."
                    if matches
                    else "Unknown dashboard. Use a name or ID from ./migrate list --kind dashboard."
                )
            record = matches[0]
            workbook = next((o for o in objects if o["id"] == record.get("parent")), {})
            data = dashboard_progress(root, record, workbook.get("path"))
            console.emit(data) if json_mode else console.document("\n".join(render_lines(data)))
        elif args.command == "reviews":
            rows = engine.reviews()
            if json_mode:
                console.emit(rows)
            else:
                console.table(
                    ["CODE", "STATE", "WHY REVIEW IS NEEDED", "ID"],
                    [
                        (
                            r["code"],
                            STATES.get(r["status"], r["status"]),
                            r["detail"],
                            r["review_id"],
                        )
                        for r in rows
                    ],
                )
                console.say(
                    "Generate a decision form: ./migrate review-template REVIEW_ID --output outputs/decision.json",
                    "info",
                )
                console.say(
                    "Only deferral and separately named metric definitions are supported decisions; a review does not waive parity.",
                    "muted",
                )
        elif args.command in ("artifacts", "inspect"):
            inspect(args, root, pipeline, engine, console)
        elif args.command == "review-template":
            data = engine.template(args.id)
            path = pipeline.path(args.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2) + "\n")
            console.emit(data) if json_mode else console.say(
                "Decision template saved: " + str(path), "good"
            )
        elif args.command == "review-apply":
            data = engine.apply(read(pipeline.path(args.file)))
            console.emit(data) if json_mode else console.say(
                "Human decision recorded. No target was changed.", "good"
            )
        elif args.command == "review-overlay":
            data = engine.overlay()
            path = pipeline.path(args.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2) + "\n")
            console.emit(data) if json_mode else console.say(
                "Approved naming overlay saved: " + str(path), "good"
            )
        elif args.command == "parity":
            sys.path.insert(0, str(root / "outputs/visual_deps"))
            from stc_migration.adapters.evidence.visual_parity import compare_images

            data = compare_images(
                args.source,
                args.target,
                args.source_sha256,
                args.plan_sha256,
                args.output,
                args.max_changed_fraction,
                args.pixel_tolerance,
            )
            console.emit(data) if json_mode else console.document(data)
            return 0 if data["passed"] else 2
        return 0
    except Exception as error:
        message = console.redact(str(error))
        if json_mode:
            console.emit(
                {
                    "error": type(error).__name__,
                    "message": message,
                    "next": "Use ./migrate --help, or inspect the run logs.",
                }
            )
        else:
            console.say("Stopped: " + message, "bad")
        return 2
    finally:
        if engine:
            engine.close()


if __name__ == "__main__":
    raise SystemExit(main())

"""Where one dashboard stands on the fixed migration steps, in plain words.

Reads the newest recorded attempt for the dashboard (a zoned run, a pipeline run or a
workbook run) and the offline readiness check, and shows them as one checklist. Local
files only; nothing here contacts Strategy.
"""

from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path

from stc_migration.domain import progress as steps
from stc_migration.domain.progress import (
    BLOCKED,
    DONE,
    RUNNING,
    STATUSES,
    STOPPED,
    WAITING,
    plain_status,
    step_entry,
)

# Messages runs record, and what they mean for someone who did not write the code.
PLAIN_REASONS = (
    (
        "Select a page whose physical fields and Tableau formulas match one reconciled Mosaic model",
        "No single Mosaic model has every field and calculation this dashboard uses: "
        "either none has them all, or more than one could be used.",
    ),
    (
        "No verified existing Mosaic table binding for",
        "No Mosaic model in Strategy holds this dashboard's tables yet.",
    ),
    (
        "A direct physical table binding",
        "The dashboard does not read one warehouse table directly, which the tool needs.",
    ),
    (
        "Multiple Mosaic models contain",
        "More than one Mosaic model holds these tables, and the tool will not guess which.",
    ),
    ("Chromium is missing", "The browser the tool drives is not installed for this user."),
    (
        "Configure a blank Grid Strategy template",
        "No blank Strategy dashboard template is set. Add it on the Settings tab.",
    ),
    (
        "Requires one direct PostgreSQL schema.table source",
        "Its data does not come straight from one warehouse table, which the tool needs.",
    ),
    (
        "No saved matching full dashboard deployment",
        "No run has saved this dashboard in Strategy yet.",
    ),
    (
        "No matching saved target or workbook run",
        "No run has saved this dashboard in Strategy yet.",
    ),
    (
        "Compare genuine source and target renderings",
        "Compare the Strategy dashboard with Tableau by eye: correct numbers and a "
        "successful save do not prove they look the same.",
    ),
    (
        "Execute the exact source revision and retain genuine Tableau exports",
        "Export this data from Tableau so its numbers can be compared.",
    ),
    ("Expression has no supported conversion rule", "No rule converts this calculation yet."),
    (
        "Same caption has different formulas",
        "Two calculations have the same name but different formulas.",
    ),
    (
        "Empty business key",
        "A chart has a row with no label (an empty category), so its numbers cannot be "
        "matched row by row.",
    ),
)
READINESS_MARKS = {"ready": "✓", "check": "!", "manual": "✗"}


def plain_reason(reason):
    if not reason:
        return None
    reason = str(reason)
    plain = next((plain for prefix, plain in PLAIN_REASONS if prefix in reason), None)
    if plain:
        return plain
    # Drop a Python error class name such as "ValueError: ", which means nothing to a reader.
    head, _, rest = reason.partition(": ")
    return rest if rest and head.isidentifier() and head.endswith("Error") else reason


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def latest_attempt(root, record):
    """The newest recorded attempt at this whole dashboard, or None."""
    name, source = record["name"], record.get("source_sha256")
    found = []
    for folder in (root / "outputs/zoned_runs").glob("*"):
        spec = _read(folder / "plan.json") or _read(folder / "review.json")
        if not spec or spec.get("dashboard") != name or spec.get("worksheet"):
            continue
        if spec.get("source_sha256") != source:
            continue
        for kind, file in (("zoned-run", "result.json"), ("zoned-plan", "plan.json")):
            if (folder / file).is_file():
                break
        else:
            kind, file = "zoned-review", "review.json"
        path = folder / file
        found.append((path.stat().st_mtime, kind, folder.name, _read(path) or {}, spec))
    for path in (root / "outputs/runs").glob("*/run.json"):
        run = _read(path)
        if run and run.get("dashboard") == name and run.get("source_sha256") == source:
            found.append((path.stat().st_mtime, "pipeline-run", path.parent.name, run, run))
    for path in (root / "outputs/workbook_runs").glob("*/result.json"):
        report = _read(path)
        if not report or report.get("source_sha256") != source:
            continue
        for row in report.get("dashboards", []):
            # A row that started a zoned run is represented by that run itself.
            if row.get("dashboard") == name and not row.get("zoned_run"):
                found.append((path.stat().st_mtime, "workbook-run", report["name"], row, row))
    if not found:
        return None
    at, kind, run, data, spec = max(found, key=lambda item: item[0])
    return {"kind": kind, "run": run, "data": data, "spec": spec, "at": at}


@lru_cache(maxsize=64)
def _readiness(path, mtime, size, dashboard):
    from stc_migration.adapters.translation.zoned_dashboard import dashboard_readiness

    return dashboard_readiness(Path(path), dashboard)


def mosaic_metrics(root):
    """(name, Tableau formula) of metrics already in a published, reconciled Mosaic model.

    Only models on the configured warehouse datasource count, when one is configured.
    """
    from stc_migration.adapters.strategy.settings import credentials

    root = Path(root)
    try:
        datasource = credentials(root).get("STRATEGY_WAREHOUSE_DATASOURCE_ID")
    except OSError:
        datasource = None
    from stc_migration.adapters.warehouse.databases import datasource_ids

    imported = datasource_ids(root)
    found = set()
    for path in (root / "outputs/mosaic").glob("**/deployment.json"):
        deployed, plan = _read(path), _read(path.with_name("plan.json"))
        if not deployed or not plan:
            continue
        if not (deployed.get("published") and deployed.get("reconciliation_passed")):
            continue
        if deployed.get("plan_sha256") != plan.get("plan_sha256"):
            continue
        if datasource and plan.get("datasource_id") not in {datasource} | imported:
            continue
        formulas = {m.get("source_id"): m.get("source_formula") for m in plan.get("metrics", [])}
        for metric in deployed.get("metrics", []):
            found.add((metric.get("name"), formulas.get(metric.get("source_id"))))
    return found


def with_mosaic(ready, known):
    """Readiness where metrics Mosaic already has are ready, without changing the cache."""
    if not ready or not known:
        return ready
    metrics = [
        {**m, "state": "ready", "kind": "Already in the Mosaic model", "reason": None}
        if (m["name"], m["formula"]) in known
        else m
        for m in ready["metrics"]
    ]
    return {**ready, "metrics": metrics}


def readiness(path, dashboard, known=None):
    """Readiness for one dashboard, cached until its workbook file changes."""
    path = Path(path)
    stat = path.stat()
    return with_mosaic(_readiness(str(path), stat.st_mtime_ns, stat.st_size, dashboard), known)


PERSON_NEEDED = "Some metrics, charts or objects marked ✗ below need a person first."


def needs_a_person(ready):
    """True when the offline check found an item no rule or recipe rebuilds yet."""
    return bool(ready) and any(
        item["state"] == "manual" for items in ready.values() for item in items
    )


def effective_status(state, ready):
    """The plain status, where an item that needs a person makes a dashboard need attention.

    Done and running dashboards keep their status: the ✗ items do not undo what was saved.
    """
    status = plain_status(state)
    if status.key in ("ready", "not_started") and needs_a_person(ready):
        return STATUSES["attention"]
    return status


def dashboard_statuses(root, objects):
    """{dashboard ID: plain status key} for every dashboard in the inventory."""
    root = Path(root)
    paths = {o["id"]: o.get("path") for o in objects if o["kind"] == "workbook"}
    result, known = {}, mosaic_metrics(root)
    for record in objects:
        if record["kind"] != "dashboard":
            continue
        ready = None
        path = paths.get(record.get("parent"))
        if path and plain_status(record.get("state")).key in ("ready", "not_started"):
            try:
                ready = readiness(root / path, record["name"], known)
            except (OSError, ValueError, SyntaxError):
                ready = None
        result[record["id"]] = effective_status(record.get("state"), ready).key
    return result


def dashboard_progress(root, record, workbook_path):
    """Build the checklist for one dashboard record from the inventory."""
    root = Path(root)
    attempt = latest_attempt(root, record)
    ready, ready_error = None, None
    try:
        ready = (
            readiness(root / workbook_path, record["name"], mosaic_metrics(root))
            if workbook_path
            else None
        )
    except (OSError, ValueError, SyntaxError) as error:
        ready_error = str(error)
    reason, status_state = record.get("reason"), record.get("state")
    current = None
    if attempt is None:
        checklist = [step_entry(key, DONE if key == "read" else WAITING) for key in steps.STEP_KEYS]
        reason = None
    elif attempt["kind"] == "zoned-run":
        data = attempt["data"]
        checklist = steps.steps_from_stages(data.get("steps", {}), steps.ZONED_STAGES)
        status_state = data.get("status")
        reason = data.get("reason") or record.get("reason")
        current = data.get("current_step")
    elif attempt["kind"] == "zoned-plan":
        checklist = [step_entry(key, DONE if key == "read" else WAITING) for key in steps.STEP_KEYS]
        status_state, reason = "planned", None
    elif attempt["kind"] == "zoned-review":
        checklist = [step_entry(key, DONE if key == "read" else WAITING) for key in steps.STEP_KEYS]
        status_state = "needs_review"
        reason = "Some metrics or a dashboard control are new and need a one-time check first."
    elif attempt["kind"] == "pipeline-run":
        data = attempt["data"]
        stages = {s["key"]: s.get("status") for s in data.get("stages", [])}
        checklist = steps.steps_from_stages(stages, steps.PIPELINE_STAGES, read_done=False)
        status_state = data.get("status")
        reason = data.get("error") or record.get("reason")
    else:
        row = attempt["data"]
        checklist = [step_entry(key, DONE if key == "read" else WAITING) for key in steps.STEP_KEYS]
        status_state, reason = row.get("status"), row.get("reason")

    status = effective_status(status_state, ready)
    later_attempt = None
    if plain_status(record.get("state")).key == "done" and status.key != "done":
        # The saved, verified dashboard stays done; a later attempt that did not finish
        # (for example a re-test) is a note, not the dashboard's status.
        later_attempt = plain_reason(reason) or status.label + "."
        status, reason, current = STATUSES["done"], None, None
    if status.key == "attention" and not reason and needs_a_person(ready):
        reason = PERSON_NEEDED
    older_run = status.key == "done" and (attempt is None or later_attempt)
    if older_run:
        checklist = [step_entry(key, DONE) for key in steps.STEP_KEYS]
    if current and status.key == "running":
        for stage_step in steps.ZONED_STAGES.get(current, ()):
            index = steps.STEP_KEYS.index(stage_step)
            if checklist[index]["state"] == WAITING:
                checklist[index] = step_entry(stage_step, RUNNING)
    if ready and status.key != "done":
        _mark_readiness(checklist, ready)
    if status.key == "attention" and not steps.holding_step(checklist):
        # The run stopped before any step recorded it: put the reason on the next step.
        waiting = next((s for s in checklist if s["state"] == WAITING), None)
        if waiting:
            checklist[checklist.index(waiting)] = step_entry(waiting["key"], STOPPED)
    holding = steps.holding_step(checklist)
    result = {
        "name": record["name"],
        "id": record.get("id"),
        "status": {"key": status.key, "label": status.label, "mark": status.mark},
        "steps": checklist,
        "holding": None,
        "readiness": ready,
        "readiness_error": ready_error,
        "attempt": None,
        "saved_dashboard_id": None,
        "notes": [],
    }
    if attempt:
        result["attempt"] = {
            "kind": attempt["kind"],
            "run": attempt["run"],
            "at": datetime.fromtimestamp(attempt["at"]).strftime("%d %b %H:%M"),
        }
        result["saved_dashboard_id"] = attempt["data"].get("dashboard_id")
    if later_attempt:
        run = attempt["run"]
        if attempt["kind"] == "zoned-plan":
            note = f"A later plan, {run}, was made but not run."
        elif attempt["kind"] == "zoned-review":
            note = f"A later plan, {run}, needs a one-time check before it can run."
        else:
            note = f"A later run, {run}, did not finish: {later_attempt}"
        result["notes"].append(note + " The dashboard saved earlier is not affected.")
    elif older_run:
        result["notes"].append(
            "An older run migrated this dashboard; its step-by-step record was not kept."
        )
    if status_state == "target_verified_source_or_parity_pending" or (
        status.key == "done" and attempt and attempt["kind"].startswith("zoned")
    ):
        result["notes"].append(
            "Checked against the database. A Tableau comparison step will be added once "
            "Tableau Server is connected."
        )
    if holding:
        result["holding"] = {
            "step": holding["key"],
            "reason": plain_reason(reason) if status.key == "attention" else None,
            "detail": reason
            if status.key == "attention" and reason and plain_reason(reason) != reason
            else None,
            "next": next_action(holding, ready, attempt, status),
        }
    return result


def _mark_readiness(checklist, ready):
    """Flag steps that cannot finish on their own, from the offline readiness check."""
    worst = {}

    def flag(step, state):
        order = ("ready", "check", "manual")
        if order.index(state) > order.index(worst.get(step, "ready")):
            worst[step] = state

    for metric in ready["metrics"]:
        flag("data", metric["state"])
    for chart in ready["charts"]:
        flag("charts", chart["state"])
    for item in ready["other"]:
        step = {"Dashboard size": "charts", "Layout container": "charts", "Data sources": "data"}
        flag(step.get(item["name"], "finish"), item["state"])
    for key, state in worst.items():
        index = steps.STEP_KEYS.index(key)
        if state != "ready" and checklist[index]["state"] == WAITING:
            note = "needs a person" if state == "manual" else "needs a one-time check"
            checklist[index] = step_entry(key, BLOCKED, note)
            if state == "manual":
                # Same mark as the items below that need a person.
                checklist[index]["mark"] = "✗"


def next_action(holding, ready, attempt, status):
    key, state = holding["key"], holding["state"]
    if state == RUNNING:
        return "Running now. The checklist updates as each step finishes."
    manual = ready and any(m["state"] == "manual" for m in ready["metrics"])
    if key == "data" and manual:
        return "Create the metrics marked ✗ below in the Mosaic model by hand, then run again."
    if key == "charts" and ready and any(c["state"] == "manual" for c in ready["charts"]):
        return (
            "Charts marked ✗ need a new chart recipe (docs/how-to/add-a-chart-type.md). "
            "The other charts can be migrated one at a time: open the dashboard, select a "
            "chart and press W."
        )
    if state == BLOCKED:
        return (
            "Items marked ! need a one-time check by a developer (docs/operations.md), "
            "then plan the dashboard again."
        )
    if attempt and attempt["kind"] in ("zoned-run", "pipeline-run"):
        return (
            f"Open the step's log (A: files of run {attempt['run']}), fix the cause, "
            "then resume the run with the same name."
        )
    if key == "data":
        return "Ask the Mosaic model owner to add the missing tables or metrics, then run again."
    return "Fix the cause above, then run the dashboard again."


def render_lines(result):
    """The checklist as text. Lines start with a mark so screens can colour them."""
    status = result["status"]
    lines = [result["name"], f"{status['mark']} {status['label']}"]
    if result["attempt"]:
        attempt = result["attempt"]
        lines.append(f"  Last attempt {attempt['run']} · {attempt['at']}")
    if result["saved_dashboard_id"]:
        lines.append(f"  Saved in Strategy as dashboard {result['saved_dashboard_id']}")
    lines += ["", "STEPS"]
    for step in result["steps"]:
        note = f"  ({step['note']})" if step["note"] else ""
        lines.append(f"{step['mark']} {step['number']}  {step['label']}{note}")
    holding = result["holding"]
    if holding and (holding["reason"] or holding["next"]):
        lines += ["", "WHAT IS HOLDING IT UP"]
        if holding["reason"]:
            lines.append(holding["reason"])
        if holding["detail"]:
            lines.append("  Details: " + holding["detail"])
        lines.append("Next: " + holding["next"])
    ready = result["readiness"]
    if ready:
        lines += ["", *readiness_lines(ready)]
    elif result["readiness_error"]:
        lines += ["", "Could not check the workbook: " + result["readiness_error"]]
    for note in result["notes"]:
        lines += ["", note]
    lines += ["", "✓ automatic or done   ! needs a one-time check   ✗ needs a person   · not yet"]
    return lines


def _count(items, word_ready, word_check, word_manual):
    counts = {s: sum(i["state"] == s for i in items) for s in READINESS_MARKS}

    def phrase(count, words):
        # "1 needs a check", "2 need a check"; "1 has a recipe", "2 have a recipe".
        if count == 1:
            words = words.replace("need ", "needs ", 1).replace("have ", "has ", 1)
        return f"{count} {words}"

    parts = [
        phrase(counts["ready"], word_ready),
        phrase(counts["check"], word_check) if counts["check"] else None,
        phrase(counts["manual"], word_manual) if counts["manual"] else None,
    ]
    return " · ".join(p for p in parts if p)


def readiness_lines(ready, worksheet=None):
    charts = [c for c in ready["charts"] if worksheet in (None, c["worksheet"])]
    names = {name for c in charts for name in c["metrics"]}
    metrics = [m for m in ready["metrics"] if worksheet is None or m["name"] in names]
    lines = [f"METRICS  {_count(metrics, 'automatic', 'need a check', 'by hand in Mosaic')}"]
    for metric in metrics:
        detail = metric["kind"] or "no rule yet: create it by hand in Mosaic"
        if metric["state"] == "check":
            detail += " (needs a one-time check)"
        lines.append(f"{READINESS_MARKS[metric['state']]} {metric['name']}: {detail}")
    if not metrics:
        lines.append("· No calculated measures found on these charts.")
    lines += [
        "",
        "THIS CHART"
        if worksheet
        else f"CHARTS  {_count(charts, 'have a recipe', 'need a check', 'need a new recipe')}",
    ]
    for chart in charts:
        detail = chart["chart"] + (f": {chart['reason']}" if chart["reason"] else "")
        lines.append(f"{READINESS_MARKS[chart['state']]} {chart['name']}: {detail}")
    if ready["other"] and worksheet is None:
        lines += ["", "OTHER DASHBOARD OBJECTS"]
        for item in ready["other"]:
            count = f" ×{item['count']}" if item["count"] > 1 else ""
            lines.append(
                f"{READINESS_MARKS[item['state']]} {item['name']}{count}: {item['reason']}"
            )
    return lines

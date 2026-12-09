"""Data-first terminal workspace. Browsing never opens a command-construction form.

Only the UI thread touches curses. Long operations run in a separate CLI process;
its redacted output is drained by a reader thread and rendered by the UI thread.
"""

from collections import Counter, deque
from dataclasses import dataclass, field
import contextlib
import io
import json
import os
from pathlib import Path
import queue
import re
import signal
import subprocess
import sys
import threading
import time

from stc_migration.adapters.environment import settings_file
from stc_migration.domain.progress import (
    PIPELINE_STAGES,
    STATUS_ORDER,
    STATUSES,
    plain_status,
    steps_from_stages,
)
from stc_migration.interfaces.dashboard_progress import plain_reason, readiness_lines, render_lines
from stc_migration.interfaces.interface_catalog import catalog
from stc_migration.interfaces.operator_warnings import summary as operator_summary
from stc_migration.interfaces.terminal_menu import put, edit_text, form, read_key
from stc_migration.interfaces.console import MIGRATION_PROGRESS_PREFIX


NAV_PAGES = (
    "Overview",
    "Inventory",
    "Pipeline",
    "Reviews",
    "Artifacts",
    "Supported",
    "Settings",
    "Tools",
    "Learn",
)
PAGE_LABELS = {
    "Overview": "Overview",
    "Inventory": "Workbooks",
    "Pipeline": "Runs",
    "Reviews": "Reviews",
    "Artifacts": "Files",
    "Debug": "Run steps",
    "Supported": "Supported",
    "Settings": "Settings",
    "Tools": "Checks",
    "Learn": "Help",
}
STATUS_EXPLAINED = {
    "done": "Saved in Strategy, and every chart's numbers matched the warehouse database.",
    "running": "A run is working on these, or paused between steps.",
    "ready": "Planned and ready to start. Nothing has been written to Strategy yet.",
    "attention": "These cannot finish on their own yet: a run stopped, or some metrics, "
    "charts or objects need a person. Select one to see which step and why.",
    "not_started": "Found in the workbooks, but no run has tried them yet.",
}
SHORT_GROUPS = {
    "warehouse": "Warehouse",
    "strategy": "Strategy",
    "sds": "SDS",
    "tableau": "Tableau",
}
REVIEW_TYPES = {
    "CALCULATION_REVIEW": "Calculation to check",
    "TARGET_NOT_MIGRATED": "Not migrated yet",
    "VISUAL_PARITY_REQUIRED": "Compare the look",
    "SOURCE_EXECUTION_REQUIRED": "Needs a Tableau export",
    "DASHBOARD_MIGRATION_PENDING": "Migration pending",
    "METRIC_DEFINITION_CONFLICT": "Same name, two formulas",
    "PLAN_REJECTED": "Plan refused",
}
CHECK_NAMES = {
    "psycopg": "Database driver (psycopg)",
    "yaml": "YAML reader (PyYAML)",
    "jsonschema": "Schema checker (jsonschema)",
    "mstrio": "Strategy library (mstrio)",
    "playwright": "Browser automation (Playwright)",
    "Docker executable": "Docker",
}
TONE_COLORS = {"good": 2, "busy": 1, "attention": 4, "idle": 0}
MARK_COLORS = {"✓": 2, "▶": 1, "○": 1, "!": 4, "✗": 3}


COMPACT_STATES = {
    "succeeded": "Passed",
    "pending": "Pending",
    "running": "Running",
    "ready": "Ready",
    "inventoried": "Discovered",
    "candidate": "Candidate",
    "not_migrated": "Not migrated",
    "failed": "Failed",
    "interrupted": "Interrupted",
    "needs_review": "Needs review",
    "pending_human_review": "Needs human review",
    "manual_review": "Semantic review",
    "debug_paused": "Paused",
    "awaiting_next_stage": "Between stages",
    "target_verified_source_or_parity_pending": "Numbers checked; parity pending",
    "target_created_unverified": "Target unverified",
    "query_verified": "Query checked",
    "committed_not_fully_verified": "Saved; checks pending",
    "resolved_keep_separate": "Keep separate approved",
}


def fit_cell(value, width):
    value = str(value).replace("\n", " ")
    return (value if len(value) <= width else value[: max(0, width - 1)] + "…").ljust(width)


@dataclass
class Row:
    key: str
    cells: tuple
    data: object
    inspect_args: list = field(default_factory=list)


@dataclass
class View:
    title: str
    columns: tuple
    rows: list
    summary: str = ""
    empty: str = "No items yet."


class Backend:
    def __init__(self, root):
        self.root = Path(root)

    def query(self, argv):
        from stc_migration.interfaces.control_cli import main

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([*argv, "--json"], self.root)
        try:
            data = json.loads(out.getvalue())
        except json.JSONDecodeError:
            data = {"message": out.getvalue() or err.getvalue()}
        if code and isinstance(data, dict) and "error" in data:
            raise ValueError(data.get("message", str(data)))
        return data


class CommandJob:
    """A real CLI process, including its normal signal and journal semantics."""

    def __init__(self, root, argv, command=None):
        self.argv = argv
        self.lines = deque(maxlen=1500)
        self.messages = queue.Queue()
        self.result = None
        self.code = None
        self.started = time.monotonic()
        self.progress = JobProgress()
        self.run_name = None
        for i, arg in enumerate(argv[:-1]):
            if arg in ("debug", "run", "resume", "validate", "configure"):
                self.run_name = argv[i + 1]
                break
        self.process = subprocess.Popen(
            command or [sys.executable, "-m", "stc_migration", *argv, "--json"],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
            bufsize=1,
            env={**os.environ, "MIGRATION_TUI_PROGRESS": "1"},
        )
        self.output = []

        def drain():
            for line in self.process.stdout:
                self.messages.put(line)
            self.process.stdout.close()
            self.messages.put(None)

        self.thread = threading.Thread(target=drain, daemon=True)
        self.thread.start()

    def poll(self):
        while True:
            try:
                line = self.messages.get_nowait()
            except queue.Empty:
                break
            if line is None:
                self.code = self.process.wait()
                # Progress can precede the final JSON on the merged stream.
                text = "".join(self.output)
                for start in (i for i, c in enumerate(text) if c in "[{"):
                    try:
                        value, end = json.JSONDecoder().raw_decode(text[start:])
                        if not text[start + end :].strip():
                            self.result = value
                            break
                    except json.JSONDecodeError:
                        pass
                break
            if line.startswith(MIGRATION_PROGRESS_PREFIX):
                try:
                    event = json.loads(line[len(MIGRATION_PROGRESS_PREFIX) :])
                    self.progress.update(event, event.get("timestamp", time.monotonic()))
                except (ValueError, KeyError, TypeError):
                    pass
                else:
                    continue
            self.output.append(line)
            self.lines.extend(line.rstrip().splitlines())
        return self.code

    def interrupt(self):
        if self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGINT)


class JobProgress:
    """Estimate time from the stage plan and adjust for the observed execution pace."""

    def __init__(self):
        self.event = {}
        self.stage_started = 0
        self.actual_seconds = self.expected_seconds = 0

    def update(self, event, timestamp):
        active = self.event.get("active")
        if event["active"] != active:
            if active in event["completed"]:
                self.actual_seconds += max(0, timestamp - self.stage_started)
                self.expected_seconds += self.event["seconds"][active]
            self.stage_started = timestamp
        self.event = event

    def label(self, timestamp, tick):
        if not self.event.get("seconds"):
            cursor = tick % 10
            return "[" + "." * cursor + "#" + "." * (9 - cursor) + "]  ETA pending"
        stages = self.event["seconds"]
        completed = set(self.event["completed"])
        active = self.event["active"]
        speed = (
            max(0.5, min(4, self.actual_seconds / self.expected_seconds))
            if self.expected_seconds
            else 1
        )
        elapsed = max(0, timestamp - self.stage_started) if active else 0
        active_time = stages.get(active, 0)
        share = min(0.9, elapsed / (active_time * speed)) if active_time else 0
        units = sum(stages[key] for key in completed) + active_time * share
        percent = min(100, int(100 * units / sum(stages.values())))
        filled = percent // 10
        later = sum(
            seconds for key, seconds in stages.items() if key not in completed and key != active
        )
        eta = round(later * speed + max(0, active_time * speed - elapsed))
        mins, secs = divmod(eta, 60)
        estimate = f"ETA ~{mins}m {secs:02d}s" if mins else f"ETA ~{secs}s"
        if active_time and elapsed >= active_time * speed:
            estimate = (
                (f"ETA >{mins}m {secs:02d}s" if mins else f"ETA >{secs}s")
                if eta
                else "ETA recalculating"
            )
        if percent == 100:
            estimate = "Stages complete"
        stage = self.event.get("label") or ""
        return f"[{'#' * filled}{'.' * (10 - filled)}] {percent:3}%  {estimate}  {stage}".rstrip()


class Workspace:
    def __init__(self, root, parser, states, backend=None, color=True):
        self.root = Path(root)
        self.parser = parser
        self.states = states
        self.backend = backend or Backend(root)
        self.actions = catalog(parser)
        self.color = color
        self.page = "Overview"
        self.row = 0
        self.search = ""
        self.kind = "workbook"
        self.state_filter = ""
        self.run = None
        self.subject = None
        self.inventory_scope = ()
        self.view = View("", (), [])
        self.detail = None
        self.scroll = 0
        self.job = None
        self.message = "Browsing never changes anything in Strategy. ? shows the keys."
        self.history = []
        self.replay_snapshot = None
        self.forms = {}
        self.progress = None
        self.developer_help = False
        self.warnings, self._warnings_at = [], None
        self._detail_key = None
        self.back_stack = []
        self.refresh_warnings()
        self.reload()

    def query(self, argv):
        return self.backend.query(argv)

    def state_label(self, value):
        value = "Not recorded" if value is None else str(value)
        return str(COMPACT_STATES.get(value, self.states.get(value, value)))

    @staticmethod
    def status_cell(state):
        """The plain status of a recorded state, with its mark: '! Needs attention'."""
        status = plain_status(state)
        return f"{status.mark} {status.label}"

    def dashboard_statuses(self):
        """{dashboard ID: plain status key}, counting ✗ items as needing attention."""
        try:
            return self.query(["progress"]) or {}
        except Exception:
            return {}

    def with_status(self, objects, statuses):
        """Give each record its plain status key, the one every tab shows."""
        return [
            {**obj, "plain": statuses.get(obj.get("id")) or plain_status(obj.get("state")).key}
            for obj in objects
        ]

    def with_chart_status(self, dashboard, charts):
        """A chart that needs a new recipe needs attention, like its dashboard."""
        try:
            ready = (self.query(["progress", dashboard]) or {}).get("readiness") or {}
        except Exception:
            return charts
        manual = {c["worksheet"] for c in ready.get("charts", []) if c["state"] == "manual"}
        return [
            {**c, "plain": "attention"}
            if c.get("name") in manual and c["plain"] in ("ready", "not_started")
            else c
            for c in charts
        ]

    def matches_filter(self, obj):
        if not self.state_filter:
            return True
        if self.state_filter.startswith("plain:"):
            return obj["plain"] == self.state_filter[6:]
        return obj["state"] == self.state_filter

    def refresh_runs(self):
        return self.query(["runs"])

    def selected(self):
        rows = self.visible_rows()
        return rows[min(self.row, len(rows) - 1)] if rows else None

    def visible_rows(self):
        rows = self.view.rows
        if self.search:
            rows = [
                r
                for r in rows
                if self.search.casefold() in (" ".join(map(str, r.cells)) + " " + r.key).casefold()
            ]
        return rows

    def reload(self):
        """Each page immediately reads its domain data; no form or execute key."""
        old = self.selected()
        try:
            page = self.page
            if page == "Overview":
                estate = self.query(["status"])
                dashboards = self.with_status(
                    self.query(["list", "--kind", "dashboard", "--limit", "0"]),
                    self.dashboard_statuses(),
                )
                groups = {key: [] for key in STATUS_ORDER}
                for dashboard in dashboards:
                    groups[dashboard["plain"]].append(dashboard)
                total = len(dashboards)
                workbooks = estate.get("objects_by_kind", {}).get("workbook", 0)
                rows = []
                for key in STATUS_ORDER:
                    status, items = STATUSES[key], groups[key]
                    share = len(items) / total if total else 0
                    rows.append(
                        Row(
                            "status:" + key,
                            (
                                f"{status.mark} {status.label}",
                                str(len(items)),
                                "█" * round(share * 24) + f" {share:.0%}",
                            ),
                            {"plain": key, "dashboards": items},
                        )
                    )
                self.view = View(
                    "Migration progress",
                    ("STATUS", "DASHBOARDS", "SHARE"),
                    rows if total else [],
                    f"{total} dashboards in {workbooks} workbooks. Enter lists the dashboards "
                    "with that status.",
                    "No dashboards yet. Put .twb or .twbx files in inputs/, then press R on "
                    "the Workbooks tab.",
                )
            elif page == "Pipeline":
                runs = sorted(
                    self.refresh_runs(), key=lambda r: r.get("updated_at", ""), reverse=True
                )
                rows = [
                    Row(
                        r["name"],
                        (
                            r["name"],
                            ("Retired · " if r.get("target_lifecycle") == "retired" else "")
                            + self.status_cell(r["status"]),
                            r.get("dashboard") or r.get("target_name") or "",
                        ),
                        r,
                        ["status", r["name"]],
                    )
                    for r in runs
                ]
                counts = {
                    key: sum(plain_status(r["status"]).key == key for r in runs)
                    for key in STATUS_ORDER
                }
                self.view = View(
                    "Runs",
                    ("RUN", "STATUS", "DASHBOARD"),
                    rows,
                    "  ".join(
                        f"{STATUSES[key].mark} {counts[key]} "
                        + STATUSES[key]
                        .label.lower()
                        .replace("needs", "need" if counts[key] != 1 else "needs")
                        for key in STATUS_ORDER
                        if counts[key]
                    ),
                    "No runs yet. Press N to plan a workbook offline, or W on the Workbooks tab.",
                )
            elif page == "Inventory":
                self.reload_inventory()
            elif page == "Reviews":
                reviews = self.query(["reviews"])
                names = {o["id"]: o["name"] for o in self.query(["list", "--limit", "0"])}
                counts = Counter(REVIEW_TYPES.get(r["code"], r["code"]) for r in reviews)
                self.view = View(
                    "Reviews",
                    ("ITEM", "WHAT TO DO", "WHY"),
                    [
                        Row(
                            r["review_id"],
                            (
                                r.get("caption")
                                or names.get(r.get("object_id"), r.get("object_id", "")),
                                REVIEW_TYPES.get(r["code"], r["code"]),
                                plain_reason(r["detail"]),
                            ),
                            r,
                        )
                        for r in reviews
                    ],
                    " · ".join(f"{count} {name}" for name, count in counts.most_common())
                    or "Nothing waiting.",
                    "Nothing is waiting for a decision.",
                )
            elif page in ("Debug", "Artifacts"):
                runs = self.refresh_runs()
                if not self.run or self.run not in {r["name"] for r in runs}:
                    self.run = runs[0]["name"] if runs else None
                if not self.run and not (page == "Artifacts" and self.subject):
                    self.view = View(
                        PAGE_LABELS[page],
                        (),
                        [],
                        empty="No runs yet, so no files. Migrate a dashboard from the Workbooks tab first.",
                    )
                    return
                if page == "Artifacts":
                    subject = self.subject or self.run
                    data = self.query(["artifacts", subject])
                    self.view = View(
                        "Files / " + subject,
                        ("FILE", "SIZE"),
                        [
                            Row(
                                a["path"],
                                (a["path"], file_size(a["bytes"])),
                                a,
                                ["inspect", subject, a["path"]],
                            )
                            for a in data["artifacts"]
                            if not a["path"].startswith("debug/blobs/")
                        ],
                        "Files a run saved. Select one to read it | O: another run | D: raw",
                    )
                else:
                    data = self.query(["debug", self.run])
                    self.history = data["snapshots"]
                    self.view = View(
                        "Migration runs / " + self.run + " / Stages",
                        ("STAGE", "STATE", "BREAKPOINT"),
                        [
                            Row(
                                s["key"],
                                (
                                    s["title"],
                                    self.status_cell(s["status"]),
                                    "●" if s["key"] in data["breakpoints"] else "",
                                ),
                                s,
                            )
                            for s in data["stages"]
                        ],
                        "Next: "
                        + str(data["next_stage"] or "complete")
                        + " | "
                        + self.states.get(data["status"], data["status"])
                        + " | Snapshots: "
                        + str(len(self.history)),
                    )
                    self.debug_data = data
            elif page == "Settings":
                path = self.root / ".env"
                values = settings_file.read(path)
                rows = []
                for setting in settings_file.SETTINGS:
                    value = values.get(setting.key, "")
                    problem = settings_file.check(setting, value)
                    shown = (
                        ("•••••••• (set)" if value else "not set")
                        if setting.is_secret
                        else (value or "not set")
                    )
                    check = f"! {problem}" if problem else "✓ set" if value else "· empty"
                    if setting.choices and value:
                        shown = {"1": "1 Strategy account", "16": "16 LDAP"}.get(value, value)
                    group = SHORT_GROUPS.get(setting.group, setting.group)
                    rows.append(
                        Row(
                            setting.key,
                            (f"{group}: {settings_file.LABELS[setting.key]}", shown, check),
                            {"setting": setting.key, "check": check},
                        )
                    )
                self.view = View(
                    "Settings (.env)",
                    ("SETTING", "VALUE", "CHECK"),
                    rows,
                    "Enter changes a setting. The previous file is kept as .env.backup."
                    if path.exists()
                    else "No .env yet. Run ./init, or ./dev env, to create it first.",
                )
            elif page == "Tools":
                self.view = View(
                    "Checks",
                    ("CHECK", "RESULT", "DETAIL"),
                    [],
                    "Problems first, then each check. L also checks the connection to Strategy "
                    "(read-only).",
                )
                data = self.query(["doctor"])
                self.warnings = data.get("warnings", [])
                self.view.rows = [
                    Row(
                        "warning:" + w["key"],
                        (
                            w["problem"],
                            "✗ Stops runs" if w["severity"] == "blocking" else "! Limits work",
                            w["stops"],
                        ),
                        {
                            **w,
                            "check": "✗" if w["severity"] == "blocking" else "!",
                        },
                    )
                    for w in self.warnings
                ] + [
                    Row(
                        c["check"],
                        (
                            CHECK_NAMES.get(c["check"])
                            or settings_file.LABELS.get(c["check"], c["check"]),
                            "✓ OK" if c["available"] else "✗ Missing",
                            c["detail"],
                        ),
                        {**c, "check_mark": "✓" if c["available"] else "✗"},
                    )
                    for c in data["checks"]
                ]
            elif page == "Supported":
                rows = [
                    Row(
                        f"supported:{r['area']}:{r['key']}",
                        (f"{r['area_short']}: {r['name']}", r["status_short"], r["used_label"]),
                        {**r, "check": r["status_label"][:1]},
                    )
                    for r in self.query(["supported"])
                ]
                checked = sum(r.data["status"] == "checked" for r in rows)
                self.view = View(
                    "Supported so far",
                    ("RULE OR RECIPE", "STATUS", "IN YOUR WORK"),
                    rows,
                    f"{checked} of {len(rows)} checked in Strategy. Anything not listed goes "
                    "to review. IN YOUR WORK counts this project's checked models and dashboards.",
                )
            elif page == "Learn":
                self.view = View(
                    "Help",
                    ("TOPIC", "GROUP"),
                    help_rows(self.query(["glossary"]), self.developer_help),
                    "Start with the guides at the top. / searches every topic.",
                )
            rows = self.visible_rows()
            if old and any(r.key == old.key for r in rows):
                self.row = next(i for i, r in enumerate(rows) if r.key == old.key)
            elif self.page == "Debug":
                self.row = next(
                    (i for i, r in enumerate(rows) if r.data["status"] != "succeeded"), 0
                )
            self.row = min(self.row, max(0, len(rows) - 1))
            self.scroll = 0
            self._detail_key = None
            self.load_detail()
        except Exception as error:
            self.message = str(error)
            # Missing optional tools should not replace an entire workspace with a form.
            if self.page != "Tools":
                self.view = View(self.page, (), [], empty=str(error))

    def reload_inventory(self):
        scope = self.inventory_scope
        kind = "worksheet" if len(scope) == 2 else "dashboard" if scope else self.kind
        args = ["list", "--limit", "0"] + (["--kind", kind] if kind else [])
        if len(scope) == 2:
            dashboard = self.query(["show", scope[-1][0]])
            objects = [
                {"kind": "worksheet", **item} for item in dashboard.get("worksheet_migrations", [])
            ]
        else:
            objects = self.query(args)
            if scope:
                objects = [obj for obj in objects if obj.get("parent") == scope[-1][0]]
        statuses = self.dashboard_statuses() if kind in ("dashboard", None, "") else {}
        objects = self.with_status(objects, statuses)
        if len(scope) == 2:
            objects = self.with_chart_status(scope[-1][0], objects)
        workbooks = {}
        if kind == "dashboard" and not scope:
            workbooks = {
                w["id"]: w["name"]
                for w in self.query(["list", "--kind", "workbook", "--limit", "0"])
            }
        objects = [obj for obj in objects if self.matches_filter(obj)]
        shown_filter = (
            STATUSES[self.state_filter[6:]].label
            if self.state_filter.startswith("plain:")
            else self.state_label(self.state_filter)
            if self.state_filter
            else None
        )
        title = " / ".join(
            [
                "Workbooks",
                *(name for _, name in scope),
                *(
                    ()
                    if kind == "workbook" and not scope
                    else (
                        {"dashboard": "Dashboards", "worksheet": "Charts"}.get(
                            kind, kind or "All objects"
                        ),
                    )
                ),
                *((shown_filter,) if shown_filter else ()),
            ]
        )
        hint = (
            "Enter: details | W: migrate only this chart | Esc: back"
            if len(scope) == 2
            else (
                "Enter: its charts | W: preview and migrate | Esc: back"
                if scope or kind == "dashboard"
                else "Enter: its dashboards | W: migrate | M: Mosaic models | I: import its data"
            )
        )
        kinds = {"workbook": "Workbook", "dashboard": "Dashboard", "worksheet": "Chart"}
        self.view = View(
            title,
            ("NAME", "WORKBOOK" if workbooks else "KIND", "STATUS"),
            [
                Row(
                    obj["id"],
                    (
                        obj["name"],
                        workbooks.get(obj.get("parent"), "")
                        if workbooks
                        else kinds.get(obj["kind"], obj["kind"].replace("_", " ")),
                        f"{STATUSES[obj['plain']].mark} {STATUSES[obj['plain']].label}",
                    ),
                    obj,
                    ["show", obj["id"]],
                )
                for obj in objects
            ],
            hint + " | T: filter by status | R: refresh",
            "Nothing matches here. T changes the status filter; R refreshes the list.",
        )

    def load_detail(self):
        item = self.selected()
        key = (self.page, self.run, item.key if item else None, self.replay_snapshot)
        if key == self._detail_key:
            return
        self._detail_key = key
        self.scroll = 0
        self.progress = None
        if item is None:
            self.detail = {"note": self.view.empty}
            return
        try:
            if self.page == "Debug":
                context = self.debug_data.get("context", {})
                self.detail = {
                    "stage": item.data,
                    "run_context": context,
                    "targets": self.debug_data.get("target"),
                    "saved_boundaries": [s for s in self.history if s["stage"] == item.key],
                    "note": "S steps the next pending stage. B toggles a breakpoint on this stage. H browses saved history.",
                }
            elif item.inspect_args:
                data = self.query(item.inspect_args)
                if self.page in ("Overview", "Pipeline"):
                    self.detail = {
                        k: data[k]
                        for k in (
                            "name",
                            "status",
                            "error",
                            "target_lifecycle",
                            "target",
                            "stages",
                            "source",
                            "route",
                        )
                        if k in data
                    }
                elif self.page == "Inventory":
                    self.detail = {**data, **item.data}
                    self.progress = self.inventory_progress(item)
                else:
                    self.detail = data
            else:
                self.detail = item.data
        except Exception as error:
            self.detail = {"message": str(error)}

    def inventory_progress(self, item):
        """The step checklist for a dashboard, or for the dashboard a chart belongs to."""
        kind = item.data.get("kind")
        if kind == "workbook":
            try:
                dashboards = self.query(["list", "--kind", "dashboard", "--limit", "0"])
            except Exception as error:
                return {"error": str(error)}
            dashboards = [d for d in dashboards if d.get("parent") == item.key]
            return {"workbook_dashboards": self.with_status(dashboards, self.dashboard_statuses())}
        if kind == "dashboard":
            dashboard = item.key
        elif kind == "worksheet" and len(self.inventory_scope) == 2:
            dashboard = self.inventory_scope[-1][0]
        else:
            return None
        try:
            return self.query(["progress", dashboard])
        except Exception as error:
            return {"error": str(error)}

    def refresh_warnings(self, force=False):
        """Missing settings or setup that would stop or limit work, for the banner."""
        now = time.monotonic()
        if not force and self._warnings_at is not None and now - self._warnings_at < 20:
            return
        self._warnings_at = now
        try:
            data = self.query(["doctor"])
        except Exception:
            return
        self.warnings = data.get("warnings", []) if isinstance(data, dict) else []

    def navigate(self, page, nested=False, inventory_scope=()):
        if nested:
            self.back_stack.append(
                (self.page, self.row, self.search, self.inventory_scope, self.state_filter)
            )
        else:
            self.back_stack = []
            self.developer_help = False
            self.refresh_warnings(force=page == "Tools")
            if page == "Inventory":
                self.kind = "workbook"
        self.inventory_scope = inventory_scope
        self.state_filter = ""
        self.page = page
        self.row = 0
        self.search = ""
        self.replay_snapshot = None
        self.reload()

    def open_status(self, key):
        """List every dashboard with one plain status; Esc returns to the Overview."""
        self.back_stack.append(
            (self.page, self.row, self.search, self.inventory_scope, self.state_filter)
        )
        self.page, self.row, self.search, self.inventory_scope = "Inventory", 0, "", ()
        self.kind, self.state_filter = "dashboard", "plain:" + key
        self.replay_snapshot = None
        self.reload()

    def drill_inventory(self, item):
        kind = item.data["kind"]
        if kind == "workbook":
            self.navigate(
                "Inventory", nested=True, inventory_scope=((item.key, item.data["name"]),)
            )
        elif kind == "dashboard":
            scope = self.inventory_scope
            if not scope:
                parent = item.data.get("parent")
                if not parent:
                    return False
                workbook = self.query(["show", parent])
                scope = ((parent, workbook["name"]),)
            self.navigate(
                "Inventory", nested=True, inventory_scope=(*scope, (item.key, item.data["name"]))
            )
        else:
            return False
        return True

    def go_back(self):
        if not self.back_stack:
            return False
        page, row, search, self.inventory_scope, self.state_filter = self.back_stack.pop()
        self.page = page
        self.search = search
        self.row = row
        self.reload()
        self.row = min(row, max(0, len(self.visible_rows()) - 1))
        self.load_detail()
        return True

    def nav_page(self):
        if self.page == "Debug":
            return "Pipeline"
        if self.page in NAV_PAGES:
            return self.page
        return next(
            (entry[0] for entry in reversed(self.back_stack) if entry[0] in NAV_PAGES), "Overview"
        )

    def plain_detail(self, item):
        """Details in plain words for the main tabs, or None to describe the record."""
        data = item.data if isinstance(item.data, dict) else {}
        if self.page == "Overview" and "plain" in data:
            key, items = data["plain"], data["dashboards"]
            status = STATUSES[key]
            lines = [
                f"{status.mark} {status.label}: {len(items)} dashboards",
                "",
                STATUS_EXPLAINED[key],
            ]
            reasons = Counter(
                plain_reason(d.get("reason"))
                if plain_status(d.get("state")).key == "attention"
                else "Some items need a person (marked ✗)."
                for d in items
                if d.get("reason") or plain_status(d.get("state")).key != "attention"
            ).most_common(5)
            if key == "attention" and reasons:
                lines += ["", "MOST COMMON REASONS"]
                lines += [f"! {count}× {reason}" for reason, count in reasons]
            if items:
                lines += ["", "DASHBOARDS"]
                lines += [f"{status.mark} {d['name']}" for d in items[:15]]
                if len(items) > 15:
                    lines.append(f"  and {len(items) - 15} more")
            lines += ["", "Enter: list these dashboards"]
            return "\n".join(lines)
        if self.page == "Pipeline" and isinstance(self.detail, dict):
            detail = self.detail
            stages = {
                s.get("key"): s.get("status")
                for s in detail.get("stages", [])
                if isinstance(s, dict)
            }
            lines = [str(item.cells[0]), self.status_cell(detail.get("status")), ""]
            if detail.get("status") == "needs_review":
                lines += [
                    "The plan was refused before anything ran:",
                    plain_reason(detail.get("error")) or "See its files.",
                    "",
                    "Enter: open its files | D: raw record",
                ]
                return "\n".join(lines)
            lines.append("STEPS")
            for step in steps_from_stages(stages, PIPELINE_STAGES, read_done=False):
                note = f"  ({step['note']})" if step["note"] else ""
                lines.append(f"{step['mark']} {step['number']}  {step['label']}{note}")
            if detail.get("error"):
                lines += ["", "WHAT IS HOLDING IT UP", plain_reason(str(detail["error"]))]
            lines += ["", "Enter: the run's steps | G: run or resume | E: files | D: raw record"]
            return "\n".join(lines)
        if self.page == "Inventory" and self.progress is not None:
            progress, kind = self.progress, data.get("kind")
            problem = (
                [f"Could not work out its progress: {progress['error']}"]
                if "error" in progress
                else []
            )
            if "workbook_dashboards" in progress:
                dashboards = progress["workbook_dashboards"]
                lines = [
                    str(item.cells[0]),
                    f"File {data.get('path', 'not recorded')}",
                    "",
                    f"DASHBOARDS ({len(dashboards)})",
                ]
                for dashboard in dashboards:
                    status = STATUSES[dashboard["plain"]]
                    lines.append(f"{status.mark} {dashboard['name']}: {status.label}")
                lines += [
                    "",
                    "Enter: its dashboards | W: migrate the whole workbook | M: Mosaic models "
                    "| D: raw",
                ]
                return "\n".join(lines)
            if kind == "dashboard":
                body = render_lines(progress) if not problem else [str(item.cells[0]), *problem]
                return "\n".join(
                    [*body, "", "W: preview and migrate | Enter: its charts | D: raw record"]
                )
            if kind == "worksheet":
                status = STATUSES[data.get("plain") or plain_status(data.get("state")).key]
                lines = [str(item.cells[0]), f"{status.mark} {status.label}", *problem]
                if plain_status(data.get("state")).key == "attention" and data.get("reason"):
                    lines.append(plain_reason(data["reason"]))
                if progress.get("readiness"):
                    lines += ["", *readiness_lines(progress["readiness"], worksheet=data["name"])]
                lines += ["", "W: migrate only this chart | D: raw record"]
                return "\n".join(lines)
        if self.page == "Reviews" and data.get("review_id"):
            lines = [
                str(item.cells[0]),
                REVIEW_TYPES.get(data["code"], data["code"]),
                "",
                plain_reason(data["detail"]),
                "",
                "Decisions so far: "
                + (str(len(data["decisions"])) if data.get("decisions") else "none"),
                "",
                "T: a decision form to fill in | A: record a filled-in decision",
                "",
                "TECHNICAL DETAILS",
                f"  Code {data['code']}",
                f"  Review {data['review_id']}",
                f"  Object {data.get('object_id')}",
            ]
            if data["detail"] != plain_reason(data["detail"]):
                lines.append(f"  Recorded reason: {data['detail']}")
            return "\n".join(lines)
        if self.page == "Tools" and "severity" in data:
            stops = data["severity"] == "blocking"
            return "\n".join(
                [
                    ("✗ " if stops else "! ") + data["problem"],
                    "",
                    "WHAT IT AFFECTS",
                    data["stops"],
                    "",
                    "HOW TO FIX IT",
                    data["fix"],
                    "",
                    "Runs that write to Strategy will fail until this is fixed."
                    if stops
                    else "Other work carries on; this part is unavailable or unchecked.",
                ]
            )
        if self.page == "Tools" and "check_mark" in data:
            return "\n".join(
                [
                    f"{data['check_mark']} {item.cells[0]}",
                    "",
                    str(data.get("detail") or ""),
                ]
            )
        if self.page == "Supported" and "tableau" in data:
            from stc_migration.interfaces.supported import detail_lines

            return "\n".join(detail_lines(data))
        if self.page == "Learn" and data.get("text"):
            return "\n".join([data["title"], "", data["text"]])
        if self.page == "Settings" and data.get("setting"):
            key = data["setting"]
            setting = settings_file.BY_KEY[key]
            value = settings_file.read(self.root / ".env").get(key, "")
            shown = ("set (hidden)" if value else "not set") if setting.is_secret else value
            lines = [
                settings_file.LABELS[key],
                f"{settings_file.GROUPS[setting.group][0]} · {key}",
                "",
                setting.help,
                "",
                "Current value: " + (shown or "not set"),
            ]
            if data["check"].startswith("!"):
                lines += ["", data["check"]]
            if key in os.environ:
                lines += ["", f"! An exported {key} overrides this file in this terminal."]
            if setting.group in settings_file.READ_ONLY_GROUPS:
                lines += [
                    "",
                    "Read-only here: the warehouse was created with these values. Change them "
                    "with ./dev env --review, which explains how to rebuild it.",
                ]
            else:
                lines += ["", "Enter: change it. Runs use the new value from their next start."]
            return "\n".join(lines)
        return None

    def readable_detail(self):
        item = self.selected()
        if not item:
            return self.view.empty
        if self.page == "Artifacts" and isinstance(self.detail, str):
            return self.detail
        plain = self.plain_detail(item)
        if plain is not None:
            return plain
        lines = [str(item.cells[0]), ""]
        if self.page == "Debug":
            lines += [
                "Status: " + self.status_cell(item.data.get("status")),
                "Next step to run: " + str(self.debug_data.get("next_stage") or "none, all done"),
                "S runs the next step. Esc goes back to the runs.",
                "",
            ]
        elif (
            self.page == "Inventory" and isinstance(self.detail, dict) and self.detail.get("reason")
        ):
            lines.extend([self.state_label(item.data["state"]), self.detail["reason"], ""])
            models = self.detail.get("last_attempt", {}).get("semantic_evidence", [])
            for model in models:
                verified = model["warehouse_verified"]
                lines.append(
                    f"{model['table']}: {len(verified)} metrics verified against PostgreSQL"
                )
                if verified:
                    lines.append(", ".join(verified))
                for exception in model["exceptions"]:
                    lines.append(f"{exception['name']}: {exception['reason']}")
                lines.append("")

        def describe(value, depth=0):
            indent = "  " * depth
            if isinstance(value, dict):
                for key, child in value.items():
                    label = str(key).replace("_", " ").capitalize()
                    if isinstance(child, (dict, list)):
                        lines.append(indent + label + ":")
                        describe(child, depth + 1)
                    else:
                        text = (
                            self.state_label(child)
                            if key in ("state", "status")
                            else str(child if child is not None else "Not recorded")
                        )
                        lines.append(indent + label + ": " + text)
            elif isinstance(value, list):
                if not value:
                    lines.append(indent + "None recorded")
                for child in value:
                    lines.append(indent + "—")
                    describe(child, depth + 1)
            else:
                lines.append(indent + str(value))

        describe(self.detail)
        lines.extend(["", "D: view raw data"])
        return "\n".join(lines)

    def start(self, argv):
        if self.job and self.job.code is None:
            self.message = (
                "An operation is already running. P requests a boundary pause; X interrupts it."
            )
            return
        self.job = CommandJob(self.root, argv)
        self.message = "Operation running. You can browse while it executes."

    def poll(self):
        if self.job and self.job.code is None:
            if self.job.poll() is not None:
                self.message = result_message(self.job.argv, self.job.code, self.job.result)
                self.refresh_warnings(force=True)
                if (
                    self.job.code == 0
                    and isinstance(self.job.result, dict)
                    and self.job.result.get("name")
                ):
                    self.run = self.job.result["name"]
                    self.subject = None
                self.reload()
                if self.job.result is not None:
                    self.last_result = self.job.result

    def move_row(self, delta):
        self.row = (self.row + delta) % max(1, len(self.visible_rows()))
        self.load_detail()

    def debug_action(self, action, stage=None, allow_writes=False):
        if not self.run:
            self.message = "Select or plan a run first."
            return
        args = ["debug", self.run, action]
        if stage:
            args += ["--stage", stage]
        if allow_writes:
            args += ["--allow-writes"]
        self.start(args)

    def toggle_breakpoint(self):
        item = self.selected()
        if not item or item.key == "extract":
            self.message = "Extraction is part of offline planning; fork to repeat it."
            return
        points = list(self.debug_data["breakpoints"])
        if item.key in points:
            points.remove(item.key)
        else:
            points.append(item.key)
        self.query(["debug", self.run, "breakpoints", "--breakpoints", ",".join(points)])
        self.reload()
        self.message = "Breakpoints updated."


def file_size(size):
    """1234567 -> '1.2 MB'."""
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1000


def help_rows(glossary, developers=False):
    """Guides first, then the words a user meets, then (on request) developer reference."""
    from stc_migration.interfaces.help_topics import GUIDES, USER_TERMS

    rows = [
        Row(key, (title, "Start here"), {"title": title, "text": text})
        for key, title, text in GUIDES
    ]
    terms = {d["key"]: d for d in glossary if d["section"] == "terms"}
    for key in sorted(USER_TERMS, key=lambda k: terms[k]["title"].lower() if k in terms else k):
        if key in terms:
            d = terms[key]
            rows.append(
                Row(
                    d["key"], (d["title"], "Words"), {"title": d["title"], "text": d["description"]}
                )
            )
    reference = [d for d in glossary if not (d["section"] == "terms" and d["key"] in USER_TERMS)]
    if not developers:
        rows.append(
            Row(
                "help:developers",
                (f"More: {len(reference)} topics for developers", "Enter shows them"),
                {
                    "title": "Topics for developers",
                    "text": "Internal terms (plans, journals, fingerprints) and every state "
                    "code the tool records, with the plain status each is shown as. "
                    "Press Enter to list them.",
                },
            )
        )
        return rows
    for d in sorted(reference, key=lambda d: (d["section"] != "terms", d["title"].lower())):
        text = d["description"]
        title = d["title"]
        if d["section"] == "states":
            status = plain_status(d["key"])
            title = "State: " + d["key"]
            text += f"\n\nShown on screen as: {status.mark} {status.label}"
        rows.append(Row(d["key"], (title, "For developers"), {"title": title, "text": text}))
    return rows


def result_message(argv, code, result):
    """One plain sentence about what a finished operation did."""
    from stc_migration.domain.progress import BY_KEY, ZONED_STAGES

    result = result if isinstance(result, dict) else {}
    command = next((a for a in argv if not a.startswith("-")), "")
    status = result.get("status")
    if command == "run-workbook" and "dashboards" in result:
        counts = Counter(plain_status(row.get("status")).key for row in result["dashboards"])
        parts = [f"{counts[k]} {STATUSES[k].label.lower()}" for k in STATUS_ORDER if counts[k]]
        return (
            f"Workbook finished: {', '.join(parts) or 'no dashboards'}. "
            "Select a dashboard on the Workbooks tab to see its steps."
        )
    if command == "run-zoned" and status:
        name = result.get("dashboard") or result.get("name", "The dashboard")
        if status == "succeeded":
            return f"Done: {name} is saved in Strategy and its numbers match the database."
        step = next(iter(ZONED_STAGES.get(result.get("current_step") or "", ())), None)
        where = f" at step {BY_KEY[step].label.lower()}" if step else ""
        return f"{name} stopped{where}: {plain_reason(result.get('reason')) or status}"
    if code == 0:
        if status:
            detail = plain_reason(result.get("message") or result.get("reason")) or ""
            return f"Finished: {plain_status(status).label}. {detail}".strip()
        return result.get("message") or "Finished. F3 shows what it printed."
    reason = result.get("message") or result.get("reason") or result.get("error")
    return (plain_reason(reason) if reason else "It stopped.") + " F3 shows what it printed."


def lines_for(value, width):
    """Wrap details without losing JSON indentation or long identifiers."""
    import textwrap

    text = (
        value
        if isinstance(value, str)
        else json.dumps(value, indent=2, ensure_ascii=False, default=str)
    )
    lines = []
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip())
        # Marked, numbered and indented lines hang under their first word; prose does not.
        hanging = indent or re.match(r"(\S \S|\d+\.? )", line.lstrip()[:3])
        prefix = " " * min(indent + 2, max(0, width // 3)) if hanging else ""
        wrapped = textwrap.wrap(
            line,
            max(8, width),
            replace_whitespace=False,
            drop_whitespace=False,
            subsequent_indent=prefix,
        )
        lines.extend(
            [wrapped[0].rstrip(), *(prefix + w[len(prefix) :].strip() for w in wrapped[1:])]
            if wrapped
            else [""]
        )
    return lines


def choose_item(screen, terminal, title, items, label):
    selected = 0
    while True:
        h, w = screen.getmaxyx()
        screen.erase()
        put(screen, 1, 2, title, terminal.A_BOLD)
        size = max(1, h - 6)
        top = max(0, selected - size + 1)
        for index, item in enumerate(items[top : top + size], top):
            put(
                screen,
                3 + index - top,
                2,
                label(item),
                terminal.A_REVERSE if index == selected else 0,
            )
        put(screen, h - 2, 2, "↑/↓ choose   Enter select   Esc back")
        screen.refresh()
        key = read_key(screen, terminal)
        if key == 27:
            return None
        if key == terminal.KEY_UP:
            selected = (selected - 1) % max(1, len(items))
        elif key == terminal.KEY_DOWN:
            selected = (selected + 1) % max(1, len(items))
        elif key in (10, 13, terminal.KEY_ENTER) and items:
            return items[selected]


def document(screen, terminal, title, value, *, execute=False):
    """Scrollable, searchable inspector with the exact JSON paths visible."""
    scroll = 0
    search = ""
    while True:
        h, w = screen.getmaxyx()
        screen.erase()
        lines = lines_for(value, w - 5)
        size = max(1, h - 6)
        scroll = min(scroll, max(0, len(lines) - size))
        put(screen, 1, 2, title, terminal.A_BOLD)
        for i, line in enumerate(lines[scroll : scroll + size]):
            put(
                screen,
                3 + i,
                2,
                line,
                terminal.A_REVERSE if search and search.casefold() in line.casefold() else 0,
            )
        footer = "   Enter: start   Esc: back" if execute else "   Esc: back"
        put(
            screen,
            h - 2,
            2,
            f"{scroll + 1}–{min(len(lines), scroll + size)} / {len(lines)}   ↑/↓ PgUp/PgDn Home/End   / search"
            + footer,
        )
        screen.refresh()
        key = read_key(screen, terminal)
        if key in (27, ord("q")):
            return False
        if execute and key in (10, 13, terminal.KEY_ENTER):
            return True
        if key == terminal.KEY_UP:
            scroll = max(0, scroll - 1)
        elif key == terminal.KEY_DOWN:
            scroll += 1
        elif key == terminal.KEY_PPAGE:
            scroll = max(0, scroll - size)
        elif key == terminal.KEY_NPAGE:
            scroll += size
        elif key == terminal.KEY_HOME:
            scroll = 0
        elif key == terminal.KEY_END:
            scroll = max(0, len(lines) - size)
        elif key == ord("/"):
            query = edit_text(screen, terminal, "Search within this document", search)
            if query is not None:
                search = query
                hit = next(
                    (i for i, line in enumerate(lines) if query.casefold() in line.casefold()), 0
                )
                scroll = hit
        elif key == ord("n") and search:
            hit = next(
                (
                    i
                    for i in range(scroll + 1, len(lines))
                    if search.casefold() in lines[i].casefold()
                ),
                None,
            )
            if hit is not None:
                scroll = hit


def confirm(screen, terminal, title, message, enter="start it"):
    screen.erase()
    put(screen, 2, 3, title, terminal.A_BOLD)
    for i, line in enumerate(lines_for(message, screen.getmaxyx()[1] - 8)):
        put(screen, 4 + i, 3, line)
    put(screen, screen.getmaxyx()[0] - 3, 3, f"Enter: {enter}   Esc: cancel")
    screen.refresh()
    while True:
        key = read_key(screen, terminal)
        if key in (10, 13, terminal.KEY_ENTER):
            return True
        if key == 27:
            return False


def zoned_plan_text(plan):
    """The migration plan in plain words, organised by the fixed migration steps.

    IDs, positions and bindings are kept at the end for developers.
    """
    from stc_migration.adapters.translation.zoned_dashboard import CHART_NAMES
    from stc_migration.domain.progress import STEPS, ZONED_STAGES

    qualification = plan.get("qualification")
    target = plan.get("worksheet") or plan["dashboard"]
    objects = plan.get("objects", {})
    create, reuse = objects.get("create", {}), objects.get("reuse", {})
    items = [f"Migrate {target} to Strategy", ""]
    if qualification:
        items.append(f"! Needs a one-time check before it can run. {plan['reason']}")
    else:
        items.append("Nothing is written to Strategy until you press Enter.")
    items += ["", f"Run name  {plan['name']}", f"Workbook  {plan['source']}"]
    if plan.get("estimated_seconds"):
        items.append(f"Takes     about {max(1, round(plan['estimated_seconds'] / 60))} min")
    if plan.get("worksheet"):
        items.append(
            f"Scope     one chart from {plan['dashboard']}, without the dashboard's filters"
        )

    if qualification:
        items += ["", "NEEDS A ONE-TIME CHECK"]
        for parameter in qualification["parameters"]:
            values = ", ".join(map(str, parameter["values"]))
            items.append(
                f"! Selector {parameter['name']}: choices {values}, starts at {parameter['default']}"
            )
        for metric in qualification["metrics"]:
            items.append(f"! New metric {metric['name']}")
            items.append(f"    Tableau formula: {metric['source_formula']}")
        for sheet in qualification["timestamp_month_axes"]:
            items.append(f"! Months taken from a date-and-time field on {sheet}")
        items.append(
            "A developer runs the check (docs/operations.md), then the plan can be made again."
        )
    else:
        planned = {stage.get("key"): stage for stage in plan.get("steps", [])}
        texts = []
        if create.get("text_boxes"):
            texts.append(f"{len(create['text_boxes'])} titles and text boxes")
        if plan["actions"]:
            texts.append(f"{len(plan['actions'])} chart filter")
        texts.append("number formats and colours")
        model = reuse.get("mosaic_model_name") or plan["model_id"]
        filters = " and the chart filter" if plan["actions"] else ""
        details = {
            "read": "Done while making this preview.",
            "data": f"Use the existing Mosaic model {model}"
            + (f" and its {len(reuse['metrics'])} metrics" if reuse.get("metrics") else "")
            + ". Nothing new is created in the model.",
            "create": "Create the private dashboard "
            f'"{plan.get("target_name", target)}" in My Dashboards.',
            "charts": f"Draw {len(plan['charts'])} chart(s) at their Tableau positions.",
            "finish": "Add " + ", ".join(texts) + ".",
            "numbers": "Compare every chart with the warehouse database"
            + (", for each filter selection too." if plan["actions"] else "."),
            "saved": f"Reopen the dashboard and check chart types, layout{filters}.",
        }
        items += ["", "WHAT WILL HAPPEN"]
        for number, step in enumerate(STEPS, 1):
            stages = [key for key, steps in ZONED_STAGES.items() if step.key in steps]
            used = [key for key in stages if key in planned]
            if step.key != "read" and not used:
                items.append(f"– {number}  {step.label}  (not part of this run)")
                continue
            seconds = sum(planned[key].get("estimated_seconds", 0) for key in used)
            timing = f"  about {seconds} s" if seconds else ""
            items.append(f"{number}  {step.label}{timing}")
            items.append(f"   {details[step.key]}")

    items += ["", f"CHARTS ({len(plan['charts'])})"]
    for chart in plan["charts"]:
        kind = CHART_NAMES.get(chart["visualization"], chart["visualization"].replace("_", " "))
        attribute = chart.get("attribute") or {}
        by = (
            " by month"
            if chart.get("grain") == "month"
            else f" by {attribute.get('name') or attribute.get('column')}"
            if attribute
            else ""
        )
        items.append(f"✓ {chart['title']}: {kind} of {chart['metric_name']}{by}")
    for action in plan["actions"]:
        others = len(action["targets"])
        items += [
            "",
            "CHART FILTER",
            f"Clicking {action['source_worksheet']} filters the other {others} chart(s). "
            "Clearing the selection shows everything again.",
        ]
        if (member := action.get("initial_member")) is not None:
            items.append(f"Opens with {member} selected, as saved in Tableau.")
    if objects.get("checks"):
        items += ["", "CHECKS AFTER SAVING", *("  " + check for check in objects["checks"])]

    size = plan["canvas"]
    items += [
        "",
        "TECHNICAL DETAILS (for developers)",
        f"  Mosaic model ID {plan['model_id']}",
        f"  Warehouse table {plan['table']}",
        f"  Tableau canvas {size['width']} × {size['height']}",
    ]
    if objects:
        items += [
            f"  Mosaic logical table {reuse.get('logical_table_id')}",
            f"  Blank dashboard template {reuse.get('dashboard_template_id') or 'not set'}",
            *(f"  Attribute {a['name']} [{a['id']}]" for a in reuse.get("attributes", [])),
            *(
                f"  Metric {m['name']} [{m['id']}]  {m['tableau_formula']}"
                for m in reuse.get("metrics", [])
            ),
            *(
                f"  Dashboard-only attribute {obj['name']} from {obj['source']}"
                for obj in create.get("derived_attributes", [])
            ),
            *(f"  Text: {value}" for value in create.get("text_boxes", [])),
        ]
    for chart in plan["charts"]:
        zone = chart["source_zone"]
        position = " ".join(f"{c} {zone[c] / 1000:g}%" for c in ("x", "y", "w", "h"))
        style = ", ".join(v for v in (chart.get("color"), chart.get("number_format")) if v)
        items.append(f"  {chart['title']}: {position}" + (f" | {style}" if style else ""))
    return "\n".join(items)


def edit_setting(screen, terminal, app, key):
    """Change one setting in .env after checking it; the previous file is kept."""
    setting = settings_file.BY_KEY[key]
    label = settings_file.LABELS[key]
    if setting.group in settings_file.READ_ONLY_GROUPS:
        app.message = "Warehouse settings are changed with ./dev env --review."
        return
    if app.job and app.job.code is None:
        app.message = "Wait for the running operation to finish: its next step reads the settings."
        return
    path = app.root / ".env"
    current = settings_file.read(path).get(key, "")
    screen.timeout(-1)
    try:
        if setting.choices:
            names = {"1": "1: Strategy account", "16": "16: LDAP"}
            value = choose_item(
                screen, terminal, label, list(setting.choices), lambda c: names.get(c, c)
            )
        elif setting.is_secret:
            value = edit_text(
                screen,
                terminal,
                f"{label} (leave empty to keep the current one)",
                "",
                True,
                setting.help,
            )
            value = value or None
        else:
            value = edit_text(
                screen, terminal, f"{label} (empty clears it)", current, note=setting.help
            )
    finally:
        screen.timeout(150)
    if value is None or value == current:
        app.message = f"{label} unchanged."
        return
    problem = settings_file.update(path, key, value)
    app.message = (
        f"{label} not saved: {problem}."
        if problem
        else f"Saved {label}. The previous file is kept as .env.backup."
    )
    app.refresh_warnings(force=True)
    app.reload()


def prepare_selected_dashboard(screen, terminal, app, item, *, worksheet=False):
    dashboard = app.query(["show", app.inventory_scope[-1][0]]) if worksheet else item.data
    workbook = app.query(["show", dashboard["parent"]])
    options = ["--worksheet", item.data["name"]] if worksheet else []
    slug = re.sub(r"[^a-z0-9]+", "-", item.data["name"].casefold()).strip("-")[:43] or "dashboard"
    screen.timeout(-1)
    try:
        name = edit_text(
            screen,
            terminal,
            "Name for this run (letters, digits and dashes)",
            slug + "-" + time.strftime("%m%d-%H%M%S"),
        )
        if not name:
            return
        plan = app.query(
            [
                "plan-zoned",
                "--source",
                workbook["path"],
                "--dashboard",
                dashboard["name"],
                "--name",
                name,
                *options,
            ]
        )
        ready = plan.get("status") != "needs_review"
        confirmed = document(
            screen,
            terminal,
            "Migration plan / " + (plan.get("worksheet") or plan["dashboard"]),
            zoned_plan_text(plan),
            execute=ready,
        )
        if not ready:
            app.message = plain_reason(plan["reason"])
        elif confirmed:
            app.start(["run-zoned", name])
        else:
            app.message = f"Plan saved as {name}. Nothing was written to Strategy."
    except ValueError as error:
        app.message = plain_reason(str(error))
    finally:
        screen.timeout(150)


def uploading(argv):
    """Whether a models command line uploads the extract rather than build Mosaic models."""
    return any(
        a == "--serve-mode=upload" or (a == "--serve-mode" and b == "upload")
        for a, b in zip(argv, [*argv[1:], None])
    )


def models_apply_text(app, argv):
    """Where models --apply writes, and what it creates there."""
    from urllib.parse import urlparse

    from stc_migration.adapters.strategy.settings import credentials
    from stc_migration.interfaces import mosaic_models, uploaded_models

    try:
        settings = credentials(app.root)
    except OSError as error:
        settings = {"STRATEGY_LIBRARY_URL": str(error)}
    url = settings.get("STRATEGY_LIBRARY_URL") or ""
    upload = uploading(argv)
    preview_lines = (uploaded_models if upload else mosaic_models).preview_lines
    lines = (
        [
            "Enter, then typing create, uploads the workbook's extract tables to Strategy",
            "and checks their totals against the extract. No warehouse is used.",
            "",
            f"Strategy host        {urlparse(url).hostname or url or 'not set'}",
            f"Strategy project     {settings.get('STRATEGY_PROJECT_ID') or 'not set'}",
            "",
        ]
        if upload
        else [
            "Enter, then typing create, creates and publishes these Mosaic models and checks",
            "their numbers against the warehouse.",
            "",
            f"Strategy host        {urlparse(url).hostname or url or 'not set'}",
            f"Strategy project     {settings.get('STRATEGY_PROJECT_ID') or 'not set'}",
            f"Warehouse datasource {settings.get('STRATEGY_WAREHOUSE_DATASOURCE_ID') or 'not set'}",
            "",
        ]
    )
    try:
        result = app.query(argv)
        if "tables" not in result:
            raise ValueError(result.get("message") or "No preview.")
        lines += preview_lines(result, apply=True)
    except Exception as error:
        lines.append(f"The preview failed: {error}")
    return "\n".join(lines)


def workbook_run_text(root, values, command):
    """Say where a workbook run writes and which dashboards it will try."""
    from urllib.parse import urlparse

    from stc_migration.adapters.strategy.settings import credentials
    from stc_migration.adapters.tableau.workbook_xml import parse_workbook

    try:
        settings = credentials(root)
    except OSError as error:
        settings = {"error": str(error)}
    url = settings.get("STRATEGY_LIBRARY_URL") or ""
    lines = [
        "Enter, then typing the run name, creates a private Strategy dashboard for each",
        "eligible dashboard below. Dashboards that need another recipe are reported for review.",
        "",
        f"Strategy host     {urlparse(url).hostname or url or 'not set'}",
        f"Strategy project  {settings.get('STRATEGY_PROJECT_ID') or 'not set'}",
        f"Run name          {values.get('name') or 'not set'}",
        f"Workbook          {values.get('source') or 'not set'}",
    ]
    if settings.get("error"):
        lines.append(f"Settings          {settings['error']}")
    try:
        dashboards = parse_workbook(Path(root) / values["source"])["dashboards"]
    except (OSError, KeyError, TypeError, ValueError, SyntaxError) as error:
        lines += ["", f"Could not list the workbook's dashboards: {error}"]
    else:
        lines += ["", f"Dashboards in the workbook ({len(dashboards)})"]
        lines += [f"  {item['name']}" for item in dashboards]
    return "\n".join([*lines, "", "Command", "  " + command])


def action_form(screen, terminal, app, command, advanced=False):
    action = next(a for a in app.actions if a.command == command)
    saved = app.forms.setdefault(command, action.defaults())
    if app.run:
        for key in ("run", "subject"):
            if key in saved:
                saved[key] = app.run
    # Only explicit input/advanced operations use forms. Domain lists never do.
    screen.timeout(-1)
    argv = form(screen, terminal, action, app.parser, {"color": "never"}, saved, advanced=advanced)
    screen.timeout(150)
    if argv is not None:
        if command == "run-zoned":
            name = saved["run"]
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
                app.message = "Enter a saved native dashboard run name."
                return
            try:
                plan = json.loads(
                    (app.root / "outputs/zoned_runs" / name / "plan.json").read_text()
                )
            except FileNotFoundError:
                app.message = "No saved native dashboard plan exists for that name."
                return
            screen.timeout(-1)
            confirmed = document(
                screen,
                terminal,
                "Migration plan / " + plan["dashboard"],
                zoned_plan_text(plan),
                execute=True,
            )
            screen.timeout(150)
            if not confirmed:
                return
        elif command == "models" and "--apply" in argv:
            # Creating models writes to Strategy: show what and where, then ask for a word.
            screen.timeout(-1)
            confirmed = document(
                screen,
                terminal,
                "Upload the extract" if uploading(argv) else "Create Mosaic models",
                models_apply_text(app, [a for a in argv if a != "--apply"]),
                execute=True,
            )
            if confirmed:
                typed = edit_text(screen, terminal, "Type create to start writing to Strategy", "")
                confirmed = typed == "create"
                if typed and not confirmed:
                    app.message = "Nothing was created."
            screen.timeout(150)
            if not confirmed:
                return
        elif command == "run-workbook":
            # One confirmation can create many dashboards, so the person must see where
            # they go and type the run name, not just press Enter.
            screen.timeout(-1)
            confirmed = document(
                screen,
                terminal,
                "Run workbook dashboards",
                workbook_run_text(app.root, saved, action.equivalent(saved)),
                execute=True,
            )
            if confirmed:
                typed = edit_text(
                    screen,
                    terminal,
                    f"Type the run name ({saved.get('name')}) to start writing to Strategy",
                    "",
                )
                confirmed = bool(typed) and typed == saved.get("name")
                if typed and not confirmed:
                    app.message = "The run name did not match. Nothing was started."
            screen.timeout(150)
            if not confirmed:
                return
        app.start(argv)


def palette(screen, terminal, app):
    screen.timeout(-1)
    action = choose_item(
        screen,
        terminal,
        "All operations | advanced options are available here",
        app.actions,
        lambda a: a.label + "  [" + PAGE_LABELS[a.page] + "]",
    )
    if action:
        required = [f for f in action.fields if f.required and not f.global_option]
        direct = {
            "status",
            "runs",
            "modes",
            "list",
            "inventory",
            "reviews",
            "doctor",
            "glossary",
            "help",
        }
        if action.command in direct and not required:
            try:
                document(screen, terminal, action.label, app.query([action.command]))
            except Exception as error:
                document(screen, terminal, action.label, {"message": str(error)})
        else:
            action_form(screen, terminal, app, action.command, advanced=True)
    screen.timeout(150)


def run_evidence(screen, terminal, app):
    item = app.selected()
    run = app.run if app.page == "Debug" else item.key
    choices = [
        ("Source IR", "ir"),
        ("Mosaic model plan", "model-plan"),
        ("Visual plan and Playwright instructions", "visual-plan"),
        ("Saved visual recipe", "visual-recipe"),
        ("Reconciliation and layout checks", "validation"),
        ("Mosaic deployment and metric IDs", "model"),
        ("Target dashboard and chart bindings", "dashboard"),
    ]
    screen.timeout(-1)
    try:
        selected = choose_item(
            screen, terminal, "Evidence for " + run, choices, lambda item: item[0]
        )
        if selected:
            document(screen, terminal, selected[0], app.query(["inspect", run, selected[1]]))
    finally:
        screen.timeout(150)


def history(screen, terminal, app):
    if not app.run:
        return
    data = app.query(["debug", app.run])
    snapshots = data["snapshots"]
    screen.timeout(-1)
    selection = choose_item(
        screen,
        terminal,
        "Saved boundaries | checkpoint captures current files locally",
        [{"capture": True}, *snapshots],
        lambda s: (
            "＋ Capture current context (no vendor calls)"
            if s.get("capture")
            else f"{s['id']:>3}  {s['stage']:<18} {s['phase']:<12} {s['at']}"
        ),
    )
    if selection and selection.get("capture"):
        app.debug_action("checkpoint")
    elif selection:
        replay = app.query(["debug", app.run, "replay", "--snapshot", str(selection["id"])])
        manifest = replay["snapshots"][0]
        choices = [{"path": path, **value} for path, value in manifest["artifacts"].items()]
        artifact = choose_item(
            screen,
            terminal,
            "Snapshot " + str(selection["id"]) + " | choose an artifact",
            choices,
            lambda a: f"{a['path']}  ({a['bytes']} bytes)",
        )
        if artifact:
            replay = app.query(
                [
                    "debug",
                    app.run,
                    "replay",
                    "--snapshot",
                    str(selection["id"]),
                    "--artifact",
                    artifact["path"],
                ]
            )
            document(
                screen,
                terminal,
                "Saved snapshot " + str(selection["id"]) + " / " + artifact["path"],
                replay["artifact"],
            )
    screen.timeout(150)


def object_history(screen, terminal, app):
    if not app.run:
        return
    ir = app.query(["inspect", app.run, "ir"])
    choices = []
    for section in ("dashboards", "worksheets", "fields", "sources"):
        for entry in ir.get(section, []):
            name = (
                entry.get("name")
                or entry.get("caption")
                or entry.get("source_name")
                or entry.get("id")
            )
            if name:
                choices.append({"section": section, "name": name})
    screen.timeout(-1)
    item = choose_item(
        screen,
        terminal,
        "Replay one source object through saved boundaries",
        choices,
        lambda o: o["section"] + " / " + o["name"],
    )
    if item:
        data = app.query(["debug", app.run, "replay", "--object", item["name"]])
        document(
            screen, terminal, "Historical object trace / " + item["name"], data.get("object", data)
        )
    screen.timeout(150)


PAGE_KEYS = {
    "Overview": "Enter: list those dashboards | N: plan a workbook offline",
    "Pipeline": "Enter: open run | G: run or resume | V: check again | E: files | C: add references | N: new plan",
    "Debug": "Esc: back | S: run next step | C: continue | P: pause | U: redo a step | B: stop before a step | E: files | H: history | I: trace | K: copy run | O: other run",
    "Inventory": "Enter: open | W: migrate | T: filter by status | F: other kinds | R: refresh | A: files | Esc: back",
    "Reviews": "Enter: read | T: decision form | A: record a decision",
    "Artifacts": "Enter: read | O: other run",
    "Supported": "Up/Down: choose an item; its details are on the right",
    "Settings": "Enter: change the selected setting",
    "Tools": "Enter: read | L: also check the connection to Strategy",
    "Learn": "Enter: read the explanation",
}


def keyboard_help(page):
    refresh = "R: refresh the list of workbooks" if page == "Inventory" else "R: refresh this tab"
    return "\n".join(
        [
            "THIS TAB: " + PAGE_LABELS[page],
            *PAGE_KEYS[page].split(" | "),
            "",
            "MOVING AROUND",
            "Left/Right or Tab: change tab",
            "Up/Down: choose a row; Home/End: first or last row",
            "Enter: open the row; D: its raw record",
            "/: search this list (search for nothing to clear)",
            refresh,
            "PgUp/PgDn: scroll the details pane",
            "",
            "OPERATIONS",
            "F1: Help tab; F8: Checks tab",
            "F2: all operations; F3: what the last operation printed",
            "F4: more options for this tab",
            "P: pause a running operation after its current step",
            "X: stop a running operation; check its files before trying again",
            "Esc: back; on a main tab it asks before leaving",
            "Q: leave when nothing is running; ?: this help",
            "",
            "FORMS",
            "Enter: change a field; Left/Right: change a choice",
            "F5 or Ctrl+G: go; F6: show the matching ./migrate command; Esc: cancel",
        ]
    )


def row_color(item):
    """Colour pair for a list row: red stopped, yellow needs attention, green done."""
    data = item.data if isinstance(item.data, dict) else {}
    if data.get("state") in ("failed", "interrupted"):
        return 3
    if "plain" in data:
        return TONE_COLORS[STATUSES[data["plain"]].tone]
    if "check" in data:
        return MARK_COLORS.get(data["check"][:1], 0)
    state = data.get("status", data.get("state"))
    if state is None or not isinstance(state, str):
        return 0
    if state in ("failed", "interrupted"):
        return 3
    return TONE_COLORS[plain_status(state).tone]


def line_style(line, terminal, color):
    """Style a details line by its leading mark, and section headings in bold."""
    text = line.strip()
    if text[:1] in MARK_COLORS and text[1:2] == " ":
        return terminal.color_pair(MARK_COLORS[text[0]]) if color else 0
    if text[:1] in ("·", "–") and text[1:2] == " ":
        return getattr(terminal, "A_DIM", 0)
    if len(text) > 3 and text.upper() == text and any(c.isalpha() for c in text):
        return terminal.A_BOLD
    return 0


def render(screen, terminal, app, tick):
    h, w = screen.getmaxyx()
    screen.erase()
    if h < 18 or w < 72:
        put(
            screen,
            1,
            1,
            "Resize to at least 72 columns × 18 rows. Current: " + str(w) + " × " + str(h),
        )
        put(screen, 3, 1, "The operation, if any, continues. Q exits when idle.")
        screen.refresh()
        return
    accent = terminal.A_BOLD | (terminal.color_pair(1) if app.color else 0)
    job = app.job
    running = job is not None and job.code is None
    badge = (
        ("◐◓◑◒"[tick % 4] + " RUNNING " + str(int(time.monotonic() - job.started)) + "s")
        if running
        else "READ-ONLY UNTIL YOU START A RUN"
    )
    put(screen, 0, 1, "STC / Tableau → Strategy", accent)
    put(screen, 0, w - len(badge) - 2, badge, accent)
    labels = [" " + PAGE_LABELS[p] + " " for p in NAV_PAGES]
    active = NAV_PAGES.index(app.nav_page())
    start = 0
    while sum(len(s) + 1 for s in labels[start : active + 1]) > w - 8:
        start += 1
    put(screen, 1, 1, "‹" if start else " ")
    x = 3
    for i in range(start, len(labels)):
        if x + len(labels[i]) > w - 4:
            put(screen, 1, w - 3, "›", accent)
            break
        put(
            screen,
            1,
            x,
            labels[i],
            terminal.A_REVERSE | terminal.A_BOLD if i == active else terminal.A_BOLD,
        )
        x += len(labels[i]) + 1
    banner = operator_summary(app.warnings)
    if banner:
        blocking = any(w["severity"] == "blocking" for w in app.warnings)
        style = terminal.A_BOLD | (terminal.color_pair(3 if blocking else 4) if app.color else 0)
        put(screen, 2, 1, fit_cell(("✗ " if blocking else "! ") + banner, w - 3), style)
    rows = app.visible_rows()
    count = f"{app.row + 1 if rows else 0}/{len(rows)}"
    title = (
        ("‹ Esc back / " if app.back_stack else "")
        + app.view.title
        + (" / " + app.search if app.search else "")
    )
    put(screen, 3, 1, fit_cell(title, w - len(count) - 5), accent)
    put(screen, 3, w - len(count) - 2, count, accent)
    put(screen, 4, 1, fit_cell(app.view.summary, w - 3))
    split = w >= 110
    left = int(w * 0.53) if split else w - 1
    right = left + 2
    # Reserve only the rows actually used by the output dock and footer.
    output_rows = (1 if h < 24 else 3) if running else 0
    footer = h - 3
    body_end = footer - (output_rows + 1 if running else 0)
    body = body_end - 6
    cols = app.view.columns
    space = left - 2 - 2 * max(0, len(cols) - 1)
    if len(cols) == 3:
        ratios = {
            "Inventory": (0.42, 0.30, 0.28) if cols[1] == "WORKBOOK" else (0.52, 0.16, 0.32),
            "Reviews": (0.36, 0.24, 0.40),
            "Tools": (0.38, 0.18, 0.44),
            "Learn": (0.62, 0.38, 0.0),
            "Overview": (0.40, 0.18, 0.42),
            "Settings": (0.46, 0.30, 0.24),
            "Supported": (0.64, 0.14, 0.22),
            "Pipeline": (0.50, 0.30, 0.20),
        }.get(app.page, (0.44, 0.38, 0.18))
        widths = [int(space * ratios[0]), int(space * ratios[1])]
        widths.append(space - sum(widths))
    else:
        widths = [space // len(cols)] * len(cols) if cols else []
    put(screen, 5, 1, "  ".join(fit_cell(c, n) for c, n in zip(cols, widths)), accent)
    top = max(0, app.row - body + 1)
    for index, item in enumerate(rows[top : top + body], top):
        text = "  ".join(fit_cell(c, n) for c, n in zip(item.cells, widths))
        style = terminal.A_REVERSE if index == app.row else 0
        if app.color and index != app.row:
            color = row_color(item)
            if color:
                style |= terminal.color_pair(color)
        put(screen, 6 + index - top, 1, text, style)
    empty = (
        "No matches. Press / and submit empty text to clear the search."
        if app.search and app.view.rows
        else app.view.empty
    )
    if not rows:
        for i, line in enumerate(lines_for(empty, left - 3)[:body]):
            put(screen, 6 + i, 1, line)
    if split:
        for y in range(5, body_end):
            put(screen, y, left, "│")
        detail = lines_for(app.readable_detail() if rows else empty, w - right - 2)
        app.scroll = min(app.scroll, max(0, len(detail) - body))
        position = f"{app.scroll + 1}–{min(len(detail), app.scroll + body)}/{len(detail)}"
        put(screen, 5, right, fit_cell("DETAILS  " + position, w - right - 2), accent)
        for i, line in enumerate(detail[app.scroll : app.scroll + body]):
            put(screen, 6 + i, right, line, line_style(line, terminal, app.color))
    if running:
        progress = getattr(job, "progress", None)
        status = progress.label(time.monotonic(), tick) if progress else "Working"
        put(screen, body_end, 1, fit_cell("F3 output | X stop  " + status, w - 3), accent)
        for i, line in enumerate(list(job.lines)[-output_rows:]):
            put(screen, body_end + 1 + i, 1, fit_cell(line, w - 3))
    # Keep the escape/help affordances visible even on the smallest terminal.
    keys = PAGE_KEYS[app.page]
    if len(keys) > w - 3:
        keys = keys[: w - 15].rsplit(" | ", 1)[0] + " | ? more"
    put(screen, footer, 1, keys, accent)
    put(screen, footer + 1, 1, fit_cell(app.message, w - 3))
    hint = "←/→ tabs  ↑/↓ rows  ? help  Q exit"
    if w >= 110:
        hint += "  | F2 all operations  F3 last output  F4 more options for this tab"
    put(screen, footer + 2, 1, hint)
    screen.refresh()


def run_workspace(screen, terminal, app):
    if hasattr(terminal, "set_escdelay"):
        terminal.set_escdelay(25)
    screen.keypad(True)
    screen.timeout(150)
    try:
        terminal.curs_set(0)
    except terminal.error:
        pass
    if app.color and terminal.has_colors():
        terminal.start_color()
        try:
            terminal.use_default_colors()
            background = -1
        except terminal.error:
            background = terminal.COLOR_BLACK
        for number, color in (
            (1, terminal.COLOR_CYAN),
            (2, terminal.COLOR_GREEN),
            (3, terminal.COLOR_RED),
            (4, terminal.COLOR_YELLOW),
        ):
            terminal.init_pair(number, color, background)
    else:
        app.color = False
    tick = 0
    while True:
        app.poll()
        render(screen, terminal, app, tick)
        tick += 1
        key = read_key(screen, terminal)
        if key == -1:
            continue
        try:
            if key == 27 and app.go_back():
                pass
            elif key in (27, ord("q"), ord("Q")):
                if app.job and app.job.code is None:
                    app.message = (
                        "An operation is running. P pauses it after the current step; "
                        "X stops it. Leave once it has stopped."
                    )
                elif key != 27:
                    return 0
                else:
                    # Esc is also "back", so leaving by Esc asks first; Q leaves at once.
                    screen.timeout(-1)
                    leave = confirm(
                        screen, terminal, "Leave the workspace?", "Nothing is running.", "leave"
                    )
                    screen.timeout(150)
                    if leave:
                        return 0
            elif key in (terminal.KEY_RIGHT, 9):
                app.navigate(NAV_PAGES[(NAV_PAGES.index(app.nav_page()) + 1) % len(NAV_PAGES)])
            elif key in (terminal.KEY_LEFT, getattr(terminal, "KEY_BTAB", 353)):
                app.navigate(NAV_PAGES[(NAV_PAGES.index(app.nav_page()) - 1) % len(NAV_PAGES)])
            elif key == terminal.KEY_UP:
                app.move_row(-1)
            elif key == terminal.KEY_DOWN:
                app.move_row(1)
            elif key == terminal.KEY_HOME:
                app.row = 0
                app.load_detail()
            elif key == terminal.KEY_END:
                app.row = max(0, len(app.visible_rows()) - 1)
                app.load_detail()
            elif key == terminal.KEY_NPAGE:
                app.scroll += max(1, screen.getmaxyx()[0] // 2)
            elif key == terminal.KEY_PPAGE:
                app.scroll = max(0, app.scroll - max(1, screen.getmaxyx()[0] // 2))
            elif key == ord("?"):
                screen.timeout(-1)
                document(
                    screen,
                    terminal,
                    "Keyboard help / " + PAGE_LABELS[app.page],
                    keyboard_help(app.page),
                )
                screen.timeout(150)
            elif key == getattr(terminal, "KEY_F1", 265):
                if app.page != "Learn":
                    app.navigate("Learn", nested=True)
            elif key == getattr(terminal, "KEY_F8", 272):
                if app.page != "Tools":
                    app.navigate("Tools", nested=True)
            elif key in (ord("d"), ord("D")) and app.selected():
                screen.timeout(-1)
                document(screen, terminal, "Raw data / " + str(app.selected().cells[0]), app.detail)
                screen.timeout(150)
            elif key == getattr(terminal, "KEY_F2", 266):
                palette(screen, terminal, app)
            elif key == getattr(terminal, "KEY_F3", 267):
                screen.timeout(-1)
                value = {"note": "No operation has been started in this session."}
                if app.job:
                    value = {
                        "exit_code": app.job.code,
                        "result": app.job.result,
                        "output": "\n".join(app.job.lines),
                    }
                document(screen, terminal, "Operation output", value)
                screen.timeout(150)
            elif key == getattr(terminal, "KEY_F4", 268):
                screen.timeout(-1)
                choices = [a for a in app.actions if a.page == app.page]
                action = choose_item(
                    screen,
                    terminal,
                    "Options / " + PAGE_LABELS[app.page],
                    choices,
                    lambda a: a.label,
                )
                if action:
                    action_form(screen, terminal, app, action.command, advanced=True)
                screen.timeout(150)
            elif key == ord("/"):
                screen.timeout(-1)
                value = edit_text(screen, terminal, "Search this page (empty clears)", app.search)
                screen.timeout(150)
                if value is not None:
                    app.search = value
                    app.row = 0
                    app.load_detail()
            elif key in (10, 13, terminal.KEY_ENTER):
                item = app.selected()
                if app.page == "Overview" and item:
                    app.open_status(item.data["plain"])
                elif app.page == "Settings" and item:
                    edit_setting(screen, terminal, app, item.key)
                elif app.page == "Learn" and item and item.key == "help:developers":
                    app.developer_help = True
                    app.reload()
                elif app.page == "Inventory" and item and app.drill_inventory(item):
                    pass
                elif app.page == "Pipeline" and item:
                    app.run = item.key
                    app.subject = None
                    page = "Artifacts" if item.data.get("status") == "needs_review" else "Debug"
                    app.navigate(page, nested=True)
                elif item:
                    screen.timeout(-1)
                    document(screen, terminal, str(item.cells[0]), app.readable_detail())
                    screen.timeout(150)
            elif key in (ord("n"), ord("N")) and app.page in ("Overview", "Pipeline", "Debug"):
                action_form(screen, terminal, app, "plan")
            elif key in (ord("o"), ord("O")) and app.page in ("Debug", "Artifacts"):
                screen.timeout(-1)
                chosen = choose_item(
                    screen,
                    terminal,
                    "Choose pipeline run",
                    app.refresh_runs(),
                    lambda r: r["name"] + " / " + r["status"],
                )
                if chosen:
                    app.run = chosen["name"]
                    app.subject = None
                    app.row = 0
                    app.reload()
                screen.timeout(150)
            elif key in (ord("r"), ord("R")):
                if app.page == "Inventory":
                    app.start(["sync"])
                else:
                    app.reload()
            elif key in (ord("w"), ord("W")) and app.page == "Inventory" and app.selected():
                item = app.selected()
                if item.data["kind"] == "workbook":
                    operation = next(
                        action for action in app.actions if action.command == "run-workbook"
                    )
                    values = app.forms.setdefault("run-workbook", operation.defaults())
                    source = item.data["path"]
                    if values.get("source") != source or not values.get("name"):
                        slug = re.sub(r"[^a-z0-9]+", "-", Path(source).stem.casefold())
                        slug = slug.strip("-")[:43] or "workbook"
                        values["name"] = slug + "-" + time.strftime("%m%d-%H%M%S")
                    values["source"] = source
                    values["zoned"] = True
                    action_form(screen, terminal, app, "run-workbook")
                elif item.data["kind"] == "dashboard":
                    prepare_selected_dashboard(screen, terminal, app, item)
                elif item.data["kind"] == "worksheet":
                    if len(app.inventory_scope) == 2:
                        prepare_selected_dashboard(screen, terminal, app, item, worksheet=True)
                    else:
                        app.message = "Open the worksheet from its dashboard, then press W."
            elif key in (ord("i"), ord("I")) and app.page == "Inventory" and app.selected():
                item = app.selected()
                path = item.data.get("path") or ""
                if item.data.get("kind") == "workbook" and path.lower().endswith(".twbx"):
                    operation = next(a for a in app.actions if a.command == "import-extract")
                    values = app.forms.setdefault("import-extract", operation.defaults())
                    values["source"] = path
                    action_form(screen, terminal, app, "import-extract")
                else:
                    app.message = (
                        "Select a packaged workbook (.twbx), then press I to import its data."
                    )
            elif key in (ord("m"), ord("M")) and app.page == "Inventory" and app.selected():
                item = app.selected()
                if item.data.get("kind") == "workbook":
                    operation = next(a for a in app.actions if a.command == "models")
                    values = app.forms.setdefault("models", operation.defaults())
                    values["source"] = item.data["path"]
                    action_form(screen, terminal, app, "models")
                else:
                    app.message = "Select a workbook, then press M for its Mosaic models."
            elif (
                key in (ord("f"), ord("F")) and app.page == "Inventory" and not app.inventory_scope
            ):
                kinds = [
                    "",
                    "workbook",
                    "datasource",
                    "field",
                    "calculation",
                    "worksheet",
                    "dashboard",
                    "mosaic_model",
                    "strategy_dashboard",
                    "semantic_attribute",
                    "semantic_metric",
                ]
                screen.timeout(-1)
                kind = choose_item(
                    screen, terminal, "Object type", kinds, lambda k: k or "All object types"
                )
                screen.timeout(150)
                if kind is not None:
                    app.kind = kind
                    app.row = 0
                    app.reload()
            elif key in (ord("t"), ord("T")) and app.page == "Inventory":
                choices = ["", *("plain:" + key for key in STATUS_ORDER)]
                screen.timeout(-1)
                selected = choose_item(
                    screen,
                    terminal,
                    "Show only",
                    choices,
                    lambda s: (
                        f"{STATUSES[s[6:]].mark} {STATUSES[s[6:]].label}" if s else "Everything"
                    ),
                )
                screen.timeout(150)
                if selected is not None:
                    app.state_filter = selected
                    app.row = 0
                    app.reload()
            elif key in (ord("s"), ord("S")) and app.page == "Debug":
                app.debug_action("step")
            elif key in (ord("c"), ord("C")):
                if app.page == "Debug":
                    app.debug_action("continue")
                elif app.page == "Pipeline":
                    if app.selected():
                        app.run = app.selected().key
                    action_form(screen, terminal, app, "configure")
            elif key in (ord("b"), ord("B")) and app.page == "Debug":
                app.toggle_breakpoint()
            elif key in (ord("p"), ord("P")) and (app.run or app.job):
                name = app.job.run_name if app.job and app.job.code is None else app.run
                if name:
                    app.query(["debug", name, "pause"])
                    app.message = (
                        "Pause requested for "
                        + name
                        + ". The active stage finishes; execution stops at the next boundary."
                    )
            elif (
                key in (ord("e"), ord("E")) and app.page in ("Pipeline", "Debug") and app.selected()
            ):
                run_evidence(screen, terminal, app)
            elif key in (ord("h"), ord("H")) and app.page == "Debug":
                history(screen, terminal, app)
            elif key in (ord("i"), ord("I")) and app.page == "Debug":
                object_history(screen, terminal, app)
            elif key in (ord("x"), ord("X")) and app.job and app.job.code is None:
                app.job.interrupt()
                app.message = (
                    "Interrupt requested. Inspect journals before retrying uncertain outcomes."
                )
            elif key in (ord("u"), ord("U")) and app.page == "Debug" and app.selected():
                item = app.selected()
                writing = item.key in ("model", "dashboard", "visual")
                screen.timeout(-1)
                if confirm(
                    screen,
                    terminal,
                    "Rerun " + item.cells[0],
                    "This "
                    + (
                        "can modify real Strategy targets"
                        if writing
                        else "re-queries real Strategy"
                    )
                    + ". Existing journals are preserved. All downstream checks become pending.",
                ):
                    app.debug_action("rerun", item.key, writing)
                screen.timeout(150)
            elif key in (ord("k"), ord("K")) and app.page == "Debug" and app.run:
                screen.timeout(-1)
                name = edit_text(screen, terminal, "New isolated run name (offline fork)", "")
                screen.timeout(150)
                if name:
                    app.start(["debug", app.run, "fork", "--name", name])
            elif (
                key in (ord("g"), ord("G"), ord("v"), ord("V"))
                and app.page == "Pipeline"
                and app.selected()
            ):
                if app.selected().data.get("status") == "needs_review":
                    app.message = app.selected().data.get(
                        "error", "Review the rejected plan first."
                    )
                    continue
                app.run = app.selected().key
                action = "validate" if key in (ord("v"), ord("V")) else "resume"
                screen.timeout(-1)
                if confirm(
                    screen,
                    terminal,
                    "Validate existing targets"
                    if action == "validate"
                    else "Execute pending stages",
                    "This contacts real Strategy."
                    + (
                        " Pending stages can add metrics to an existing model and create dashboards."
                        if action == "resume"
                        else " No persistent authoring is requested."
                    ),
                ):
                    app.start([action, app.run])
                screen.timeout(150)
            elif key in (ord("t"), ord("T")) and app.page == "Reviews" and app.selected():
                action = next(a for a in app.actions if a.command == "review-template")
                app.forms.setdefault("review-template", action.defaults())["id"] = (
                    app.selected().key
                )
                action_form(screen, terminal, app, "review-template")
            elif key in (ord("a"), ord("A")):
                if app.page == "Reviews":
                    action_form(screen, terminal, app, "review-apply")
                elif app.page == "Inventory" and app.selected():
                    app.subject = (
                        app.inventory_scope[-1][0]
                        if len(app.inventory_scope) == 2
                        else app.selected().key
                    )
                    app.navigate("Artifacts", nested=True)
            elif key in (ord("l"), ord("L")) and app.page == "Tools":
                app.start(["doctor", "--live"])
        except KeyboardInterrupt:
            if app.job and app.job.code is None:
                app.job.interrupt()
            else:
                return 130
        except Exception as error:
            app.message = str(error)
            screen.timeout(150)

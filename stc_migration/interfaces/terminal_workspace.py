"""Data-first terminal workspace. Browsing never opens a command-construction form.

Only the UI thread touches curses. Long operations run in a separate CLI process;
its redacted output is drained by a reader thread and rendered by the UI thread.
"""

from collections import deque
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

from stc_migration.interfaces.interface_catalog import catalog
from stc_migration.interfaces.terminal_menu import put, edit_text, form, read_key
from stc_migration.interfaces.console import MIGRATION_PROGRESS_PREFIX


NAV_PAGES = ("Overview", "Inventory", "Pipeline", "Reviews", "Artifacts")
PAGE_LABELS = {
    "Overview": "Overview",
    "Inventory": "Source inventory",
    "Pipeline": "Migration runs",
    "Reviews": "Review queue",
    "Artifacts": "Files & evidence",
    "Debug": "Run stages",
    "Tools": "Environment checks",
    "Learn": "Reference help",
}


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
        self.message = "Ready. Browsing is local; execution starts only from an explicit action."
        self.history = []
        self.replay_snapshot = None
        self.forms = {}
        self._detail_key = None
        self.back_stack = []
        self.reload()

    def query(self, argv):
        return self.backend.query(argv)

    def state_label(self, value):
        value = "Not recorded" if value is None else str(value)
        return str(COMPACT_STATES.get(value, self.states.get(value, value)))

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
                runs = self.refresh_runs()
                counts = estate.get("objects_by_kind", {})
                reviews = sum(estate.get("reviews_by_status", {}).values())
                destinations = [
                    (
                        "Inventory",
                        str(sum(counts.values())) + " objects",
                        "Browse source definitions and their migration states.",
                    ),
                    (
                        "Pipeline",
                        str(len(runs)) + " runs",
                        "Plan a workbook, attach references, then execute and validate its stages.",
                    ),
                    (
                        "Reviews",
                        str(reviews) + " items",
                        "Resolve recorded questions with supplied human decisions.",
                    ),
                    (
                        "Artifacts",
                        "Saved files",
                        "Read definitions, validation results and retained evidence.",
                    ),
                ]
                self.view = View(
                    "Start here",
                    ("WORKSPACE", "RECORDED"),
                    [
                        Row(
                            key,
                            (PAGE_LABELS[key], count),
                            {
                                "Purpose": purpose,
                                "Next step": "Press Enter to open " + PAGE_LABELS[key] + ".",
                            },
                        )
                        for key, count, purpose in destinations
                    ],
                    "Inventory → runs → review → evidence. N: new offline plan",
                    "No local evidence yet. Press N to plan a workbook.",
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
                            + self.state_label(r["status"]),
                            r.get("route", ""),
                        ),
                        r,
                        ["status", r["name"]],
                    )
                    for r in runs
                ]
                self.view = View(
                    "Migration runs",
                    ("RUN", "STATE", "ROUTE"),
                    rows,
                    f"{sum(r['status'] == 'succeeded' for r in runs)} passed  |  "
                    f"{sum(r['status'] == 'needs_review' for r in runs)} need review  |  "
                    f"{sum(r['status'] == 'needs_reference' for r in runs)} need references",
                    "No runs yet. Press N to plan a genuine Tableau workbook offline.",
                )
            elif page == "Inventory":
                self.reload_inventory()
            elif page == "Reviews":
                reviews = self.query(["reviews"])
                self.view = View(
                    "Human review queue",
                    ("REASON", "STATE", "DETAIL"),
                    [
                        Row(
                            r["review_id"],
                            (r["code"], self.state_label(r["status"]), r["detail"]),
                            r,
                        )
                        for r in reviews
                    ],
                    "Review decisions stay with a human. T: decision template | A: apply a supplied decision",
                    "No recorded review items. An empty queue alone does not establish migration equivalence.",
                )
            elif page in ("Debug", "Artifacts"):
                runs = self.refresh_runs()
                if not self.run or self.run not in {r["name"] for r in runs}:
                    self.run = runs[0]["name"] if runs else None
                if not self.run and not (page == "Artifacts" and self.subject):
                    self.view = View(
                        page,
                        (),
                        [],
                        empty="No planned runs. Open Migration runs and press N to create an offline plan.",
                    )
                    return
                if page == "Artifacts":
                    subject = self.subject or self.run
                    data = self.query(["artifacts", subject])
                    self.view = View(
                        "Files & evidence / " + subject,
                        ("FILE", "BYTES"),
                        [
                            Row(
                                a["path"],
                                (a["path"], a["bytes"]),
                                a,
                                ["inspect", subject, a["path"]],
                            )
                            for a in data["artifacts"]
                            if not a["path"].startswith("debug/blobs/")
                        ],
                        "Select an artifact to read it immediately | O: choose run | Enter: readable details | D: raw data",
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
                                    self.state_label(s["status"]),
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
            elif page == "Tools":
                self.view = View(
                    "Environment checks",
                    ("CHECK", "STATE", "DETAIL"),
                    [],
                    "Local checks | L: explicitly run read-only live discovery | F2: all tools",
                )
                data = self.query(["doctor"])
                self.view.rows = [
                    Row(
                        c["check"],
                        (c["check"], "Available" if c["available"] else "Missing", c["detail"]),
                        c,
                    )
                    for c in data["checks"]
                ]
            elif page == "Learn":
                data = self.query(["glossary"])
                self.view = View(
                    "Terminology and states",
                    ("TERM", "SECTION"),
                    [Row(d["key"], (d["title"], d["section"]), d) for d in data],
                    "Type / to search concepts, states and acceptance gates. Enter opens the full explanation.",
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
        objects = [
            obj for obj in objects if not self.state_filter or obj["state"] == self.state_filter
        ]
        title = " / ".join(
            [
                "Source inventory",
                *(name for _, name in scope),
                {"workbook": "Workbooks", "dashboard": "Dashboards", "worksheet": "Worksheets"}.get(
                    kind, kind or "All objects"
                ),
            ]
        )
        hint = (
            "Enter: details | W: preview worksheet migration | Esc: dashboards"
            if len(scope) == 2
            else (
                "Enter: worksheets | W: preview migration | Esc: workbooks"
                if scope
                else "Enter: dashboards | F: object types | W: run workbook"
            )
        )
        self.view = View(
            title,
            ("NAME", "KIND", "STATE"),
            [
                Row(
                    obj["id"],
                    (obj["name"], obj["kind"], self.state_label(obj["state"])),
                    obj,
                    ["show", obj["id"]],
                )
                for obj in objects
            ],
            hint + " | R: sync",
            "No matching inventory records at this level.",
        )

    def load_detail(self):
        item = self.selected()
        key = (self.page, self.run, item.key if item else None, self.replay_snapshot)
        if key == self._detail_key:
            return
        self._detail_key = key
        self.scroll = 0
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
                else:
                    self.detail = data
            else:
                self.detail = item.data
        except Exception as error:
            self.detail = {"message": str(error)}

    def navigate(self, page, nested=False, inventory_scope=()):
        if nested:
            self.back_stack.append(
                (self.page, self.row, self.search, self.inventory_scope, self.state_filter)
            )
        else:
            self.back_stack = []
        self.inventory_scope = inventory_scope
        self.state_filter = ""
        self.page = page
        self.row = 0
        self.search = ""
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

    def readable_detail(self):
        item = self.selected()
        if not item:
            return self.view.empty
        if self.page == "Artifacts" and isinstance(self.detail, str):
            return self.detail
        lines = [str(item.cells[0]), ""]
        if self.page == "Pipeline" and isinstance(self.detail, dict):
            stages = self.detail.get("stages", [])
            if self.detail.get("status") == "needs_review":
                return "\n".join(
                    [
                        str(item.cells[0]),
                        "Plan needs review",
                        self.detail.get("error", ""),
                        "Enter opens the saved planning files. D shows the run record.",
                    ]
                )
            lines += [
                "State: " + self.state_label(self.detail.get("status", "Not recorded")),
                "Stages passed: "
                + str(sum(stage.get("status") == "succeeded" for stage in stages))
                + "/"
                + str(len(stages)),
                "Next step: Enter to open stages and execution controls.",
                "",
            ]
        elif self.page == "Debug":
            lines += [
                "State: " + self.state_label(item.data.get("status", "Not recorded")),
                "Next stage: " + str(self.debug_data.get("next_stage") or "Complete"),
                "S steps the next pending stage. Esc returns to the run list.",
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
                self.message = (
                    "Operation completed."
                    if self.job.code == 0
                    else "Operation stopped; inspect its log and retained stage evidence."
                )
                if self.job.code and isinstance(self.job.result, dict):
                    self.message = (
                        self.job.result.get("message")
                        or self.job.result.get("reason")
                        or self.message
                    )
                    if "run-workbook" in self.job.argv and "dashboards" in self.job.result:
                        rows = self.job.result["dashboards"]
                        saved = sum(
                            row["status"]
                            in ("succeeded", "target_verified_source_or_parity_pending")
                            for row in rows
                        )
                        self.message = (
                            f"Workbook: {saved}/{len(rows)} dashboards saved. "
                            "F3 shows checks and review reasons."
                        )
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
        lines.extend(
            textwrap.wrap(
                line,
                max(8, width),
                replace_whitespace=False,
                drop_whitespace=False,
                subsequent_indent=" " * min(indent + 2, max(0, width // 3)),
            )
            or [""]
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
        footer = "   Enter execute plan   Esc back" if execute else "   Esc back"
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


def confirm(screen, terminal, title, message):
    screen.erase()
    put(screen, 2, 3, title, terminal.A_BOLD)
    for i, line in enumerate(lines_for(message, screen.getmaxyx()[1] - 8)):
        put(screen, 4 + i, 3, line)
    put(screen, screen.getmaxyx()[0] - 3, 3, "Enter: execute this operation   Esc: cancel")
    screen.refresh()
    while True:
        key = read_key(screen, terminal)
        if key in (10, 13, terminal.KEY_ENTER):
            return True
        if key == 27:
            return False


def zoned_plan_text(plan):
    size = plan["canvas"]
    qualification = plan.get("qualification")
    items = [
        f"Run {plan['name']}",
        f"Source {plan['source']}",
        (
            f"Needs review. {plan['reason']}"
            if qualification
            else "Preview only. Strategy writes begin on Enter."
        ),
        "",
        "Proposed Strategy objects" if qualification else "Strategy objects to create",
        f"  1 private dashboard in My Dashboards named {plan.get('target_name', plan['dashboard'])}",
        f"  {len(plan['charts'])} native visuals on a {size['width']} × {size['height']} source canvas",
    ]
    if plan.get("worksheet"):
        items.insert(2, f"Worksheet {plan['worksheet']} runs independently of dashboard actions.")
    if plan.get("estimated_seconds"):
        items.insert(2, f"Estimated runtime ~{round(plan['estimated_seconds'] / 60)} min")
    objects = plan.get("objects", {})
    if objects:
        create, reuse = objects["create"], objects["reuse"]
        items.extend(
            (
                f"  {len(create['text_boxes'])} text boxes, {create['filters']} filter action",
                *("    Text: " + value for value in create["text_boxes"]),
                *(
                    "    Dashboard-local attribute: " + obj["name"] + " from " + obj["source"]
                    for obj in create["derived_attributes"]
                ),
            )
        )
    if qualification:
        for parameter in qualification["parameters"]:
            values = ", ".join(map(str, parameter["values"]))
            items.append(
                f"  Mosaic parameter {parameter['name']} | default {parameter['default']} | {values}"
            )
        for metric in qualification["metrics"]:
            items.append(f"  Mosaic metric {metric['name']}")
            items.append(f"    Tableau formula {metric['source_formula']}")
        for sheet in qualification["timestamp_month_axes"]:
            items.append(f"  Calendar month from timestamp | {sheet}")
    else:
        items.append(
            "  0 Mosaic models, 0 Mosaic metrics, 0 standalone reports, 0 warehouse writes"
        )
    items.extend(
        (
            "",
            "Existing objects to reuse",
            f"  Mosaic model {plan['model_id']}",
            f"  Physical table {plan['table']}",
        )
    )
    if objects:
        items.extend(
            (
                f"  Model name {reuse.get('mosaic_model_name') or 'see model ID above'}",
                f"  Mosaic logical table {reuse['logical_table_id']}",
                f"  Blank Strategy dashboard template {reuse['dashboard_template_id'] or 'not configured'}",
                *(f"  Attribute {a['name']} [{a['id']}]" for a in reuse["attributes"]),
                *(
                    f"  Metric {m['name']} [{m['id']}]  {m['tableau_formula']}"
                    for m in reuse["metrics"]
                ),
            )
        )
    items.extend(("", "Visual bindings and positions"))
    for chart in plan["charts"]:
        z = chart["source_zone"]
        position = " ".join(
            f"{coordinate} {z[coordinate] / 1000:g}%" for coordinate in ("x", "y", "w", "h")
        )
        group = chart["attribute"]["column"] if chart["attribute"] else "all rows"
        items.append(
            f"{chart['title']} | {chart['visualization'].replace('_', ' ')} | "
            f"{chart['metric_name']} | {chart['grain']} / {group} | {position}"
        )
        formatting = ", ".join(
            value for value in (chart.get("color"), chart.get("number_format")) if value
        )
        if formatting:
            items.append("  Source style  " + formatting)
    items.append("")
    for action in plan["actions"]:
        items.append(f"Filter source: {action['source_worksheet']}")
        items.append("  Targets: " + ", ".join(action["targets"]))
        if (member := action.get("initial_member")) is not None:
            items.append(f"  Opening selection: {member}")
        items.append("  Clearing restores all rows.")
    if objects:
        items.extend(("", "Acceptance checks", *("  " + check for check in objects["checks"])))
    if plan["steps"]:
        items.extend(("", "Execution steps"))
        items.extend(
            f"{index}. {stage['description']}" for index, stage in enumerate(plan["steps"], 1)
        )
    return "\n".join(items)


def prepare_selected_dashboard(screen, terminal, app, item, *, worksheet=False):
    dashboard = app.query(["show", app.inventory_scope[-1][0]]) if worksheet else item.data
    workbook = app.query(["show", dashboard["parent"]])
    options = ["--worksheet", item.data["name"]] if worksheet else []
    slug = re.sub(r"[^a-z0-9]+", "-", item.data["name"].casefold()).strip("-")[:43] or "dashboard"
    screen.timeout(-1)
    try:
        name = edit_text(
            screen, terminal, "Native dashboard run name", slug + "-" + time.strftime("%m%d-%H%M%S")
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
            app.message = plan["reason"]
        elif confirmed:
            app.start(["run-zoned", name])
        else:
            app.message = (
                f"Saved plan {name}. Choose Execute native dashboard plan to use it later."
            )
    except ValueError as error:
        app.message = str(error)
    finally:
        screen.timeout(150)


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
    "Overview": "Enter open workspace | N new plan",
    "Pipeline": "Enter open run | E evidence | N new plan | C references | G run/resume | V validate",
    "Debug": "Esc back | E evidence | S step | C continue | B breakpoint | P pause | H history | I object trace | U rerun | K fork | O choose run | N new plan",
    "Inventory": "Enter drill down or inspect | Esc back | F type | T state | R sync | W run workbook | A artifacts",
    "Reviews": "Enter inspect | T decision template | A apply supplied decision",
    "Artifacts": "Enter inspect | O choose run",
    "Tools": "Enter inspect | L live discovery",
    "Learn": "Enter explanation",
}


def keyboard_help(page):
    refresh = "R: sync local inventory" if page == "Inventory" else "R: refresh page"
    return (
        "PAGE / "
        + PAGE_LABELS[page]
        + "\n\n"
        + PAGE_KEYS[page].replace(" | ", "\n")
        + "\n\nNAVIGATION\nLeft/Right or Tab/Shift-Tab: change page\n"
        "Up/Down: select row; Home/End: first/last row\n"
        "Enter: open selected item / readable details\nD: raw data for selected item\n/: filter list (submit empty text to clear)\n"
        + refresh
        + "\nPgUp/PgDn: scroll wide-screen inspector\n\n"
        "OPERATIONS\nF1: reference help\nF8: environment checks\nF2: all operations\nF3: operation output\n"
        "F4: page options\nP: request pause at next stage boundary\n"
        "X: interrupt active operation; inspect journals before retrying\n"
        "Esc: back from a run or utility; otherwise exit when idle\nQ: exit when idle\n?: keyboard help\n\n"
        "FORMS\nEnter: edit field; Left/Right: choice\nF5: submit; F6: CLI reference\n"
        "Esc: cancel / back"
    )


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
        else "LOCAL EVIDENCE"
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
        ratios = (
            (0.40, 0.20, 0.40)
            if app.page == "Inventory"
            else (0.27, 0.25, 0.48)
            if app.page == "Reviews"
            else (0.44, 0.38, 0.18)
        )
        widths = [int(space * ratios[0]), int(space * ratios[1])]
        widths.append(space - sum(widths))
    else:
        widths = [space // len(cols)] * len(cols) if cols else []
    put(screen, 5, 1, "  ".join(fit_cell(c, n) for c, n in zip(cols, widths)), accent)
    top = max(0, app.row - body + 1)
    for index, item in enumerate(rows[top : top + body], top):
        text = "  ".join(fit_cell(c, n) for c, n in zip(item.cells, widths))
        style = terminal.A_REVERSE if index == app.row else 0
        state = (
            str(item.data.get("status", item.data.get("state", "")))
            if isinstance(item.data, dict)
            else ""
        )
        if app.color and index != app.row:
            color = (
                3
                if state in ("failed", "interrupted", "needs_review")
                else 2
                if state in ("succeeded", "ready")
                else 0
            )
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
            put(screen, 6 + i, right, line)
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
    hint = "←/→ tabs  ↑/↓ rows  ? help  F1 reference  F8 checks  Q exit"
    if w >= 110:
        hint += "  | F2 operations  F3 output  F4 options"
    put(screen, footer + 2, 1, hint)
    screen.refresh()


def run_workspace(screen, terminal, app):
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
                    app.message = "Operation is running. P pauses at the next boundary; X interrupts. Exit after it stops."
                else:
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
                    app.navigate(item.key)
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
                states = [""] + sorted({r["state"] for r in app.query(["list", "--limit", "0"])})
                screen.timeout(-1)
                selected = choose_item(
                    screen,
                    terminal,
                    "Migration state",
                    states,
                    lambda s: app.state_label(s) + " / " + s if s else "All states",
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

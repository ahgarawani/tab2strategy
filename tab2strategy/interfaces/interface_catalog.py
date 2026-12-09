"""One CLI argument registry also drives every TUI form and navigation page."""

import argparse
from dataclasses import dataclass
import shlex

PAGES = (
    "Overview",
    "Pipeline",
    "Debug",
    "Inventory",
    "Artifacts",
    "Reviews",
    "Supported",
    "Settings",
    "Tools",
    "Learn",
)
COMMAND_PAGES = {
    "status": "Overview",
    "runs": "Overview",
    "modes": "Overview",
    "assess": "Pipeline",
    "run-workbook": "Pipeline",
    "plan-zoned": "Pipeline",
    "run-zoned": "Pipeline",
    "plan": "Pipeline",
    "configure": "Pipeline",
    "run": "Pipeline",
    "resume": "Pipeline",
    "validate": "Pipeline",
    "debug": "Debug",
    "sync": "Inventory",
    "list": "Inventory",
    "inventory": "Inventory",
    "show": "Inventory",
    "progress": "Inventory",
    "artifacts": "Artifacts",
    "inspect": "Artifacts",
    "reviews": "Reviews",
    "review-template": "Reviews",
    "review-apply": "Reviews",
    "review-overlay": "Reviews",
    "doctor": "Tools",
    "models": "Pipeline",
    "import-extract": "Pipeline",
    "translate": "Pipeline",
    "tableau-readings": "Pipeline",
    "translations": "Pipeline",
    "settings": "Settings",
    "supported": "Supported",
    "parity": "Tools",
    "help": "Tools",
    "glossary": "Learn",
}
LABELS = {
    "status": "Migration status",
    "runs": "Pipeline runs",
    "modes": "Operating modes",
    "plan-zoned": "Preview native dashboard migration",
    "run-zoned": "Execute native dashboard plan",
    "debug": "Stage debugger",
    "assess": "Assess workbook routes offline",
    "run-workbook": "Run a workbook by dashboard",
    "plan": "Plan a workbook offline",
    "configure": "Attach validation references",
    "run": "Execute pending stages",
    "resume": "Resume a run",
    "validate": "Fresh model/chart validation",
    "sync": "Refresh local inventory",
    "list": "Browse inventory",
    "inventory": "Browse inventory (alias)",
    "show": "Object details",
    "progress": "Dashboard progress",
    "models": "Mosaic models for a workbook",
    "import-extract": "Import a workbook's extract data",
    "translate": "Translate a calculation yourself",
    "tableau-readings": "Tableau's numbers from its log",
    "translations": "Your saved translations",
    "settings": "Settings",
    "supported": "Supported rules and recipes",
    "artifacts": "List artifacts",
    "inspect": "Read an artifact",
    "reviews": "Review queue",
    "review-template": "Create a decision template",
    "review-apply": "Record a supplied human decision",
    "review-overlay": "Export approved naming",
    "doctor": "Environment checks",
    "parity": "Compare screenshots",
    "help": "Command help",
    "glossary": "Search terminology and states",
}
# Plain names for form fields. The flag each one sets is shown in the command preview (F6).
FIELD_LABELS = {
    "source": "Tableau workbook (.twb or .twbx)",
    "name": "Run name",
    "table": "Only this table",
    "group": "Compare numbers by this column",
    "folder": "Folder under outputs/",
    "serve_mode": "How Strategy gets the data",
    "apply": "Create in Strategy (writes)",
    "metric": "Calculation name in Tableau",
    "database": "Database name",
    "evidence": "Where the values come from",
    "log": "Tableau Desktop log file",
    "replace": "Drop and reload it",
    "datasource": "Create its Strategy datasource (writes)",
    "strategy": "Strategy formula ({column} for columns)",
    "sql": "PostgreSQL expression ({column} for columns)",
    "example": "Value Tableau shows (COLUMN=VALUE:NUMBER)",
    "type": "Metric type",
    "reviewed_by": "Your name",
    "reason": "Why it is right",
    "save": "Save it",
    "remove": "Remove translation (ID)",
    "run": "Run name",
    "dashboard": "Dashboard",
    "worksheet": "Only this chart (worksheet)",
    "route": "How to migrate",
    "validation": "Checks file (validation profile)",
    "tableau_export": "Tableau export file",
    "profiles": "Dashboard profiles file",
    "semantic_evidence": "Model check results folder",
    "zoned": "Use the dashboard-layout route",
    "subject": "Run or object",
    "id": "Item ID",
    "output": "Save to file",
    "decision": "Decision file",
    "stage": "Step",
    "live": "Also contact Strategy",
    "json": "Output as data (JSON)",
    "color": "Colour",
    "no_color": "No colour",
    "pager": "Page through long output",
    "kind": "Kind of item",
    "state": "State",
    "search": "Search text",
    "limit": "Most rows to show (0 = all)",
}

# What a choice left blank means, where "(not set)" would not say.
UNSET_LABELS = {
    "serve_mode": "in-memory (the default)",
}

EFFECTS = {
    "assess": "Reads the local workbook; no run or vendor calls",
    "plan-zoned": "Builds and saves a migration plan offline",
    "run-zoned": "Creates and validates a private, native Strategy dashboard using a saved migration plan",
    "run-workbook": "Reads live Mosaic bindings and runs qualified mixed profiles or native zoned plans",
    "plan": "Local files only; no vendor calls",
    "configure": "Local reference snapshots only",
    "debug": "Status/replay/fork are local; step/continue/rerun can contact real Strategy",
    "run": "Writes real Strategy objects and may publish to your Library",
    "resume": "Continues real vendor operations from saved journals",
    "validate": "Real model/chart queries; updates local evidence",
    "sync": "Rebuilds the local evidence index; no vendor probe",
    "review-template": "Writes a local review form",
    "review-apply": "Records supplied approval locally; no deployment",
    "review-overlay": "Writes a local naming overlay",
    "parity": "Writes image-comparison evidence locally",
    "doctor": "Local checks; --live additionally contacts Strategy",
    "models": "Previews offline by default; with --apply creates and publishes Mosaic models, or uploads the extract, in the configured Strategy project",
    "import-extract": "Previews offline by default; --apply creates a database in the local warehouse and writes a workbook copy; --datasource creates its Strategy datasource",
    "tableau-readings": "Reads Tableau Desktop's log and replays its queries read-only on the warehouse; --save writes outputs/tableau_readings/",
    "translate": "Checks a translation against the warehouse (read-only); with --save writes it to rules/metric_translations.json. No Strategy contact",
    "translations": "Lists rules/metric_translations.json; --remove edits it. No Strategy contact",
    "supported": "Reads the list of rules and recipes and local run records; no vendor calls",
    "settings": "Lists the settings in .env; with a value, checks and saves it (keeps .env.backup)",
}


@dataclass
class Field:
    action: object
    global_option: bool = False

    @property
    def key(self):
        return self.action.dest

    @property
    def flag(self):
        return next((f for f in self.action.option_strings if f.startswith("--")), None)

    @property
    def boolean(self):
        return isinstance(self.action, (argparse._StoreTrueAction, argparse._StoreFalseAction))

    @property
    def default(self):
        return (
            self.action.default
            if self.action.default not in (None, argparse.SUPPRESS)
            else (False if self.boolean else "")
        )

    @property
    def required(self):
        return self.action.required or (not self.flag and self.action.nargs not in ("?", "*"))

    @property
    def description(self):
        return self.action.help or self.key.replace("_", " ")

    @property
    def unset(self):
        return UNSET_LABELS.get(self.key, "(not set)")

    @property
    def label(self):
        name = FIELD_LABELS.get(self.key) or self.key.replace("_", " ").capitalize()
        return name + (" *" if self.required else "")


@dataclass
class Action:
    command: str
    parser: object
    fields: list
    description: str

    @property
    def page(self):
        return COMMAND_PAGES[self.command]

    @property
    def label(self):
        return LABELS.get(self.command, self.command)

    @property
    def effect(self):
        return EFFECTS.get(self.command, "Read retained local information; no vendor writes")

    def defaults(self):
        return {f.key: f.default for f in self.fields}

    def arguments(self, values):
        global_args = []
        local = []
        for f in self.fields:
            value = values.get(f.key, f.default)
            dest = global_args if f.global_option else local
            if f.required and value in ("", None):
                raise ValueError("Required field: " + f.label)
            if f.boolean:
                if bool(value) != bool(f.default):
                    dest.append(f.flag)
            elif f.flag:
                if value not in ("", None) and str(value) != str(f.default):
                    dest.extend([f.flag, str(value)])
                elif f.required and value not in ("", None):
                    dest.extend([f.flag, str(value)])
            elif value not in ("", None):
                dest.append(str(value))
        return global_args + [self.command] + local

    def equivalent(self, values):
        preview = dict(values)
        for f in self.fields:
            if f.required and preview.get(f.key) in ("", None):
                preview[f.key] = "<" + f.key + ">"
        return shlex.join(["./migrate", *self.arguments(preview)])

    def clear_exclusive_peers(self, values, field):
        if values.get(field.key) in ("", None, False):
            return
        for group in self.parser._mutually_exclusive_groups:
            if field.action in group._group_actions:
                for action in group._group_actions:
                    if action is not field.action:
                        values[action.dest] = ""


def catalog(parser):
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    globals = [Field(a, True) for a in parser._actions if a.dest in ("json", "color", "no_color")]
    result = []
    for command, child in sub.choices.items():
        if command not in COMMAND_PAGES:
            raise ValueError("CLI action has no TUI page: " + command)
        fields = [Field(a) for a in child._actions if not isinstance(a, argparse._HelpAction)]
        help_action = next((a for a in sub._choices_actions if a.dest == command), None)
        result.append(
            Action(command, child, fields + globals, help_action.help if help_action else command)
        )
    return sorted(result, key=lambda a: list(COMMAND_PAGES).index(a.command))

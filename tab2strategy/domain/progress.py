"""The fixed migration steps every dashboard goes through, and plain status words.

The step list is the same for every dashboard and every route, so people learn it once.
Change it deliberately: the TUI, `./migrate progress` and docs/concepts.md all show it.
A step a route does not perform is shown as "not part of this route", never removed.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    key: str
    label: str
    explains: str


STEPS = (
    Step("read", "Read the Tableau dashboard", "Read its charts, fields and calculations."),
    Step(
        "data",
        "Prepare the data in Mosaic",
        "Find the Mosaic model with the dashboard's tables and check it has every metric.",
    ),
    Step("create", "Create the Strategy dashboard", "Create a private dashboard in Strategy."),
    Step("charts", "Draw the charts", "Add each chart at its Tableau position."),
    Step(
        "finish",
        "Add titles, filters and formats",
        "Add text, chart filters, number formats and colours.",
    ),
    Step("numbers", "Check the numbers", "Compare every chart with the warehouse database."),
    Step(
        "saved",
        "Check the saved dashboard",
        "Reopen it in Strategy and check chart types, layout and filters.",
    ),
)
STEP_KEYS = tuple(step.key for step in STEPS)
BY_KEY = {step.key: step for step in STEPS}

# Which recorded stage of each kind of run belongs to which step.
ZONED_STAGES = {
    "bind": ("data",),
    "create": ("create",),
    "visuals": ("charts",),
    "headers": ("finish",),
    "actions": ("finish",),
    "numbers": ("finish",),
    "colors": ("finish",),
    "values": ("numbers",),
    "acceptance": ("saved",),
    "inventory": (),
}
PIPELINE_STAGES = {
    "extract": ("read",),
    "model": ("data",),
    "model-check": ("data",),
    "dashboard": ("create",),
    "visual": ("charts",),
    "dashboard-check": ("numbers", "saved"),
}

# Step states, with the mark shown in front of each step.
DONE, RUNNING, STOPPED, BLOCKED, WAITING, SKIPPED = (
    "done",
    "running",
    "stopped",
    "blocked",
    "waiting",
    "skipped",
)
MARKS = {DONE: "✓", RUNNING: "▶", STOPPED: "✗", BLOCKED: "!", WAITING: "·", SKIPPED: "–"}
STEP_NOTES = {SKIPPED: "not part of this route"}


def steps_from_stages(stages, mapping, *, read_done=True):
    """Turn recorded stage statuses ({stage key: status}) into the fixed steps.

    A step is stopped when any of its stages failed, running when one is running and
    done when all are done. Steps the route has no stage for are "skipped", unless
    nothing after them has started yet.
    """
    collected = {key: [] for key in STEP_KEYS}
    for stage, status in stages.items():
        for step in mapping.get(stage, ()):
            collected[step].append(status)
    if read_done and not collected["read"]:
        collected["read"] = ["succeeded"]
    result = []
    for index, key in enumerate(STEP_KEYS):
        statuses = collected[key]
        if not statuses:
            later = any(collected[k] for k in STEP_KEYS[index + 1 :])
            state = SKIPPED if later else WAITING
        elif any(s in ("failed", "interrupted") for s in statuses):
            state = STOPPED
        elif any(s == "running" for s in statuses):
            state = RUNNING
        elif all(s == "succeeded" for s in statuses):
            state = DONE
        else:
            state = WAITING
        result.append(step_entry(key, state))
    return result


def step_entry(key, state, note=None):
    step = BY_KEY[key]
    return {
        "key": key,
        "number": STEP_KEYS.index(key) + 1,
        "label": step.label,
        "state": state,
        "mark": MARKS[state],
        "note": note or STEP_NOTES.get(state),
    }


def holding_step(steps):
    """The first step that is stopped, blocked or running: what progress waits on."""
    return next((s for s in steps if s["state"] in (STOPPED, BLOCKED, RUNNING)), None)


@dataclass(frozen=True)
class Status:
    key: str
    label: str
    mark: str
    tone: str  # good, busy, attention, idle


STATUSES = {
    "done": Status("done", "Done", "✓", "good"),
    "running": Status("running", "In progress", "▶", "busy"),
    "ready": Status("ready", "Ready to run", "○", "busy"),
    "attention": Status("attention", "Needs attention", "!", "attention"),
    "not_started": Status("not_started", "Not started", "·", "idle"),
}
STATUS_ORDER = ("done", "running", "ready", "attention", "not_started")

_PLAIN = {
    "done": (
        "succeeded",
        "migrated",
        "target_verified_source_or_parity_pending",
        "observed_on_platform",
        "resolved_keep_separate",
        "verified",
        "warehouse_verified",
        "query_verified",
    ),
    "running": ("running", "awaiting_next_stage", "debug_paused", "partially_validated"),
    "ready": ("ready", "planned"),
    "not_started": ("not_migrated", "inventoried", "candidate", "pending", "deferred", None, ""),
}
_STATE_STATUS = {state: key for key, states in _PLAIN.items() for state in states}


def plain_status(state):
    """One of five plain statuses for any recorded state. Unknown states need attention."""
    return STATUSES[_STATE_STATUS.get(state, "attention")]

"""What the tool can rebuild so far: Mosaic metric rules and dashboard recipes.

One list for the Supported tab, ./migrate supported and docs/supported.md. Tests tie
every entry to the code that does the work (tests/test_supported.py), so a new rule or
recipe fails the tests until it is listed here, and the list cannot claim a rule the
code does not have. "Checked" means it has been done in a real Strategy environment
and its numbers matched the warehouse; "preview" means the tool plans it but a run
cannot do it yet.
"""

from collections import Counter
import json
from pathlib import Path

CHECKED = "checked"
PREVIEW = "preview"

STATUS_LABELS = {
    CHECKED: "✓ Checked in Strategy",
    PREVIEW: "○ Preview only",
}
STATUS_SHORT = {CHECKED: "✓ Checked", PREVIEW: "○ Preview"}
STATUS_EXPLAINED = {
    CHECKED: "Done in a real Strategy environment, and the numbers matched the warehouse.",
    PREVIEW: "The tool shows it in a plan preview, but a run cannot do it yet. It needs a "
    "one-time check in Strategy first.",
}
AREAS = {
    "mosaic-new": "Mosaic, new model",
    "mosaic-add": "Mosaic, add to a model",
    "mosaic-preview": "Mosaic, preview",
    "chart": "Chart",
    "dashboard": "Dashboard",
}
AREA_SHORT = {
    "mosaic-new": "Mosaic, new",
    "mosaic-add": "Mosaic, add",
    "mosaic-preview": "Mosaic, preview",
    "chart": "Chart",
    "dashboard": "Dashboard",
}
AREA_EXPLAINED = {
    "mosaic-new": "Rules used when the tool creates a Mosaic model for a warehouse table and "
    "turns the workbook's measures into its metrics.",
    "mosaic-add": "Rules used when a dashboard needs a metric that an existing Mosaic model "
    "does not have yet; the tool adds it to that model. Text columns only.",
    "mosaic-preview": "Rules the tool can plan, shown in a plan preview, but cannot add to a "
    "model in a run yet.",
    "chart": "Recipes for rebuilding one Tableau chart as a Strategy visualization on the "
    "Mosaic model. Every chart needs: one mark type, no sorting, and a measure that is "
    "a metric in the Mosaic model.",
    "dashboard": "Recipes for the dashboard around the charts.",
}

NEW = "stc_migration/adapters/strategy/onboarded_metrics.py (rule_name, lower)"
ADD = "stc_migration/adapters/strategy/mosaic_extension.py (compile_metric)"
HOURS = "stc_migration/domain/metric_rules.py (hour_metric_reference)"
CHARTS = "stc_migration/adapters/translation/zoned_dashboard.py (chart_shape)"
ZONES = "stc_migration/adapters/translation/zoned_dashboard.py (compile_zones)"


def _item(area, key, name, tableau, strategy, needs, status, code):
    return {
        "area": area,
        "key": key,
        "name": name,
        "tableau": tableau,
        "strategy": strategy,
        "needs": needs,
        "status": status,
        "code": code,
    }


ITEMS = (
    _item(
        "mosaic-new",
        "count",
        "Count of values",
        "COUNT([ticket_id])",
        "NullToZero(Count<Distinct=False>([src_ticket_id]@ID))",
        "A column of numbers, text or dates. Empty values are not counted.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-new",
        "count_distinct",
        "Count of different values",
        "COUNTD([account_id])",
        "NullToZero(Count<Distinct=True>([src_account_id]@ID))",
        "A text or whole-number column.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-new",
        "sum_average",
        "Total or average",
        "SUM([billed_amount]) or AVG([minutes_down])",
        "Sum([src_billed_amount]@ID) or Avg([src_minutes_down]@ID)",
        "A number column.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-new",
        "sum_ratio",
        "One total divided by another",
        "SUM([collected_amount])/SUM([billed_amount])",
        "Sum([src_collected_amount]@ID) / Sum([src_billed_amount]@ID)",
        "Two number columns. Where the second total is zero there is no value.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-new",
        "sum_difference",
        "One total minus another",
        "SUM([billed_amount])-SUM([collected_amount])",
        "Sum([src_billed_amount]@ID) - Sum([src_collected_amount]@ID)",
        "Two number columns.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-new",
        "sum_scaled",
        "A total divided by a fixed number",
        "SUM([minutes_down])/60.0",
        "Sum([src_minutes_down]@ID) / 60.0",
        "A number column and a positive number, such as 60 for minutes to hours.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-new",
        "conditional_rows",
        "Rows with one value: count or share",
        'SUM(IF [state] = "Open" THEN 1 ELSE 0 END) or AVG(IF … THEN 1 ELSE 0 END)',
        'Sum(Case([src_state]@ID = "Open", 1, 0))',
        "A text column compared with one fixed value. SUM counts the rows; AVG gives their share.",
        CHECKED,
        NEW,
    ),
    _item(
        "mosaic-add",
        "nonnull_count",
        "Count of values",
        "COUNT([request_id])",
        "NullToZero(Count<Distinct=False>([src_request_id]@ID))",
        "A text column.",
        CHECKED,
        ADD,
    ),
    _item(
        "mosaic-add",
        "distinct_nonnull_count",
        "Count of different values",
        "COUNTD([agency])",
        "NullToZero(Count<Distinct=True>([src_agency]@ID))",
        "A text column.",
        CHECKED,
        ADD,
    ),
    _item(
        "mosaic-add",
        "conditional_row_rate",
        "Share of rows with one value",
        'AVG(IF [status] = "Closed" THEN 1 ELSE 0 END)',
        'Avg(Case([src_status]@ID = "Closed", 1, 0))',
        "A text column compared with one fixed value.",
        CHECKED,
        ADD,
    ),
    _item(
        "mosaic-add",
        "repeat_records",
        "How many values repeat",
        "COUNT([request_id]) - COUNTD([request_id])",
        "NullToZero(Count<Distinct=False>(…)) - NullToZero(Count<Distinct=True>(…))",
        "The same text column on both sides.",
        CHECKED,
        ADD,
    ),
    _item(
        "mosaic-preview",
        "avg_hour_boundaries_v1",
        "Average hours between two times",
        "AVG(DATEDIFF('hour', [opened_at], [resolved_at]))",
        "Planned as SQL on whole hours; not yet added to a model.",
        "Two date-and-time columns.",
        PREVIEW,
        HOURS,
    ),
    _item(
        "mosaic-preview",
        "fraction_within_hour_limit_v1",
        "Share done within an hour limit",
        "AVG(IF NOT ISNULL([resolved_at]) THEN IF DATEDIFF('hour', [opened_at], "
        "[resolved_at]) <= [Parameters].[Target hours] THEN 1 ELSE 0 END END)",
        "Planned as SQL with the parameter's chosen value; not yet added to a model.",
        "Two date-and-time columns and a whole-number list parameter.",
        PREVIEW,
        HOURS,
    ),
    _item(
        "chart",
        "kpi",
        "Single number",
        "Text mark, the measure on Text, nothing on Rows or Columns.",
        "A KPI visualization.",
        "The measure is a Mosaic metric.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "chart",
        "grid",
        "Table",
        "Text mark, a category on Rows, the measure on Text.",
        "A grid with one row per category.",
        "A text category from the same table.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "chart",
        "horizontal_bar",
        "Bar chart (horizontal)",
        "Bar mark, a category on Rows, the measure on Columns.",
        "A horizontal bar chart.",
        "A text category from the same table.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "chart",
        "vertical_bar",
        "Bar chart",
        "Bar mark, a category on Columns, the measure on Rows.",
        "A vertical bar chart.",
        "A text category from the same table.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "chart",
        "line",
        "Line chart",
        "Line mark, a date by month on one axis, the measure on the other.",
        "A line chart by month.",
        "A date column shown by month.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "chart",
        "area",
        "Area chart",
        "Area mark, a date by month on one axis, the measure on the other.",
        "An area chart by month.",
        "A date column shown by month.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "chart",
        "pie",
        "Pie chart",
        "Pie mark, a category on Color, the measure on Angle (size).",
        "A pie chart.",
        "A text category from the same table.",
        CHECKED,
        CHARTS,
    ),
    _item(
        "dashboard",
        "fixed_layout",
        "Charts in their places",
        "A fixed-size dashboard.",
        "A dashboard from the blank template, each chart at its Tableau position and size.",
        "A fixed dashboard size, one data source, and STRATEGY_DASHBOARD_TEMPLATE_ID set.",
        CHECKED,
        ZONES,
    ),
    _item(
        "dashboard",
        "click_filter",
        "Click a chart to filter the others",
        "A filter action that runs on select and clears to show all values.",
        "Selecting a category filters the other charts; clearing it shows everything.",
        "The clicked chart shows a text category (bar, pie or table).",
        CHECKED,
        ZONES,
    ),
    _item(
        "dashboard",
        "saved_selection",
        "A selection saved in the workbook",
        "The workbook was saved with one category selected for the filter action.",
        "The dashboard opens with the same category selected.",
        "The clicked chart is a horizontal bar, and every filtered chart agrees on the value.",
        CHECKED,
        ZONES,
    ),
    _item(
        "dashboard",
        "parameter_control",
        "Parameter control",
        "A parameter control on the dashboard.",
        "A selector that sets the parameter's value.",
        "A whole-number list parameter.",
        PREVIEW,
        ZONES,
    ),
)


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def usage(root):
    """How often this project's own checked work uses each item, from local records.

    Mosaic rules count metrics in published, reconciled models; recipes count dashboards
    whose latest successful run used them. Every clone starts at zero.
    """
    from stc_migration.adapters.strategy.onboarded_metrics import rule_name
    from stc_migration.interfaces.dashboard_progress import mosaic_metrics

    root = Path(root)
    used = Counter()
    for _, formula in mosaic_metrics(root):
        if formula and (rule := rule_name(formula.strip())):
            used["mosaic-new", rule] += 1
    latest = {}
    results = sorted(
        (root / "outputs/zoned_runs").glob("*/result.json"), key=lambda p: p.stat().st_mtime
    )
    for result in results:
        record = _read(result)
        if record.get("status") != "succeeded":
            continue
        plan = _read(result.with_name("plan.json"))
        latest[plan.get("dashboard") or record.get("dashboard")] = plan
    for plan in latest.values():
        for visual in {c.get("visualization") for c in plan.get("charts") or ()}:
            used["chart", visual] += 1
        used["dashboard", "fixed_layout"] += 1
        actions = plan.get("actions") or ()
        if actions:
            used["dashboard", "click_filter"] += 1
        if any(a.get("initial_member") for a in actions):
            used["dashboard", "saved_selection"] += 1
    return used


def supported(root, area=None):
    """Every rule and recipe, with how often this project's checked work uses it."""
    used = usage(root)
    rows = []
    for item in ITEMS:
        if area and not item["area"].startswith(area):
            continue
        count = used[item["area"], item["key"]]
        unit = "metric" if item["area"].startswith("mosaic") else "dashboard"
        rows.append(
            {
                **item,
                "area_label": AREAS[item["area"]],
                "status_label": STATUS_LABELS[item["status"]],
                "status_short": STATUS_SHORT[item["status"]],
                "area_short": AREA_SHORT[item["area"]],
                "used": count,
                "used_label": f"{count} {unit}{'' if count == 1 else 's'}" if count else "—",
            }
        )
    return rows


def detail_lines(row):
    """The details pane for one item."""
    used = (
        f"{row['used_label']} in this project's checked work."
        if row["used"]
        else "Not in this project's checked work yet."
    )
    return [
        row["name"],
        f"{row['area_label']} · {row['status_label']}",
        STATUS_EXPLAINED[row["status"]],
        "",
        "IN TABLEAU",
        row["tableau"],
        "",
        "IN STRATEGY",
        row["strategy"],
        "",
        "WHAT IT NEEDS",
        row["needs"],
        "",
        "IN YOUR WORK",
        used,
        "",
        "ABOUT THIS GROUP",
        AREA_EXPLAINED[row["area"]],
        "",
        "CODE",
        row["code"],
    ]


def markdown():
    """docs/supported.md, generated from ITEMS; a test keeps the file in step."""

    def cell(text):
        return text.replace("|", "\\|")

    lines = [
        "# What the tool supports so far",
        "",
        "This is the list of what the tool can rebuild on its own today: the rules that "
        "turn Tableau measures into Mosaic metrics, and the recipes that rebuild charts "
        "and dashboards. Anything not listed becomes a review item for a person.",
        "",
        f"- **{STATUS_LABELS[CHECKED]}**: {STATUS_EXPLAINED[CHECKED]}",
        f"- **{STATUS_LABELS[PREVIEW]}**: {STATUS_EXPLAINED[PREVIEW]}",
        "",
        "The same list is on the TUI's **Supported** tab and from `./migrate supported`. "
        "Both also show how often your own checked models and dashboards use each item.",
        "",
        "This page is generated from "
        "[`stc_migration/interfaces/supported.py`](../stc_migration/interfaces/supported.py). "
        "After changing that list, run `./migrate supported --markdown > docs/supported.md`; "
        "a test fails while they differ. Tests also fail if a rule or recipe in the code is "
        "missing from the list. To add one, see "
        "[Support a new calculation](how-to/support-a-new-calculation.md) and "
        "[Add a chart type](how-to/add-a-chart-type.md).",
    ]
    for area, label in AREAS.items():
        lines += [
            "",
            f"## {label}",
            "",
            AREA_EXPLAINED[area],
            "",
            "| What | In Tableau | In Strategy | Needs | Status |",
            "| --- | --- | --- | --- | --- |",
        ]
        for item in (i for i in ITEMS if i["area"] == area):
            lines.append(
                "| "
                + " | ".join(
                    cell(x)
                    for x in (
                        f"**{item['name']}** (`{item['key']}`)",
                        f"`{item['tableau']}`" if area.startswith("mosaic") else item["tableau"],
                        f"`{item['strategy']}`"
                        if item["strategy"].startswith(("Null", "Sum", "Avg"))
                        else item["strategy"],
                        item["needs"],
                        STATUS_LABELS[item["status"]],
                    )
                )
                + " |"
            )
        lines += ["", f"Code: `{ITEMS_CODE[area]}`"]
    return "\n".join(lines) + "\n"


ITEMS_CODE = {
    "mosaic-new": NEW,
    "mosaic-add": ADD,
    "mosaic-preview": HOURS,
    "chart": CHARTS,
    "dashboard": ZONES,
}

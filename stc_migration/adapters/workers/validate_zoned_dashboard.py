"""Reconcile each saved native visual against the original PostgreSQL grain."""

from datetime import date, datetime, timezone
import json
import time

import psycopg
from psycopg import sql

from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection
from stc_migration.adapters.strategy.onboarded_metrics import equivalent
from stc_migration.adapters.evidence.run_store import read, write
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.query import canonical_frame


# Sessions tried for a visual whose live query returned nothing, and the pause
# before opening the next.
VISUAL_ATTEMPTS = 10
VISUAL_RETRY_SECONDS = 5


def key_for_month(value):
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m")
    import pandas

    token = str(value).strip()
    if len(token) == 6 and token.isdecimal():
        return datetime.strptime(token, "%Y%m").strftime("%Y-%m")
    return pandas.to_datetime(token, errors="raise").strftime("%Y-%m")


def returned_rows(payload):
    return payload["data"]["paging"]["total"]


def chart_values(payload, chart):
    grid, data = payload["definition"]["grid"], payload["data"]
    if not returned_rows(payload):
        # Nothing to show under this selection: compared with the source, which must
        # have nothing either (a KPI over no rows is empty, as SQL's NULL total).
        return {None: None} if chart["grain"] == "total" else {}
    axes = [unit for axis in ("rows", "columns") for unit in grid[axis]]
    measures = [m for unit in axes if unit["type"] == "templateMetrics" for m in unit["elements"]]
    if [(m["id"], m["name"]) for m in measures] != [(chart["metric_id"], chart["metric_name"])]:
        raise ValueError("Saved chart metric binding differs from the verified Mosaic definition")
    key_objects = [unit for unit in axes if unit["type"] == "attribute"]
    if chart["grain"] == "total":
        raw = data["metricValues"]["raw"]
        if key_objects or len(raw) != 1 or len(raw[0]) != 1:
            raise ValueError("KPI does not return one overall value")
        return {None: raw[0][0]}
    if len(key_objects) != 1:
        raise ValueError("Expected one grouped attribute")
    attr = key_objects[0]
    if chart["grain"] == "member" and attr["id"] != chart["attribute"]["id"]:
        raise ValueError("Saved category binding differs from its Mosaic ID")
    if chart["grain"] == "month" and attr["name"] != chart["attribute"]["name"] + " (Month)":
        raise ValueError("Expected the derived calendar Month axis")
    frame = canonical_frame(payload, attr, measures, "group")
    groups = frame["group"].map(key_for_month) if chart["grain"] == "month" else frame["group"]
    if groups.duplicated().any():
        raise ValueError("Repeated output groups")
    return dict(zip(groups, frame[chart["metric_name"]], strict=True))


def source_values(db, table, metric, chart, selection=None):
    """The source numbers a chart should show: its metric by its grain, after the chart's
    own kept members and an optional selection (column, member[, grain]) from another chart."""
    expr = sql.SQL(metric["reference_sql"])
    params = list(metric["reference_params"])
    conditions = []
    for kept in chart.get("fixed_filters", ()):
        conditions.append(
            sql.SQL("{} = ANY(%s)").format(sql.Identifier(kept["attribute"]["column"]))
        )
        params.append(list(kept["members"]))
    if selection:
        column, member, *grain = selection
        if grain == ["month"]:
            conditions.append(
                sql.SQL("DATE_TRUNC('month', {}) = %s::timestamp").format(sql.Identifier(column))
            )
            params.append(key_for_month(member) + "-01")
        else:
            conditions.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
            params.append(member)
    where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions) if conditions else sql.SQL("")
    if chart["grain"] == "total":
        statement = sql.SQL("SELECT {} FROM {}{}").format(expr, table, where)
        return {None: db.execute(statement, params).fetchone()[0]}
    key = sql.Identifier(chart["attribute"]["column"])
    group = sql.SQL("DATE_TRUNC('month', {})").format(key) if chart["grain"] == "month" else key
    rows = db.execute(
        sql.SQL("SELECT {}, {} FROM {}{} GROUP BY 1").format(group, expr, table, where),
        params,
    )
    return {
        (key_for_month(value) if chart["grain"] == "month" else value): result
        for value, result in rows
    }


def validate_zoned_dashboard(*, dashboard, selected_model, check_actions):
    root = dashboard
    plan, state = (read(root / name) for name in ("dashboard_plan.json", "dashboard.json"))
    recipe = read(root / "visual-recipe.json")
    model = read(selected_model / "plan.json")
    if (
        plan["plan_sha256"] != recipe["plan_sha256"]
        or plan["model_id"] != model["model_id"]
        or plan["source_sha256"] != model["source_sha256"]
    ):
        raise ValueError("Dashboard authoring, Mosaic plan and source fingerprints must agree")
    refs = {m["source_id"]: m for m in model["metrics"]}
    s = load_settings()
    conn = connection(s)
    results, selections = {}, {}
    did = state["dashboard_id"]
    try:
        definition = require(
            conn.get(endpoint=f"/api/v2/dossiers/{did}/definition", timeout=120), {200}
        ).json()
        write(root / "chart_definition.json", definition)
        if [dataset["id"] for dataset in definition["datasets"]] != [plan["model_id"]]:
            raise ValueError("Saved dashboard must reference the verified Mosaic dataset directly")
        charts = {
            v["name"]: (ch["key"], v)
            for ch in definition["chapters"]
            for pg in ch["pages"]
            for v in pg["visualizations"]
            if v["name"] in {c["title"] for c in plan["charts"]}
        }
        if set(charts) != {c["title"] for c in plan["charts"]}:
            raise ValueError("The saved dashboard must contain each source visual")
        endpoint = f"/api/dossiers/{did}/instances"

        def open_session():
            return require(
                conn.post(endpoint=endpoint, json={"persistViewState": False}, timeout=180),
                {201},
            ).json()["mid"]

        # The open dashboard session and the filter selection last applied to it.
        session = {"mid": open_session(), "selection": None}

        def new_session():
            session.update(mid=open_session(), selection=None)

        def apply_selection(selection):
            require(
                conn.put(
                    endpoint=f"{endpoint}/{session['mid']}/filters",
                    timeout=120,
                    json=selection,
                ),
                {204},
            )
            session["selection"] = selection

        types = {
            "kpi": "kpi",
            "line": "line_chart",
            "area": "area_chart",
            "grid": "grid",
            "pie": "pie_chart",
            "horizontal_bar": "bar_chart",
            "vertical_bar": "bar_chart",
        }
        with psycopg.connect(
            host="127.0.0.1",
            port=s.get("PGHOST_PORT", "54329"),
            dbname=s.get("PGDATABASE", "stc_poc"),
            user="poc_tableau_ro",
            password=s["TABLEAU_READER_PASSWORD"],
        ) as db:
            db.execute("SET TRANSACTION READ ONLY, ISOLATION LEVEL REPEATABLE READ")
            table = sql.Identifier(model["namespace"], model["table"])

            def visual_data(title, want_rows=False):
                chapter, visual = charts[title]
                # A live model's query can fail for want of an SDS tunnel when a session
                # runs every visual at once; the visual then comes back with no definition
                # or data, and stays so in that session. Open another session, with the
                # same selection, and read it there.
                for attempt in range(VISUAL_ATTEMPTS):
                    path = (
                        f"/api/v2/dossiers/{did}/instances/{session['mid']}"
                        f"/chapters/{chapter}/visualizations/{visual['key']}"
                    )
                    payload = require(
                        conn.get(endpoint=path, params={"limit": 1000}, timeout=120), {200}
                    ).json()
                    if (
                        "definition" in payload
                        and "data" in payload
                        and (returned_rows(payload) or not want_rows)
                    ):
                        return payload
                    time.sleep(VISUAL_RETRY_SECONDS * (attempt + 1))
                    selection = session["selection"]
                    new_session()
                    if selection is not None:
                        apply_selection(selection)
                return payload

            def checked(chart, selection=None):
                """Read a visual and compare it. A visual the source says has rows is read
                again from a new session when it came back empty (a lost tunnel)."""
                m = refs[chart["metric_source_id"]]
                expected = source_values(db, table, m, chart, selection)
                want_rows = any(value is not None for value in expected.values())
                payload = visual_data(chart["title"], want_rows)
                return payload, compare_chart(chart, payload, selection)

            def compare_chart(chart, payload, selection=None):
                title = chart["title"]
                _, visual = charts[title]
                m = refs[chart["metric_source_id"]]
                result = {
                    "vendor_type": visual["visualizationType"],
                    "metric_id": chart["metric_id"],
                    "grain": chart["grain"],
                    "passed": False,
                }
                try:
                    if visual["visualizationType"] != types[chart["visualization"]]:
                        raise ValueError(
                            "Saved native visualization type differs from the planned mark"
                        )
                    actual = chart_values(payload, chart)
                    source = source_values(db, table, m, chart, selection)
                    errors = [
                        str(k)
                        for k in actual.keys() & source.keys()
                        if not (actual[k] is None and source[k] is None)
                        and not equivalent(
                            actual[k],
                            source[k],
                            m["target_data_type"]["type"] == "int64",
                        )
                    ]
                    absent = [str(k) for k in actual.keys() ^ source.keys()]
                    result.update(
                        passed=not errors and not absent,
                        actual_groups=len(actual),
                        expected_groups=len(source),
                        mismatches=errors,
                        group_differences=absent,
                    )
                    if chart["grain"] == "total":
                        result["reference_total"] = str(source[None])
                except (ValueError, KeyError, RuntimeError) as exc:
                    result["diagnostic"] = str(exc)
                return result

            opening_selections = {}
            by_sheet = {chart["source_worksheet"]: chart for chart in plan["charts"]}
            for action in plan["filters"]:
                if (member := action.get("initial_member")) is not None:
                    column = by_sheet[action["source_worksheet"]]["attribute"]["column"]
                    opening_selections.update(
                        {name: (column, member) for name in action["targets"]}
                    )
            default_payloads = {}
            for chart in plan["charts"]:
                title = chart["title"]
                payload, result = checked(chart, opening_selections.get(chart["source_worksheet"]))
                default_payloads[title] = payload
                write(root / ("visual-" + charts[title][1]["key"] + ".json"), payload)
                results[title] = result
                print(title, json.dumps(result), flush=True)

            if check_actions:
                for action in plan["filters"]:
                    controller = by_sheet[action["source_worksheet"]]
                    title = controller["title"]
                    selector = charts[title][1]["selector"]
                    targets = {
                        charts[by_sheet[name]["title"]][1]["key"] for name in action["targets"]
                    }
                    if (
                        selector["selectorType"] != "visualization_as_filter"
                        or {target["key"] for target in selector["targets"]} != targets
                    ):
                        raise ValueError("Persisted filter targets differ from the Tableau action")
                    attr = controller["attribute"]
                    targets_by_title = {by_sheet[name]["title"] for name in action["targets"]}
                    axes = default_payloads[title]["definition"]["grid"]
                    monthly = controller["grain"] == "month"
                    category = next(
                        unit
                        for axis in ("rows", "columns")
                        for unit in axes[axis]
                        if unit["type"] == "attribute"
                        and (
                            unit["name"] == attr["name"] + " (Month)"
                            if monthly
                            else unit["id"] == attr["id"]
                        )
                    )
                    elements = category["elements"]
                    if not elements or any(e["formValues"][0] == "all_members" for e in elements):
                        raise ValueError(
                            "Filter member labels cannot be represented in the action report."
                        )
                    if (initial_member := action.get("initial_member")) is not None and sum(
                        e["formValues"][0] == initial_member for e in elements
                    ) != 1:
                        raise ValueError(
                            f"Saved Tableau filter member {initial_member!r} is unavailable."
                        )
                    if len(plan["filters"]) > 1 and len(elements) > 3:
                        # Several charts filter each other: check the first, middle and last
                        # member of each, and clearing.
                        elements = [elements[0], elements[len(elements) // 2], elements[-1]]
                    # Each controlling chart starts from the dashboard as opened.
                    new_session()
                    for element in [*elements, None]:
                        value = element["formValues"][0] if element else None
                        selected = [element] if element else category["elements"]
                        expression = {
                            "operator": "Or",
                            "operands": [
                                {
                                    "operator": "In",
                                    "operands": [
                                        {
                                            "type": "attribute",
                                            "id": category["id"],
                                            "name": category["name"],
                                        },
                                        {
                                            "type": "elements",
                                            "elements": [
                                                {
                                                    "id": member["id"],
                                                    "name": member["formValues"][0],
                                                }
                                                for member in selected
                                            ],
                                        },
                                    ],
                                }
                            ],
                        }
                        if element:
                            apply_selection(
                                [
                                    {
                                        "visualizationKey": selector["visualizationKey"],
                                        "currentSelection": {
                                            "selectionStatus": "included",
                                            "expression": expression,
                                        },
                                    }
                                ]
                            )
                        else:
                            # Cleared, as Tableau shows all. The filter API accepts only
                            # element selections (every member still filters when the
                            # chart keeps only some), so a new session, which opens with
                            # nothing selected, stands for the cleared dashboard.
                            new_session()
                        checks = {}
                        for chart in plan["charts"]:
                            name = chart["title"]
                            chosen = (
                                (attr["column"], value, controller["grain"])
                                if value is not None and name != title and name in targets_by_title
                                else None
                            )
                            checks[name] = checked(chart, chosen)[1]
                        case = value if element else "all_members"
                        if len(plan["filters"]) > 1:
                            case = f"{title}: {case}"
                        selections[case] = {
                            "passed": all(check["passed"] for check in checks.values()),
                            "visuals": checks,
                        }
                        print(
                            "Dashboard action",
                            case,
                            selections[case]["passed"],
                            flush=True,
                        )
    finally:
        conn.close()
    passed = bool(results) and all(result["passed"] for result in results.values())
    report = {
        "dashboard_id": did,
        "source_sha256": plan["source_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "passed": passed,
        "visuals": results,
        "opening_selections": opening_selections,
    }
    write(root / "default-values.json", report)
    if check_actions:
        report["actions"] = selections
        report["action_checks_passed"] = bool(selections) and all(
            case["passed"] for case in selections.values()
        )
        write(root / "action-checks.json", report)
    validation = root / "validation"
    validation.mkdir(exist_ok=True)
    write(validation / "reconciliation.json", report)
    state["chart_mappings"] = [
        {
            "source_worksheet": chart["source_worksheet"],
            "target_visualization_key": charts[chart["title"]][1]["key"],
            "metric_id": chart["metric_id"],
        }
        for chart in plan["charts"]
        if results[chart["title"]]["passed"]
    ]
    write(root / "dashboard.json", state)
    return 0 if passed and (not check_actions or report["action_checks_passed"]) else 2

"""Read actual persisted visualization data through public Strategy APIs."""

from stc_migration.adapters.strategy.query import canonical_frame
from stc_migration.adapters.strategy.dashboard import GridDeployment


def query_charts(worker, key):
    plan, state = worker.plan, worker.state
    did = state["dashboard_id"]
    report = worker.request(
        "get",
        f"/api/model/reports/{state['report_id']}",
        {200},
        params={"showExpressionAs": "tree"},
        timeout=120,
    ).json()
    worker.bind_report(report)
    definition = worker.request(
        "get", f"/api/v2/dossiers/{did}/definition", {200}, timeout=120
    ).json()
    worker.save("chart_definition.json", definition)
    if {d["id"] for d in definition["datasets"]} != {state["report_id"]}:
        raise ValueError("Chart dashboard dataset differs from plan")
    visuals = []
    for chapter in definition["chapters"]:
        if chapter.get("filters"):
            raise ValueError("Filtered chart context is outside this profile")
        for page in chapter["pages"]:
            for viz in page.get("visualizations", []):
                visuals.append((chapter["key"], viz))
    expected = [c["title"] for c in plan["charts"]]
    if len(visuals) != len(expected) or {v["name"] for _, v in visuals} != set(expected):
        raise ValueError("Saved dashboard chart names/count differ from source plan")
    instance = worker.request(
        "post", f"/api/dossiers/{did}/instances", {201}, json={}, timeout=180
    ).json()["mid"]
    frame = None
    types = {}
    mappings = []
    for chart in plan["charts"]:
        chapter, viz = next((ch, v) for ch, v in visuals if v["name"] == chart["title"])
        expected = {"pie": "pie_chart", "grid": "grid"}.get(chart.get("visualization"), "bar_chart")
        if viz.get("visualizationType") != expected:
            raise ValueError(f"Saved visualization is not a native {expected.replace('_', ' ')}")
        metric = next(
            m for m in state["report_metrics"] if m["source_id"] == chart["metric_source_id"]
        )
        path = f"/api/v2/dossiers/{did}/instances/{instance}/chapters/{chapter}/visualizations/{viz['key']}"
        data = worker.request("get", path, {200}, params={"limit": 1000}, timeout=180).json()
        worker.save("chart_" + viz["key"] + ".json", data)
        current = canonical_frame(data, state["report_attribute"], [metric], key)
        types.update(current.attrs["strategy_metric_types"])
        if current[key].duplicated().any():
            raise ValueError("Chart contains duplicate business keys")
        if frame is None:
            frame = current
        else:
            frame = frame.merge(current, on=key, how="outer", validate="one_to_one", indicator=True)
            if not frame["_merge"].eq("both").all():
                raise ValueError("Charts contain different business key sets")
            frame = frame.drop(columns=["_merge"])
        mappings.append(
            {
                "source_worksheet": chart["source_worksheet"],
                "target_visualization_key": viz["key"],
                "source_metric_id": chart["metric_source_id"],
                "source_attribute_id": plan.get("attribute", {}).get("source_id"),
                "target_attribute_id": state["report_attribute"]["id"],
                "target_name": viz["name"],
                "metric_id": metric["id"],
                "visualization_type": viz["visualizationType"],
            }
        )
    frame.attrs["strategy_metric_types"] = types
    state["chart_mappings"] = mappings
    state["fresh_session_reopened"] = True
    worker.checkpoint()
    return frame

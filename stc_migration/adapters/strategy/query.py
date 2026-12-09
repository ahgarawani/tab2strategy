"""Query a committed live model using the published cube-instance REST contract."""

import json
from pathlib import Path
import time
from stc_migration.domain.reconciliation import normalize_null_key
from stc_migration.adapters.strategy.model import GUID, require


# The most groups read for one comparison column.
MAX_ROWS = 200_000


def query_model(conn, deployment, group_column, output):
    if not deployment["committed"]:
        raise ValueError("A committed model is required")
    mid = deployment["model_id"]
    attribute = next(a for a in deployment["attributes"] if a["column"] == group_column)
    metrics = deployment["metrics"]
    if not metrics or not all(
        GUID.fullmatch(x) for x in [mid, attribute["id"]] + [m["id"] for m in metrics]
    ):
        raise ValueError("Valid deployed semantic object IDs required")
    body = {
        "requestedObjects": {
            "attributes": [{"id": attribute["id"], "name": attribute["name"]}],
            "metrics": [{"id": m["id"], "name": m["name"]} for m in metrics],
        }
    }
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    (out / "query_request.json").write_text(json.dumps(body, indent=2) + "\n")
    endpoint = f"/api/v2/cubes/{mid}/instances"
    response = conn.post(endpoint=endpoint, json=body, params={"limit": 1000}, timeout=180)
    if response.status_code not in {200, 202}:
        try:
            (out / "query_error.json").write_text(json.dumps(response.json(), indent=2) + "\n")
        except ValueError:
            pass
    require(response, {200, 202})
    result = response.json()
    deadline = time.monotonic() + 300
    while response.status_code == 202:
        if time.monotonic() >= deadline:
            raise TimeoutError("Model execution did not finish within 300 seconds")
        time.sleep(2)
        response = require(
            conn.get(
                endpoint=endpoint + "/" + result["instanceId"], params={"limit": 1000}, timeout=30
            ),
            {200, 202},
        )
        result = response.json()
    if "data" not in result:
        # A live model answers the request with its instance only; the rows come from
        # reading that instance.
        result = require(
            conn.get(
                endpoint=endpoint + "/" + result["instanceId"], params={"limit": 1000}, timeout=180
            ),
            {200},
        ).json()
    paging = result.get("data", {}).get("paging", {})
    if 0 < paging.get("current", 0) < paging.get("total", 0) <= MAX_ROWS:
        # More groups than one page: read them all at once, so every group is compared.
        result = require(
            conn.get(
                endpoint=endpoint + "/" + result["instanceId"],
                params={"offset": 0, "limit": paging["total"]},
                timeout=600,
            ),
            {200},
        ).json()
    (out / "query_response.json").write_text(json.dumps(result, indent=2) + "\n")
    return canonical_frame(result, attribute, metrics, group_column)


def canonical_frame(result, attribute, metrics, group_column):
    paging = result["data"]["paging"]
    if paging["offset"] != 0 or paging["current"] != paging["total"] or paging["total"] <= 0:
        raise ValueError("Only complete, nonempty result sets can be reconciled")
    grid = result["definition"]["grid"]
    returned_attributes = [
        x for axis in ("rows", "columns") for x in grid[axis] if x.get("type") == "attribute"
    ]
    returned_metrics = [
        m
        for axis in ("rows", "columns")
        for x in grid[axis]
        if x.get("type") == "templateMetrics"
        for m in x["elements"]
    ]
    if {x["id"] for x in returned_attributes} != {attribute["id"]} or {
        x["id"] for x in returned_metrics
    } != {m["id"] for m in metrics}:
        raise ValueError("Result semantic object IDs differ from the requested objects")
    numeric_types = {
        "integer",
        "int64",
        "long",
        "short",
        "unsigned",
        "numeric",
        "decimal",
        "real",
        "float",
        "double",
        "double_double",
    }
    if any(str(m.get("dataType", "")).casefold() not in numeric_types for m in returned_metrics):
        raise ValueError("Strategy returned nonnumeric metric metadata")
    # A vertical single-metric bar returns category elements across columns.
    # The SDK's cube parser assumes a row category and cannot decode this shape.
    # Accept only the observed complete topology; headers must cover every member
    # exactly once, with no unrequested metric or hidden row axis.
    if (
        not grid["rows"]
        and len(grid["columns"]) == 2
        and grid["columns"][0].get("type") == "attribute"
    ):
        from decimal import Decimal
        import pandas as pd

        category, measure = grid["columns"]
        elements = category.get("elements", [])
        headers = result["data"]["headers"]
        values = result["data"]["metricValues"]["raw"]
        if (
            len(metrics) != 1
            or measure.get("type") != "templateMetrics"
            or len(measure["elements"]) != 1
            or len(category.get("forms", [])) != 1
            or grid.get("metricsPosition") != {"axis": "columns", "index": 1}
            or paging["total"] != 1
            or headers.get("rows") != []
            or len(headers.get("columns", [])) != 2
            or not elements
            or len(headers["columns"][0]) != len(elements)
            or any(type(i) is not int for axis in headers["columns"] for i in axis)
            or sorted(headers["columns"][0]) != list(range(len(elements)))
            or headers["columns"][1] != [0] * len(elements)
            or len(values) != 1
            or len(values[0]) != len(elements)
            or any(len(e.get("formValues", [])) != 1 for e in elements)
        ):
            raise ValueError("Unsupported or incomplete column-category chart response")
        frame = pd.DataFrame(
            {
                group_column: [elements[i]["formValues"][0] for i in headers["columns"][0]],
                metrics[0]["name"]: [None if v is None else Decimal(str(v)) for v in values[0]],
            }
        )
        frame.attrs["strategy_metric_types"] = {m["name"]: m["dataType"] for m in returned_metrics}
        return frame
    # Same parser used by official SDK Cube.to_dataframe; SDK version is pinned.
    from mstrio.utils.parser import Parser

    parser = Parser(response=result, parse_cube=True)
    parser.parse(result)
    frame = parser.dataframe
    names = [attribute["name"]] + [m["name"] for m in metrics]
    if set(frame.columns) != set(names) or len(frame) != paging["total"]:
        raise ValueError("Result columns/row count do not match requested semantic objects")
    canonical = frame[names].rename(columns={attribute["name"]: group_column})
    canonical.attrs["strategy_metric_types"] = {m["name"]: m["dataType"] for m in returned_metrics}
    return canonical

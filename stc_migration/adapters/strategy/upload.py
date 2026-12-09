"""Upload a packaged workbook's extract straight to Strategy as an in-memory dataset.

The third way to serve a workbook's data, after a Mosaic model loaded into memory
and a live one: the extract rows go to Strategy over HTTPS through its push-data API
(the upload sessions mstrio's SuperCube wraps). No warehouse and no SDS agent are
involved, so it suits workbooks whose data is a Tableau extract. The result is a
dataset (a Super Cube), not a Mosaic model: Strategy's public pipeline API only
imports files from a URL, so a Mosaic model cannot be fed by an upload yet.

Each column becomes an attribute or a metric. Strategy sums a metric by default; the
workbook's calculated fields are not added to an uploaded dataset. The check reads
totals back from Strategy, grouped by a few category columns, and compares them with
the same totals computed from the extract rows.
"""

from decimal import Decimal
from hashlib import sha256
import json

REVISION = "extract-upload-v1"
NUMERIC = ("BIG_INT", "SMALL_INT", "INT", "OID", "DOUBLE", "FLOAT", "NUMERIC")
DATES = ("DATE", "TIMESTAMP", "TIMESTAMP_TZ")
TEXT = ("TEXT", "VARCHAR", "CHAR")
# Numbers that place a row rather than measure it: kept as attributes.
COORDINATES = ("latitude", "longitude", "lat", "lon", "lng")
# Category columns compared by default, and the most groups one may have.
DEFAULT_GROUPS = 2
MAX_GROUPS = 10_000
# Rows sent per upload request: one request must finish within the connection's
# 30-second timeout.
CHUNK_ROWS = 20_000
UPLOAD_ATTEMPTS = 3


def column_role(column):
    """metric for a measure, attribute for everything else."""
    name = column["name"].casefold()
    coordinate = any(name == c or name.endswith("_" + c) for c in COORDINATES)
    return "metric" if column["hyper_type"] in NUMERIC and not coordinate else "attribute"


def make_plan(extract_table, source_sha256, folder_id, label):
    """What uploading one extract table creates: a dataset of its columns."""
    columns = [
        {
            "remote": c["remote"],
            "name": c["name"],
            "hyper_type": c["hyper_type"],
            "role": column_role(c),
        }
        for c in extract_table["columns"]
    ]
    plan = {
        "adapter_revision": REVISION,
        "serve_mode": "upload",
        "source_sha256": source_sha256,
        "file": extract_table["file"],
        "hyper_schema": extract_table["hyper_schema"],
        "hyper_table": extract_table["hyper_table"],
        "table": extract_table["table"],
        "rows": extract_table["rows"],
        "columns": columns,
    }
    # The fingerprint leaves out the Strategy folder, so an offline preview matches it.
    digest = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan.update(
        plan_sha256=digest,
        name=f"{label} {extract_table['table']} upload {digest[:8]}",
        folder_id=folder_id,
    )
    return plan


def extract_frame(get, plan):
    """The extract rows as a pandas DataFrame, typed for upload: numbers as floats,
    dates as datetimes, everything else as text."""
    import pandas as pd
    from tableauhyperapi import Name, TableName

    parts = []
    for c in plan["columns"]:
        kind = "DOUBLE PRECISION" if c["hyper_type"] in NUMERIC else "TEXT"
        parts.append(f"CAST({Name(c['remote'])} AS {kind})")
    query = f"SELECT {', '.join(parts)} FROM {TableName(plan['hyper_schema'], plan['hyper_table'])}"
    with get(plan["file"]).execute_query(query) as result:
        frame = pd.DataFrame(list(result), columns=[c["name"] for c in plan["columns"]])
    for c in plan["columns"]:
        if c["hyper_type"] in DATES:
            frame[c["name"]] = pd.to_datetime(frame[c["name"]])
        elif c["hyper_type"] in NUMERIC:
            frame[c["name"]] = frame[c["name"]].astype("float64")
    if len(frame) != plan["rows"]:
        raise ValueError(f"Read {len(frame)} rows from the extract; it holds {plan['rows']}")
    return frame


def choose_groups(frame, plan, groups=None):
    """Category columns to compare totals by: the ones asked for, or the text
    attributes with the fewest values (at least two, no empty values)."""
    text = [
        c["name"] for c in plan["columns"] if c["role"] == "attribute" and c["hyper_type"] in TEXT
    ]
    if groups:
        unknown = sorted(set(groups) - set(text))
        if unknown:
            raise ValueError(f"Not a text column of {plan['table']}: {', '.join(unknown)}")
        return list(groups)
    candidates = []
    for name in text:
        column = frame[name]
        values = column.nunique(dropna=False)
        if column.isna().any() or not 2 <= values <= MAX_GROUPS:
            continue
        candidates.append((values, name))
    return [name for _, name in sorted(candidates)[:DEFAULT_GROUPS]]


def expected_totals(frame, metrics, group):
    """{group value: {metric: total}} from the extract rows."""
    totals = frame.groupby(group, dropna=False)[metrics].sum(min_count=1)
    return {
        key: {m: (None if value != value else value) for m, value in row.items()}
        for key, row in totals.to_dict("index").items()
    }


def compare_totals(actual, expected, metrics):
    """Mismatched metrics per group, and the groups only one side has."""
    from stc_migration.adapters.strategy.onboarded_metrics import equivalent

    mismatches = {}
    for key in actual.keys() & expected.keys():
        wrong = [
            m for m in metrics if not equivalent(actual[key].get(m), expected[key].get(m), False)
        ]
        if wrong:
            mismatches[str(key)] = wrong
    return {
        "groups": len(expected),
        "mismatches": mismatches,
        "group_differences": sorted(str(k) for k in actual.keys() ^ expected.keys()),
    }


def upload(conn, frame, plan, state, record, progress=print):
    """Create the dataset, or reuse the one a stopped upload created, and push the rows.

    The new dataset's ID goes to record() before any row is sent, so a stopped upload
    is resumed into it rather than leaving a dataset nothing knows about. Each chunk is
    a request bounded by the connection's timeout, so chunks are small, and a failed
    push is sent again whole (the table is replaced, never appended).
    """
    from mstrio.project_objects.datasets import SuperCube

    metrics = [c["name"] for c in plan["columns"] if c["role"] == "metric"]
    attributes = [c["name"] for c in plan["columns"] if c["role"] == "attribute"]

    def with_table(cube):
        cube.add_table(
            name=plan["table"],
            data_frame=frame,
            update_policy="replace",
            to_metric=metrics,
            to_attribute=attributes,
        )
        return cube

    if not state.get("cube_id"):
        cube = with_table(SuperCube(connection=conn, name=plan["name"], progress_bar=False))
        cube.create(folder_id=plan["folder_id"], auto_upload=False, auto_publish=False)
        record(cube.id)
        progress(f"Created dataset {cube.id}.")
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        cube = with_table(SuperCube(connection=conn, id=state["cube_id"], progress_bar=False))
        progress(f"Uploading {len(frame)} rows into dataset {cube.id} (attempt {attempt})…")
        try:
            cube.update(chunksize=CHUNK_ROWS, auto_publish=True)
            return cube.id
        except Exception as error:  # network errors come from several libraries
            if attempt == UPLOAD_ATTEMPTS:
                raise
            progress(f"The upload stopped ({type(error).__name__}); sending the rows again.")


def loaded(conn, cube_id):
    """Whether Strategy has published the dataset and holds it in memory."""
    from stc_migration.adapters.strategy.model import require

    info = require(conn.get(endpoint="/api/cubes", params={"id": cube_id}), {200}).json()
    cube = (info.get("cubesInfos") or [info])[0]
    return bool(cube.get("size")) and not cube.get("status", 0) & 1, cube


def cube_totals(conn, cube_id, group, metrics, output=None):
    """{group value: {metric: total}} as Strategy reports them."""
    from stc_migration.adapters.strategy.model import require
    from stc_migration.adapters.strategy.query import MAX_ROWS, canonical_frame

    definition = require(conn.get(endpoint=f"/api/v2/cubes/{cube_id}"), {200}).json()
    available = definition["definition"]["availableObjects"]
    attribute = next(a for a in available["attributes"] if a["name"] == group)
    by_name = {m["name"]: m for m in available["metrics"]}
    missing = [m for m in metrics if m not in by_name]
    if missing:
        raise ValueError(f"The dataset has no metric {', '.join(missing)}")
    chosen = [{"id": by_name[m]["id"], "name": m} for m in metrics]
    endpoint = f"/api/v2/cubes/{cube_id}/instances"
    result = require(
        conn.post(
            endpoint=endpoint,
            json={
                "requestedObjects": {
                    "attributes": [{"id": attribute["id"]}],
                    "metrics": [{"id": m["id"]} for m in chosen],
                }
            },
            params={"limit": MAX_ROWS},
            timeout=600,
        ),
        {200, 201, 202},
    ).json()
    paging = result.get("data", {}).get("paging", {})
    if "data" not in result or paging.get("current", 0) < paging.get("total", 0):
        result = require(
            conn.get(
                endpoint=f"{endpoint}/{result['instanceId']}",
                params={"offset": 0, "limit": MAX_ROWS},
                timeout=600,
            ),
            {200},
        ).json()
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        (output / f"totals-{group}.json").write_text(json.dumps(result, indent=2) + "\n")
    frame = canonical_frame(result, {"id": attribute["id"], "name": group}, chosen, "group")
    return {
        row["group"]: {m: (None if row[m] is None else Decimal(str(row[m]))) for m in metrics}
        for row in frame.to_dict("records")
    }

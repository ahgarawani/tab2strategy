"""Source-derived Mosaic deployment using public modeling/workspace REST APIs."""

from hashlib import sha256
from datetime import datetime, timezone
import json
import re
import time
from pathlib import Path

from stc_migration.domain.workbook import normalize
from stc_migration.adapters.translation.semantic_compiler import compile_workbook
from stc_migration.domain.formulas import AGGREGATE, CONDITIONAL_RATIO, IDENTIFIER
from stc_migration.adapters.tableau.workbook_xml import parse_workbook
from stc_migration.adapters.strategy.model import GUID

REVISION = "mosaic-postgres-applyagg-v2"
IN_MEMORY_REVISION = "mosaic-in-memory-count-v1"


# How a Mosaic model serves data: loaded into Strategy's memory, or queried live.
SERVE_MODES = ("in_memory", "connect_live")


def guard_existing_plan(output, plan):
    """Never overwrite another revision's target IDs or uncertain outcomes."""
    journal = Path(output) / "deployment.json"
    if journal.exists() and json.loads(journal.read_text())["plan_sha256"] != plan["plan_sha256"]:
        raise ValueError("Output contains another deployment plan; use a new output directory")


def plan_model(
    source_path,
    datasource_id,
    folder_id,
    serve_mode="connect_live",
    naming_overrides=None,
    experimental_numeric=False,
):
    """Plan the Mosaic model for a workbook, without contacting Strategy.

    Lists one attribute per physical column and one metric per calculation that
    both compile_workbook and this target can convert. Metrics Strategy has not
    been verified to compute correctly go to `exceptions` with a reason. With
    serve_mode "in_memory" (a cached model) only COUNT of a text column is
    accepted today.

    The plan's SHA-256 (`plan_sha256`) identifies it: the model name contains it,
    and later stages refuse to mix objects from different plans.
    `naming_overrides` applies approved metric names from a review overlay.
    """
    if serve_mode not in ("connect_live", "in_memory"):
        raise ValueError("Unsupported serve mode")
    if not all(GUID.fullmatch(v) for v in (datasource_id, folder_id)):
        raise ValueError("Explicit datasource/folder IDs required")
    wb = normalize(parse_workbook(source_path))
    candidate, mappings, report = compile_workbook(wb, "PG_STC_POC")
    if not candidate:
        raise ValueError("No supported semantic candidates")
    source = wb.sources[0]
    namespace, table = source.table.split(".")
    attrs = [
        {
            "source_id": f.id,
            "column": f.source_name.strip("[]"),
            "name": "src_" + f.source_name.strip("[]"),
            "datatype": f.datatype,
        }
        for f in wb.fields
        if not f.formula and IDENTIFIER.fullmatch(f.source_name.strip("[]"))
    ]
    by_column = {a["column"]: a for a in attrs}
    by_id = {f.id: f for f in wb.fields}
    metrics = []
    target_exceptions = []
    for mapping in mappings:
        if mapping["status"] != "candidate":
            continue
        f = by_id[mapping["source_id"]]
        agg = AGGREGATE.fullmatch(f.formula.strip())
        ratio = CONDITIONAL_RATIO.fullmatch(f.formula.strip())
        if agg:
            op, ref = agg.groups()
            if op.upper() != "COUNT" and not (
                experimental_numeric and serve_mode == "connect_live"
            ):
                target_exceptions.append(
                    {
                        **mapping,
                        "status": "target_manual_review",
                        "reason": "Target precision/type handling for this aggregate is not yet verified",
                    }
                )
                continue
            target_type = (
                {"type": "int64", "precision": 0, "scale": 0}
                if op.upper() == "COUNT"
                else {"type": "numeric", "precision": 38, "scale": 12}
            )
            sql = f"{op.upper()}(#0)"
            refs = [ref]
            if serve_mode == "in_memory" and by_column[ref]["datatype"] != "string":
                target_exceptions.append(
                    {
                        **mapping,
                        "status": "target_manual_review",
                        "reason": "Cached native COUNT is verified only for physical text inputs",
                    }
                )
                continue
        elif ratio:
            if serve_mode == "in_memory":
                target_exceptions.append(
                    {
                        **mapping,
                        "status": "target_manual_review",
                        "reason": "Cached ApplyAgg returned NULL in vendor contract; native conditional aggregation is not verified",
                    }
                )
                continue
            category, literal, key = ratio.groups()
            target_type = {"type": "numeric", "precision": 38, "scale": 20}
            if any(ord(c) < 32 for c in literal) or "#" in literal or "\\" in literal:
                raise ValueError("Target pass-through literal needs explicit escaping support")
            literal = literal.replace("'", "''")
            sql = f"1.0 * SUM(CASE WHEN #0 = '{literal}' THEN 1 ELSE 0 END) / NULLIF(COUNT(#1), 0)"
            refs = [category, key]
        else:
            raise ValueError("Candidate has no target conversion rule")
        arguments = ", ".join("[" + by_column[r]["name"] + "]@ID" for r in refs)
        formula = (
            "NullToZero(Count<Distinct=False>(" + arguments + "))"
            if serve_mode == "in_memory"
            else 'ApplyAgg("' + sql + '", ' + arguments + ")"
        )
        caption = mapping["caption"]
        if not caption or len(caption) > 128 or any(ord(c) < 32 for c in caption):
            raise ValueError("Metric caption requires explicit target naming policy")
        name = (
            caption
            if sum(m["caption"] == caption for m in mappings) == 1
            else caption + "_" + f.id[-8:]
        )
        metrics.append(
            {
                **mapping,
                "name": name,
                "formula": formula,
                "source_formula": f.formula,
                "sql_dialect": "Strategy analytical engine"
                if serve_mode == "in_memory"
                else "PostgreSQL",
                "target_data_type": target_type,
                "status": "planned",
            }
        )
    if naming_overrides is not None and (
        naming_overrides.get("schema_version") != 1
        or not isinstance(naming_overrides.get("target_names"), dict)
    ):
        raise ValueError(
            "Approved naming overlay must use schema version 1 and a target-name mapping"
        )
    override_names = (naming_overrides or {}).get("target_names", {})
    used = {}
    for metric in metrics:
        if metric["source_id"] in override_names:
            name = override_names[metric["source_id"]]
            if not isinstance(name, str) or not re.fullmatch(
                r"[A-Za-z][A-Za-z0-9 _-]{0,127}", name
            ):
                raise ValueError("Invalid approved target metric name")
            metric["name"] = name
            used[metric["source_id"]] = name
    if len({m["name"] for m in metrics}) != len(metrics):
        raise ValueError("Approved names collide inside target model")
    revision = IN_MEMORY_REVISION if serve_mode == "in_memory" else REVISION
    payload = {
        "adapter_revision": revision,
        "source_sha256": wb.source_sha256,
        "datasource_id": datasource_id,
        "folder_id": folder_id,
        "namespace": namespace,
        "table": table,
        "attributes": attrs,
        "metrics": metrics,
        "exceptions": [m for m in mappings if m["status"] != "candidate"]
        + target_exceptions
        + report["operations"],
    }
    if serve_mode != "connect_live":
        payload["serve_mode"] = serve_mode
    if used:
        payload["approved_naming_overrides"] = used
    if experimental_numeric:
        payload["experimental_numeric"] = True
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    payload["plan_sha256"] = digest
    payload["name"] = "STC_Migration_" + wb.source_sha256[:12] + "_" + digest[:8]
    payload["description"] = f"{revision}; source={wb.source_sha256}; plan={digest}"
    return payload


# Loading a table into memory through SDS took over five minutes for 80,000 rows
# (Strategy Cloud, December 2026); larger tables take longer. Strategy keeps
# publishing while this waits, so the wait is generous.
PUBLISH_TIMEOUT = 3600
# A load whose wait ended (timed out, or the run was cut off) may still be running.
RESUMABLE = ("timed_out_outcome_unknown", "requested_not_verified")


class Deployment:
    """Journal every completed action; clean up temporary changesets/workspaces."""

    def __init__(self, conn, plan, output):
        self.conn, self.plan, self.output = conn, plan, Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.state = {
            "plan_sha256": plan["plan_sha256"],
            "source_sha256": plan["source_sha256"],
            "steps": [],
            "committed": False,
            "published": False,
            "attributes": [],
            "metrics": [],
            "exceptions": plan["exceptions"],
        }
        self.save("plan.json", plan)

    def save(self, name, value):
        """Write a JSON file into the output folder, replacing it in one step so a
        crash never leaves a half-written file.
        """
        temp = self.output / (name + ".tmp")
        temp.write_text(json.dumps(value, indent=2) + "\n")
        temp.replace(self.output / name)

    def checkpoint(self):
        """Save the journal (deployment.json) as it is now."""
        self.save("deployment.json", self.state)

    def request(self, method, endpoint, expected, **kwargs):
        """Make one Strategy REST call and journal it.

        The call is recorded as pending before it is sent and updated afterwards. If
        the call fails without an answer the outcome is marked unknown, because
        Strategy may still have done it; recovery checks that before retrying.
        """
        event = {
            "method": method,
            "endpoint": endpoint,
            "status": "pending",
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        self.state["steps"].append(event)
        self.checkpoint()
        try:
            response = getattr(self.conn, method)(endpoint=endpoint, **kwargs)
        except Exception as exc:
            event.update(status="outcome_unknown", error_type=type(exc).__name__)
            self.checkpoint()
            raise
        event.update(status="received", http_status=response.status_code)
        self.checkpoint()
        if response.status_code not in expected:
            # Only modeling/workspace object requests pass here, never login calls.
            try:
                self.save("last_vendor_error.json", response.json())
            except ValueError:
                pass
            raise RuntimeError(f"{method} {endpoint}: HTTP {response.status_code}")
        return response

    def build(self, commit=False, pipeline_cache=None):
        """Create the Mosaic model in Strategy as planned.

        Steps: a temporary workspace and data pipeline to import the table (or a
        cached pipeline definition), a changeset, the model, its table, one
        attribute per column and one metric per planned metric. Nothing is visible
        to others until the changeset is committed, which happens only with
        `commit`. The temporary changeset and workspace are always deleted, even
        after an error.
        """
        p = self.plan
        changeset = workspace = None
        primary_error = None
        try:
            if pipeline_cache is not None:
                cache = Path(pipeline_cache)
                previous = json.loads((cache / "plan.json").read_text())
                if any(
                    previous[k] != p[k]
                    for k in ("source_sha256", "datasource_id", "namespace", "table")
                ):
                    raise ValueError("Pipeline cache does not match this source binding")
                definition = json.loads((cache / "pipeline.json").read_text())
                children = definition["rootTable"]["children"]
                if len(children) != 1:
                    raise ValueError("Pipeline cache must contain one direct source")
                source = children[0]["importSource"]
                if (
                    source["dataSourceId"] != p["datasource_id"]
                    or source["namespace"] != p["namespace"]
                    or source["tableName"] != p["table"]
                    or source["type"] != "single_table"
                    or source.get("filterString")
                    or source.get("sql")
                ):
                    raise ValueError("Pipeline cache has a different or filtered source")
                self.state["pipeline_cache_reused"] = True
                self.save("pipeline.json", definition)
            else:
                workspace = self.request(
                    "post", "/api/dataServer/workspaces", {201}, json={"name": p["name"]}
                ).json()["id"]
                self.state["workspace_id"] = workspace
                path = f"/api/dataServer/workspaces/{workspace}/pipelines"
                pipeline = self.request("post", path, {201}, json={}).json()["id"]
                self.request(
                    "post",
                    path + f"/{pipeline}/tables",
                    {201},
                    json={
                        "name": p["table"],
                        "type": "source",
                        "importSource": {
                            "dataSourceId": p["datasource_id"],
                            "type": "single_table",
                            "namespace": p["namespace"],
                            "tableName": p["table"],
                        },
                    },
                    timeout=180,
                )
                definition = self.request("get", path + f"/{pipeline}", {200}).json()
                self.save("pipeline.json", definition)
            changeset = self.request(
                "post", "/api/model/changesets", {201}, params={"schemaEdit": "true"}
            ).json()["id"]
            self.state["changeset_id"] = changeset
            headers = {"X-MSTR-MS-Changeset": changeset}
            model = self.request(
                "post",
                "/api/model/dataModels",
                {201},
                headers=headers,
                json={
                    "information": {
                        "name": p["name"],
                        "description": p["description"],
                        "destinationFolderId": p["folder_id"],
                    },
                    "dataServeMode": p.get("serve_mode", "connect_live"),
                    "autoJoin": False,
                    "enableAutoHierarchyRelationships": False,
                },
            ).json()
            model_id = model["information"]["objectId"]
            self.state["model_id"] = model_id
            base = f"/api/model/dataModels/{model_id}"
            table = self.request(
                "post",
                base + "/tables",
                {201},
                headers=headers,
                json={
                    "information": {"name": p["table"]},
                    "physicalTable": {"type": "pipeline", "pipeline": json.dumps(definition)},
                },
            ).json()
            self.save("table.json", table)
            tid = table["information"]["objectId"]
            self.state["table_id"] = tid
            columns = {
                c["columnName"]: c["information"]["objectId"]
                for c in table["physicalTable"]["columns"]
            }
            for attr in p["attributes"]:
                ref = {"objectId": tid, "subType": "logical_table"}
                form = {
                    "name": "ID",
                    "displayFormat": "date"
                    if attr["datatype"] in ("date", "datetime")
                    else (
                        "number" if attr["datatype"] in ("integer", "real", "decimal") else "text"
                    ),
                    "expressions": [
                        {
                            "expression": {
                                "tree": {
                                    "objectId": columns[attr["column"]],
                                    "type": "column_reference",
                                }
                            },
                            "tables": [ref],
                        }
                    ],
                    "semanticRole": "fixed",
                }
                body = {
                    "information": {"name": attr["name"], "description": attr["source_id"]},
                    "forms": [form],
                    "keyForm": {"name": "ID"},
                    "displays": {
                        "reportDisplays": [{"name": "ID"}],
                        "browseDisplays": [{"name": "ID"}],
                    },
                    "autoDetectLookupTable": False,
                    "attributeLookupTable": ref,
                }
                actual = self.request(
                    "post", base + "/attributes", {201}, headers=headers, json=body
                ).json()
                self.state["attributes"].append({**attr, "id": actual["information"]["objectId"]})
                self.checkpoint()
            for metric in p["metrics"]:
                body = {
                    "dataType": metric["target_data_type"],
                    "information": {
                        "subType": "metric",
                        "name": metric["name"],
                        "description": metric["caption"] + "; " + metric["source_id"],
                    },
                    "expression": {
                        "tokens": [
                            {
                                "value": metric["formula"],
                                "type": "unknown",
                                "level": "client",
                                "state": "initial",
                            },
                            {"state": "initial", "value": "", "type": "end_of_text"},
                        ]
                    },
                }
                actual = self.request(
                    "post",
                    base + "/metrics",
                    {201},
                    headers=headers,
                    params={"showExpressionAs": "tree"},
                    json=body,
                ).json()
                if actual.get("dataType") != metric["target_data_type"]:
                    raise ValueError("Strategy did not retain the requested numeric metric type")
                self.save(metric["target_candidate_name"] + ".json", actual)
                self.state["metrics"].append(
                    {
                        **metric,
                        "id": actual["information"]["objectId"],
                        "status": "created_uncommitted",
                    }
                )
                self.checkpoint()
            if commit:
                self.state["commit_requested"] = True
                self.checkpoint()
                self.request(
                    "post", f"/api/model/changesets/{changeset}/commit", {201}, headers=headers
                )
                self.state["committed"] = True
                self.state["publication_status"] = (
                    "not_applicable_connect_live"
                    if p.get("serve_mode", "connect_live") == "connect_live"
                    else "not_published"
                )
                for metric in self.state["metrics"]:
                    metric["status"] = "committed_not_executed"
                self.checkpoint()
        except Exception as exc:
            primary_error = exc
            self.state["error_type"] = type(exc).__name__
            self.state["error"] = str(exc)
            raise
        finally:
            cleanup_errors = []
            for label, resource, endpoint in [
                ("changeset", changeset, f"/api/model/changesets/{changeset}"),
                ("workspace", workspace, f"/api/dataServer/workspaces/{workspace}"),
            ]:
                if resource:
                    try:
                        response = self.conn.delete(endpoint=endpoint)
                        self.state[label + "_cleanup_http"] = response.status_code
                        if response.status_code not in (204, 404):
                            cleanup_errors.append(label)
                    except Exception as exc:
                        self.state[label + "_cleanup_error"] = type(exc).__name__
                        cleanup_errors.append(label)
            self.state["cleanup_complete"] = not cleanup_errors
            self.checkpoint()
            if cleanup_errors and primary_error is None:
                raise RuntimeError(
                    "Temporary resource cleanup incomplete; inspect deployment journal"
                )
        return self.state

    def wait_for_loaded_cube(self, timeout=None, poll_interval=2):
        """Wait, from any session, until Strategy reports the model's data loaded."""
        mid = self.state["model_id"]
        self.state["publication_waited_on_cube"] = (
            self.state.get("publication_waited_on_cube", 0) + 1
        )
        self.checkpoint()
        deadline = time.monotonic() + (timeout or PUBLISH_TIMEOUT)
        while True:
            infos = self.request("get", f"/api/cubes?id={mid}", {200}).json()
            info = (infos.get("cubesInfos") or [{}])[0]
            self.save("cube_status.json", info)
            if cube_loaded(info, self.state.get("publication_requested_at")):
                self.state.update(published=True, publication_status="cube_reports_loaded")
                self.checkpoint()
                return
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "Model publication is still running in Strategy; apply again to keep "
                    "waiting for it. If Strategy is no longer loading it, remove "
                    "publication_instance_id from its deployment.json to load it again."
                )
            time.sleep(max(poll_interval, 0))

    def publish(self, timeout=None, poll_interval=2):
        """Load the data into a cached (in-memory) model and wait until Strategy reports
        it complete, failed or `timeout` seconds pass. Live-connected models need no
        publication.
        """
        if not self.state["committed"]:
            raise ValueError("Cannot activate an uncommitted model")
        if self.plan.get("serve_mode", "connect_live") == "connect_live":
            # Nothing to load: the model is ready to query once committed.
            self.state.update(published=True, publication_status="not_applicable_connect_live")
            self.checkpoint()
            return
        mid = self.state["model_id"]
        if self.state.get("published"):
            return
        # A load that outlived the last wait may still be running in Strategy: wait on
        # it again rather than starting over (a large table takes hours through SDS).
        instance = None
        if self.state.get("publication_status") in RESUMABLE and self.state.get(
            "publication_instance_id"
        ):
            probe = self.conn.get(
                endpoint=f"/api/dataModels/{mid}/publishStatus",
                headers={"X-MSTR-DataModelInstanceId": self.state["publication_instance_id"]},
            )
            if probe.status_code == 200:
                instance = self.state["publication_instance_id"]
                self.state["publication_resumed"] = self.state.get("publication_resumed", 0) + 1
                self.checkpoint()
            elif probe.status_code == 404:
                # The instance belonged to the session that requested the load, which has
                # ended; the load itself goes on in Strategy. Starting another would begin
                # again from the first row, so wait for the model's data instead.
                return self.wait_for_loaded_cube(timeout, poll_interval)
        if instance is None:
            response = self.request("post", f"/api/dataModels/{mid}/instances", {204})
            instance = response.headers["X-MSTR-DataModelInstanceId"]
            self.state["publication_instance_id"] = instance
            self.checkpoint()
            request_publish = True
        else:
            request_publish = False
        keep_instance = False
        try:
            if request_publish:
                self.request(
                    "post",
                    f"/api/dataModels/{mid}/publish",
                    {204},
                    headers={"X-MSTR-DataModelInstanceId": instance},
                    json={"tables": [{"id": self.state["table_id"], "refreshPolicy": "replace"}]},
                    timeout=180,
                )
                self.state["publish_requested"] = True
                self.state["publication_requested_at"] = datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                self.state["publication_status"] = "requested_not_verified"
                self.checkpoint()
            deadline = time.monotonic() + (timeout or PUBLISH_TIMEOUT)
            while True:
                result = self.request(
                    "get",
                    f"/api/dataModels/{mid}/publishStatus",
                    {200},
                    headers={"X-MSTR-DataModelInstanceId": instance},
                    timeout=30,
                ).json()
                self.save("publish_status.json", result)
                status = result.get("status")
                tables = result.get("tables", [])
                if status == 3 or any(
                    t.get("status") in ("error", "schema_comparison_error") for t in tables
                ):
                    self.state["publication_status"] = "failed"
                    self.checkpoint()
                    raise RuntimeError("Model publication failed; inspect publish_status.json")
                if status == 1 and all(t.get("status") == "completed" for t in tables):
                    self.state.update(published=True, publication_status="publish_status_complete")
                    self.checkpoint()
                    break
                if time.monotonic() >= deadline:
                    self.state["publication_status"] = "timed_out_outcome_unknown"
                    self.checkpoint()
                    keep_instance = True
                    raise TimeoutError(
                        "Model publication is still running in Strategy; apply again to "
                        "keep waiting for it"
                    )
                time.sleep(poll_interval)
        finally:
            if not keep_instance:
                response = self.conn.delete(endpoint=f"/api/dataModels/{mid}/instances/{instance}")
                self.state["publication_instance_cleanup_http"] = response.status_code
                self.checkpoint()


def cube_loaded(info, requested_at=None):
    """Whether /api/cubes reports a model's data loaded, after requested_at (UTC
    'YYYY-MM-DD HH:MM:SS') when given: a reload must be newer than its request."""
    return bool(
        info.get("size")
        and info.get("status")
        and not info["status"] & 1  # still processing
        and (requested_at is None or info.get("modificationTime", "") >= requested_at)
    )


def verify_existing(conn, plan, state, output):
    """Reject edited source bindings, attribute expressions or metric definitions."""
    from stc_migration.adapters.strategy.model import require

    if state["plan_sha256"] != plan["plan_sha256"] or not state["committed"]:
        raise ValueError("Existing target requires deployment-journal reconciliation")
    mid = state["model_id"]
    base = "/api/model/dataModels/" + mid
    actual = require(conn.get(endpoint=base), {200}).json()
    if (
        actual["information"]["name"] != plan["name"]
        or actual["information"]["description"] != plan["description"]
        or actual["dataServeMode"] != plan.get("serve_mode", "connect_live")
    ):
        raise ValueError("Persistent model differs from source plan")
    table = require(conn.get(endpoint=base + "/tables/" + state["table_id"]), {200}).json()
    pipeline = json.loads(table["physicalTable"]["pipeline"])
    children = pipeline["rootTable"]["children"]
    if len(children) != 1:
        raise ValueError("Persistent model no longer has a direct single source")
    source = children[0]["importSource"]
    if (
        source["dataSourceId"] != plan["datasource_id"]
        or source["namespace"] != plan["namespace"]
        or source["tableName"] != plan["table"]
        or source["type"] != "single_table"
        or source.get("filterString")
        or source.get("sql")
    ):
        raise ValueError("Persistent source binding differs")
    columns = {
        c["columnName"]: c["information"]["objectId"] for c in table["physicalTable"]["columns"]
    }
    for attr in state["attributes"]:
        actual = require(
            conn.get(
                endpoint=base + "/attributes/" + attr["id"], params={"showExpressionAs": "tree"}
            ),
            {200},
        ).json()
        if actual["information"]["name"] != attr["name"] or len(actual["forms"]) != 1:
            raise ValueError("Persistent attribute differs")
        expressions = actual["forms"][0]["expressions"]
        if len(expressions) != 1:
            raise ValueError("Persistent attribute has a different expression count")
        tree = expressions[0]["expression"]["tree"]
        if tree["type"] != "column_reference" or tree["objectId"] != columns[attr["column"]]:
            raise ValueError("Persistent attribute column expression differs")
    for metric in state["metrics"]:
        actual = require(conn.get(endpoint=base + "/metrics/" + metric["id"]), {200}).json()
        expected = json.loads(
            (Path(output) / (metric["target_candidate_name"] + ".json")).read_text()
        )
        if (
            actual["expression"]["text"] != expected["expression"]["text"]
            or actual["information"]["name"] != metric["name"]
            or actual["dataType"] != metric["target_data_type"]
        ):
            raise ValueError("Persistent metric differs from deployed definition")

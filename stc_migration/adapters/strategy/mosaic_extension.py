"""Compile and apply an additive metric changeset to a bound Mosaic model."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re

from stc_migration.domain.formulas import AGGREGATE
from stc_migration.domain.workbook import normalize
from stc_migration.adapters.strategy.deploy import Deployment, verify_existing
from stc_migration.adapters.strategy.model import GUID, require
from stc_migration.adapters.tableau.workbook_xml import parse_workbook

DISTINCT = re.compile(r"COUNTD\(\[([a-zA-Z_][a-zA-Z_0-9]*)\]\)", re.I)
REPEATS = re.compile(r"COUNT\(\[([A-Za-z_][A-Za-z_0-9]*)\]\)\s*-\s*COUNTD\(\[\1\]\)", re.I)
CONDITIONAL = re.compile(
    r"""(AVG)\(\s*IF\s+\[([a-zA-Z_][a-zA-Z_0-9]*)\]\s*=\s*(['"])([a-zA-Z0-9 _-]+)\3"""
    r"""\s+THEN\s+1\s+ELSE\s+0\s+END\s*\)""",
    re.I,
)
DECIMAL = {"type": "numeric", "precision": 38, "scale": 12}
INTEGER = {"type": "int64", "precision": 0, "scale": 0}


def compile_metric(formula, attributes):
    """Lower explicit, type-checked rules for cached engine evaluation."""

    def text_attribute(column):
        attr = attributes.get(column)
        if (
            not attr
            or attr["datatype"] != "string"
            or not re.fullmatch(r"src_[A-Za-z0-9_]+", attr["name"])
        ):
            raise ValueError(
                "Conditional and distinct metrics require a mapped physical text field"
            )
        return f"[{attr['name']}]@ID"

    aggregate = AGGREGATE.fullmatch(formula)
    distinct = DISTINCT.fullmatch(formula)
    conditional = CONDITIONAL.fullmatch(formula)
    repeats = REPEATS.fullmatch(formula)
    if repeats:
        field = text_attribute(repeats[1])
        return (
            f"NullToZero(Count<Distinct=False>({field})) - NullToZero(Count<Distinct=True>({field}))",
            INTEGER,
            "repeat_records",
        )
    if (aggregate and aggregate[1].upper() == "COUNT") or distinct:
        field = distinct[1] if distinct else aggregate[2]
        flag = "True" if distinct else "False"
        return (
            f"NullToZero(Count<Distinct={flag}>({text_attribute(field)}))",
            INTEGER,
            ("distinct_nonnull_count" if distinct else "nonnull_count"),
        )
    if conditional:
        op, field, _, literal = conditional.groups()
        return (
            f'{op.title()}(Case({text_attribute(field)} = "{literal}", 1, 0))',
            DECIMAL,
            "conditional_row_rate",
        )
    raise ValueError(f"No qualified Mosaic extension rule for {formula!r}")


def plan_extension(path, base_plan, base_state, revision=None, replace=None):
    ir = asdict(normalize(parse_workbook(path)))
    if (
        base_plan.get("serve_mode") != "in_memory"
        or not base_state.get("published")
        or not base_state.get("reconciliation_passed")
        or not GUID.fullmatch(base_state["model_id"])
    ):
        raise ValueError("A reconciled cached model with retained deployment evidence is required")
    sources = ir["sources"]
    if (
        len(sources) != 1
        or sources[0]["connection"].get("class") != "postgres"
        or sources[0]["table"] != base_plan["namespace"] + "." + base_plan["table"]
        or sources[0]["joins"]
        or sources[0]["custom_sql"]
        or ir["parameters"]
    ):
        raise ValueError("Source requires a reviewed physical binding before reuse")
    attrs = {a["column"]: a for a in base_state["attributes"]}
    physical = {f["source_name"].strip("[]"): f for f in ir["fields"] if not f["formula"]}
    same_columns = [
        dict(a, source_id=physical[column]["id"])
        for column, a in attrs.items()
        if column in physical and physical[column]["datatype"] == a["datatype"]
    ]
    bound = {a["column"]: a for a in same_columns}
    old_metrics = {m["name"].casefold(): m for m in base_state["metrics"]}
    replacement = None
    if revision:
        if not revision["committed"] or revision["model_id"] != base_state["model_id"]:
            raise ValueError("Previous revision must be committed to the same existing model")
        old_metrics.update(
            {
                m["name"].casefold(): m
                for m in revision["metrics"]
                if m["name"].casefold() not in old_metrics
            }
        )
    if replace:
        old_name, new_name = (name.casefold() for name in replace)
        replacement = old_metrics.get(old_name)
        if (
            not revision
            or not replacement
            or replacement["id"] in {m["id"] for m in base_state["metrics"]}
            or new_name in old_metrics
        ):
            raise ValueError(
                "Explicit replacement must target a metric from the prior extension and a new name"
            )
    metrics = []
    for field in ir["fields"]:
        if not field["formula"]:
            continue
        name = field["caption"]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,127}", name):
            raise ValueError("Source metric title requires an approved name")
        formula, dtype, rule = compile_metric(field["formula"].strip(), bound)
        old = old_metrics.get(name.casefold())
        replace_metric = replacement if replacement and name.casefold() == new_name else None
        if old and (old["formula"] != formula or old["target_data_type"] != dtype):
            raise ValueError(f"Existing metric {name!r} conflicts with the proposed definition")
        metrics.append(
            {
                "name": name,
                "source_id": field["id"],
                "source_formula": field["formula"],
                "formula": formula,
                "rule": rule,
                "target_data_type": dtype,
                "action": "update" if replace_metric else "bind" if old else "add",
                "id": (replace_metric or old or {}).get("id"),
                "expected_prior_name": replace_metric["name"] if replace_metric else None,
            }
        )
    if replacement and not any(m["action"] == "update" for m in metrics):
        raise ValueError("Requested replacement metric is missing from workbook")
    if not metrics or len({m["name"].casefold() for m in metrics}) != len(metrics):
        raise ValueError("Unique calculated metric captions are required")
    plan = {
        **base_plan,
        "source_sha256": ir["source_sha256"],
        "model_id": base_state["model_id"],
        "base_plan_sha256": base_plan["plan_sha256"],
        "attributes": same_columns,
        "metrics": metrics,
        "exceptions": [],
        "adapter_revision": "mosaic-additive-v1",
    }
    plan["plan_sha256"] = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return plan, ir


def apply_extension(conn, plan, base_dir, base_plan, base_state, output, revision_dir=None):
    """Keep the original journal intact and publish an additive revision of its model."""
    output = Path(output)
    journal = output / "deployment.json"
    retained = json.loads(journal.read_text()) if journal.exists() else None
    if retained and (
        retained["plan_sha256"] != plan["plan_sha256"]
        or not retained["committed"]
        or any(step["status"] != "received" for step in retained["steps"])
    ):
        raise ValueError("Previous update requires journal reconciliation before retry")
    verify_existing(conn, base_plan, base_state, base_dir)
    worker = Deployment(conn, plan, output)
    endpoint = "/api/model/dataModels/" + plan["model_id"]
    if retained:
        worker.state = retained
        for metric in retained["metrics"]:
            actual = require(conn.get(endpoint=endpoint + "/metrics/" + metric["id"]), {200}).json()
            saved = json.loads((output / (metric["id"] + ".json")).read_text())
            if (
                actual["expression"]["text"],
                actual["dataType"],
                actual["information"]["name"],
            ) != (saved["expression"]["text"], saved["dataType"], saved["information"]["name"]):
                raise ValueError("Retained metric changed on the server")
        return worker

    worker.state.update(
        model_id=plan["model_id"],
        table_id=base_state["table_id"],
        attributes=plan["attributes"],
        original_metric_ids=[m["id"] for m in base_state["metrics"]],
    )
    if all(metric["action"] == "bind" for metric in plan["metrics"]):
        prior_state = (
            json.loads((Path(revision_dir) / "deployment.json").read_text())
            if revision_dir
            else base_state
        )
        if not prior_state.get("published") or not prior_state.get("reconciliation_passed"):
            raise ValueError("Bind-only replay requires a qualified published revision")
        for metric in plan["metrics"]:
            actual = worker.request("get", endpoint + "/metrics/" + metric["id"], {200}).json()
            previous = Path(revision_dir) / (metric["id"] + ".json") if revision_dir else None
            if previous is not None and previous.exists():
                expected = json.loads(previous.read_text())
            else:
                original = next(m for m in base_state["metrics"] if m["id"] == metric["id"])
                expected = json.loads(
                    (Path(base_dir) / (original["target_candidate_name"] + ".json")).read_text()
                )
            if (
                actual["expression"]["text"],
                actual["dataType"],
                actual["information"]["name"],
            ) != (expected["expression"]["text"], expected["dataType"], metric["name"]):
                raise ValueError("Existing metric binding differs from the qualified definition")
            worker.save(metric["id"] + ".json", actual)
            worker.state["metrics"].append(metric)
        worker.state.update(
            committed=True,
            published=True,
            reused_existing_model=True,
            publication_status="reused_published_revision",
        )
        worker.checkpoint()
        return worker
    worker.checkpoint()
    changeset = worker.request(
        "post", "/api/model/changesets", {201}, params={"schemaEdit": "true"}
    ).json()["id"]
    worker.state["changeset_id"] = changeset
    worker.checkpoint()
    headers = {"X-MSTR-MS-Changeset": changeset}
    try:
        for metric in plan["metrics"]:
            action = metric["action"]
            resource = endpoint + "/metrics"
            if metric["id"]:
                resource += "/" + metric["id"]
                actual = worker.request("get", resource, {200}, headers=headers).json()
                if revision_dir and (Path(revision_dir) / (metric["id"] + ".json")).exists():
                    expected = json.loads(
                        (Path(revision_dir) / (metric["id"] + ".json")).read_text()
                    )
                    if (actual["expression"]["text"], actual["information"]["name"]) != (
                        expected["expression"]["text"],
                        expected["information"]["name"],
                    ):
                        raise ValueError("Previous extension metric changed outside its journal")
                elif action == "update":
                    raise ValueError("Replacement requires the previous metric definition snapshot")
            if action in ("add", "update"):
                tokens = [
                    {
                        "value": metric["formula"],
                        "type": "unknown",
                        "level": "client",
                        "state": "initial",
                    },
                    {"value": "", "type": "end_of_text", "state": "initial"},
                ]
                actual = worker.request(
                    "post" if action == "add" else "put",
                    resource,
                    {201} if action == "add" else {200},
                    headers=headers,
                    params={"showExpressionAs": "tree"},
                    json={
                        "dataType": metric["target_data_type"],
                        "information": {"name": metric["name"], "subType": "metric"},
                        "expression": {"tokens": tokens},
                    },
                ).json()
            if metric["id"] and actual["information"]["objectId"] != metric["id"]:
                raise ValueError("Update must preserve the target metric ID")
            if (
                actual["information"]["name"] != metric["name"]
                or actual["dataType"] != metric["target_data_type"]
            ):
                raise ValueError("Saved metric metadata differs from plan")
            metric_id = actual["information"]["objectId"]
            worker.save(metric_id + ".json", actual)
            worker.state["metrics"].append({**metric, "id": metric_id})
            worker.checkpoint()
        worker.request("post", f"/api/model/changesets/{changeset}/commit", {201}, headers=headers)
        worker.state["committed"] = True
        worker.checkpoint()
    finally:
        worker.state["changeset_cleanup_http"] = conn.delete(
            endpoint="/api/model/changesets/" + changeset
        ).status_code
        worker.checkpoint()
    return worker

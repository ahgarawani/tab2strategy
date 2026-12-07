"""Bounded worksheet-to-native-grid adapter using public Strategy REST APIs.

This deliberately creates a grid fallback, not a reproduction of Tableau layout.
Only a direct discrete dimension and a migrated calculated measure are accepted.
"""

from hashlib import sha256
import json
from pathlib import Path
import re
from stc_migration.adapters.strategy.model import GUID
from stc_migration.domain.formulas import AGGREGATE, IDENTIFIER


def plan_grid(ir, model, worksheet, folder_id):
    if ir["source_sha256"] != model["source_sha256"] or not model["committed"]:
        raise ValueError("Committed model must match the source workbook hash")
    if not GUID.fullmatch(folder_id):
        raise ValueError("Valid target folder required")
    sheets = [s for s in ir["worksheets"] if s["name"] == worksheet]
    if len(sheets) != 1:
        raise ValueError("Select exactly one source worksheet")
    sheet = sheets[0]
    if sheet["filters"]:
        raise ValueError("Filtered worksheets require an explicit conversion rule")
    row = re.fullmatch(r"\[([^\]]+)\]\.\[none:([^:\]]+):nk\]", sheet["rows_expression"])
    column = re.fullmatch(r"\[([^\]]+)\]\.\[usr:([^:\]]+):qk\]", sheet["columns_expression"])
    if not row or not column or row[1] != column[1]:
        raise ValueError(
            "Only one discrete row dimension and one calculated column measure are supported"
        )
    fields = {f["source_name"]: f for f in ir["fields"] if f["datasource_id"] == row[1]}
    dimension = fields.get("[" + row[2] + "]")
    measure = fields.get("[" + column[2] + "]")
    if not dimension or not measure:
        raise ValueError("Worksheet fields were not resolved")
    attributes = [a for a in model["attributes"] if a["source_id"] == dimension["id"]]
    metrics = [m for m in model["metrics"] if m["source_id"] == measure["id"]]
    if len(attributes) != 1 or len(metrics) != 1:
        raise ValueError("Worksheet requires semantic objects that have not been migrated")
    if not all(GUID.fullmatch(x["id"]) for x in attributes + metrics) or not GUID.fullmatch(
        model["model_id"]
    ):
        raise ValueError("Valid committed semantic IDs required")
    payload = {
        "revision": "native-report-grid-v1",
        "source_sha256": ir["source_sha256"],
        "worksheet": worksheet,
        "model_id": model["model_id"],
        "attribute": {k: attributes[0][k] for k in ("source_id", "id", "name", "column")},
        "metrics": [{k: m[k] for k in ("source_id", "id", "name")} for m in metrics],
        "folder_id": folder_id,
        "limitations": [
            "Grid fallback; source marks, layout, sort and formatting are not reproduced",
            "Worksheet scope only; full dashboard composition and interactions excluded",
            "Extractor filter coverage is partial; unfiltered pilot only",
        ],
    }
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    payload.update(plan_sha256=digest, name="Migrated " + worksheet[:80] + " " + digest[:8])
    return payload


def plan_sql_projection(grid, semantic_plan, ir):
    """Explicit fallback: report-local COUNT at one fixed grain, not Mosaic reuse."""
    if not (grid["source_sha256"] == semantic_plan["source_sha256"] == ir["source_sha256"]):
        raise ValueError("SQL projection requires matching source hashes")
    if len(grid["metrics"]) != 1:
        raise ValueError("SQL projection requires one resolved metric")
    candidates = [
        m for m in semantic_plan["metrics"] if m["source_id"] == grid["metrics"][0]["source_id"]
    ]
    if len(candidates) != 1:
        raise ValueError("SQL projection requires one resolved metric")
    match = AGGREGATE.fullmatch(candidates[0]["source_formula"].strip())
    if not match or match[1].upper() != "COUNT":
        raise ValueError("SQL projection supports COUNT of a physical column only")
    namespace, table, key, counted = (
        semantic_plan["namespace"],
        semantic_plan["table"],
        grid["attribute"]["column"],
        match[2],
    )
    if not all(IDENTIFIER.fullmatch(x) for x in (namespace, table, key, counted)):
        raise ValueError("SQL projection requires simple physical identifiers")
    attrs = {a["column"]: a for a in semantic_plan["attributes"]}
    if key not in attrs or counted not in attrs or attrs[key]["datatype"] != "string":
        raise ValueError(
            "SQL projection requires a physical text grouping and physical COUNT input"
        )
    sql = (
        f'SELECT "{key}" AS "group_key", COUNT("{counted}") AS "metric_value" '
        f'FROM "{namespace}"."{table}" GROUP BY "{key}"'
    )
    payload = {k: v for k, v in grid.items() if k not in ("plan_sha256", "name")}
    field = next(f for f in ir["fields"] if f["id"] == grid["attribute"]["source_id"])
    payload.update(
        target_mode="freeform_sql_projection",
        consumes_mosaic_model=False,
        source_sql=sql,
        report_source={
            "datasource_id": semantic_plan["datasource_id"],
            "namespace": namespace,
            "table": table,
        },
        attribute={**grid["attribute"], "name": field.get("caption") or key},
        limitations=grid["limitations"]
        + ["Report-local SQL projection; does not consume reusable Mosaic metrics"],
    )
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    payload.update(plan_sha256=digest, name="SQL Grid " + grid["worksheet"][:80] + " " + digest[:8])
    return payload


def report_body(plan, report_folder):
    if plan.get("target_mode") == "freeform_sql_projection":
        default_type = {"type": "int64", "precision": 0, "scale": 0}
        metrics = [
            {
                "name": m["name"],
                "dataType": m.get("data_type", default_type),
                "expression": {
                    "tree": {
                        "type": "column_reference",
                        "name": m.get("column_name", "metric_value"),
                    }
                },
            }
            for m in plan["metrics"]
        ]
        columns = [
            {
                "name": "group_key",
                "dataType": {"type": "variable_length_string", "precision": 32000, "scale": 0},
            }
        ]
        columns += [
            {"name": m["expression"]["tree"]["name"], "dataType": m["dataType"]} for m in metrics
        ]
        # Omit IDs: Strategy allocates report-local objects.
        return {
            "information": {"name": plan["name"], "destinationFolderId": report_folder},
            "sourceType": "custom_sql_free_form",
            "dataSource": {
                "table": {
                    "physicalTable": {
                        "columns": columns,
                        "sqlExpression": {
                            "tree": {
                                "function": "concat_no_blank",
                                "type": "operator",
                                "children": [
                                    {
                                        "type": "constant",
                                        "variant": {"type": "string", "value": plan["source_sql"]},
                                    }
                                ],
                            }
                        },
                    },
                    "attributes": [
                        {
                            "name": plan["attribute"]["name"],
                            "forms": [
                                {
                                    "id": "45C11FA478E745FEA08D781CEA190FE5",
                                    "category": "ID",
                                    "type": "system",
                                    "displayFormat": "text",
                                    "expression": {
                                        "tree": {"type": "column_reference", "name": "group_key"}
                                    },
                                }
                            ],
                        }
                    ],
                    "metrics": metrics,
                    "dataSource": {
                        "objectId": plan["report_source"]["datasource_id"],
                        "subType": "db_role_import",
                    },
                }
            },
        }
    a = plan["attribute"]
    return {
        "information": {"name": plan["name"], "destinationFolderId": report_folder},
        "sourceType": "cube",
        "dataSource": {"cube": {"objectId": plan["model_id"], "subType": "report_emma_cube"}},
        "grid": {
            "viewTemplate": {
                "rows": {
                    "units": [{"id": a["id"], "name": a["name"], "type": "attribute"}],
                    "sorts": [],
                },
                "columns": {
                    "units": [
                        {
                            "type": "metrics",
                            "elements": [
                                {"id": m["id"], "name": m["name"], "subType": "metric"}
                                for m in plan["metrics"]
                            ],
                        }
                    ],
                    "sorts": [],
                },
                "pageBy": {"units": [], "sorts": []},
            },
            "viewFilter": {},
        },
    }


class GridDeployment:
    def __init__(self, conn, plan, output):
        self.conn, self.plan, self.output = conn, plan, Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.state = {"plan_sha256": plan["plan_sha256"], "steps": []}
        journal = self.output / "dashboard.json"
        if journal.exists():
            self.state = json.loads(journal.read_text())
            if self.state["plan_sha256"] != plan["plan_sha256"]:
                raise ValueError("Existing output belongs to another dashboard plan")
            if any(s["status"] in ("pending", "outcome_unknown") for s in self.state["steps"]):
                raise ValueError("Uncertain prior request; reconcile target IDs before retrying")
            for event in self.state["steps"]:
                if event.get("method") != "post" or event.get("http_status") != 201:
                    continue
                if (
                    event["endpoint"] == "/api/model/reports" and not self.state.get("report_id")
                ) or (event["endpoint"].endswith("/saveAs") and not self.state.get("dashboard_id")):
                    raise ValueError(
                        "Successful create/save lacks an adopted ID; reconcile before retrying"
                    )
        self.save("dashboard_plan.json", plan)

    def save(self, name, value):
        tmp = self.output / (name + ".tmp")
        tmp.write_text(json.dumps(value, indent=2) + "\n")
        tmp.replace(self.output / name)

    def checkpoint(self):
        self.save("dashboard.json", self.state)

    def request(self, method, path, codes, **kwargs):
        event = {"method": method, "endpoint": path, "status": "pending"}
        self.state["steps"].append(event)
        self.checkpoint()
        try:
            response = getattr(self.conn, method)(endpoint=path, **kwargs)
        except Exception:
            event["status"] = "outcome_unknown"
            self.checkpoint()
            raise
        event.update(status="received", http_status=response.status_code)
        self.checkpoint()
        if method == "post" and response.status_code == 201:
            try:
                self.save(
                    "created_response_" + str(len(self.state["steps"])) + ".json", response.json()
                )
            except ValueError:
                pass
        if response.status_code not in codes:
            try:
                self.save("last_vendor_error.json", response.json())
            except ValueError:
                pass
            raise RuntimeError(
                f"Dashboard operation returned HTTP {response.status_code}; inspect local evidence"
            )
        return response

    def build(self, report_folder, template_id=None):
        if not self.state.get("report_saved"):
            if self.state.get("report_id"):
                raise ValueError(
                    "Report save was interrupted; reconcile existing report before retrying"
                )
            body = report_body(self.plan, report_folder)
            self.save("report_request.json", body)
            r = self.request("post", "/api/model/reports", {201}, json=body, timeout=180)
            rid, iid = r.json()["information"]["objectId"], r.headers["X-MSTR-MS-Instance"]
            self.state.update(report_id=rid)
            self.checkpoint()
            try:
                definition = r.json()
                self.save("report_definition.json", definition)
                self.bind_report(definition)
                self.request(
                    "post",
                    f"/api/model/reports/{rid}/instances/save",
                    {200, 201},
                    headers={"X-MSTR-MS-Instance": iid},
                    json={},
                    timeout=120,
                )
                self.state["report_saved"] = True
                self.checkpoint()
            finally:
                r = self.conn.delete(
                    endpoint=f"/api/model/reports/{rid}/instances",
                    headers={"X-MSTR-MS-Instance": iid},
                )
                self.state["report_instance_cleanup_http"] = r.status_code
                self.checkpoint()
        if not self.state.get("dashboard_id"):
            if template_id:
                if not GUID.fullmatch(template_id):
                    raise ValueError("Dashboard template ID must be a Strategy object ID")
                template = self.request(
                    "get", f"/api/v2/dossiers/{template_id}/definition", {200}
                ).json()
                template_visuals = [
                    viz
                    for chapter in template["chapters"]
                    for page in chapter["pages"]
                    for viz in page.get("visualizations", [])
                ]
                if (
                    template.get("datasets")
                    or len(template_visuals) != 1
                    or template_visuals[0].get("visualizationType") != "grid"
                ):
                    raise ValueError(
                        "Explicit dashboard template must have one grid and no datasets"
                    )
                draft = self.request(
                    "post",
                    "/api/dossiers/draft/instances",
                    {201},
                    json={"templateId": template_id, "datasets": [{"id": self.state["report_id"]}]},
                    timeout=180,
                ).json()
            else:
                draft = self.request(
                    "post",
                    "/api/dossiers/instances",
                    {201},
                    json={"objects": [{"id": self.state["report_id"], "type": 3}]},
                    timeout=180,
                ).json()
            did, mid = draft["id"], draft["mid"]
            definition = self.request(
                "get", f"/api/v2/dossiers/{did}/instances/{mid}/definition", {200}, timeout=120
            ).json()
            self.save("draft_definition.json", definition)
            if template_id:
                if [dataset["id"] for dataset in definition.get("datasets", [])] != [
                    self.state["report_id"]
                ]:
                    raise ValueError(
                        "Explicit template draft did not bind exactly the intended report"
                    )
                self.state["dashboard_template_id"] = template_id
                self.checkpoint()
            saved = self.request(
                "post",
                f"/api/documents/{did}/instances/{mid}/saveAs",
                {201},
                json={
                    "name": self.plan["name"],
                    "folderId": self.plan["folder_id"],
                    "description": "Scripted Tableau worksheet grid fallback; source="
                    + self.plan["source_sha256"],
                    "overwrite": False,
                },
                timeout=120,
            ).json()
            self.state["dashboard_id"] = saved["id"]
            self.checkpoint()
        return self.state

    def bind_report(self, definition):
        """Record server-assigned report-local IDs separately from Mosaic provenance."""
        grid = definition["grid"]["viewTemplate"]
        attrs = [
            u
            for axis in ("rows", "columns")
            for u in grid[axis]["units"]
            if u["type"] == "attribute"
        ]
        metrics = [
            m
            for axis in ("rows", "columns")
            for u in grid[axis]["units"]
            if u["type"] == "metrics"
            for m in u["elements"]
        ]
        if (
            len(attrs) != 1
            or attrs[0]["name"] != self.plan["attribute"]["name"]
            or [m["name"] for m in metrics] != [m["name"] for m in self.plan["metrics"]]
            or grid.get("pageBy", {}).get("units")
        ):
            raise ValueError("Created report grain/objects differ from plan")
        if not all(GUID.fullmatch(o["id"]) for o in attrs + metrics):
            raise ValueError("Invalid server report object IDs")
        local = self.plan.get("target_mode") == "freeform_sql_projection"
        if local:
            table = definition["dataSource"]["table"]
            expected_sql = report_body(self.plan, self.plan["folder_id"])["dataSource"]["table"][
                "physicalTable"
            ]["sqlExpression"]

            def column_matches(expression, name):
                tree = expression["tree"]
                columns = {c["name"]: c.get("id") for c in table["physicalTable"]["columns"]}
                return (
                    tree.get("type") == "column_reference"
                    and tree.get("name") == name
                    and (not tree.get("objectId") or tree["objectId"] == columns.get(name))
                )

            if (
                definition["sourceType"] != "custom_sql_free_form"
                or table["dataSource"]["objectId"] != self.plan["report_source"]["datasource_id"]
                or table["physicalTable"]["sqlExpression"].get("tree") != expected_sql["tree"]
                or len(table["attributes"]) != 1
                or len(table["metrics"]) != len(self.plan["metrics"])
                or not column_matches(table["attributes"][0]["forms"][0]["expression"], "group_key")
                or any(
                    not column_matches(
                        actual["expression"], planned.get("column_name", "metric_value")
                    )
                    for actual, planned in zip(table["metrics"], self.plan["metrics"])
                )
            ):
                raise ValueError("Report SQL/source/column mappings differ from plan")
        if not local and (
            [attrs[0]["id"]] + [m["id"] for m in metrics]
            != [self.plan["attribute"]["id"]] + [m["id"] for m in self.plan["metrics"]]
        ):
            raise ValueError("Subset report does not reference planned Mosaic objects")
        if not local and (
            definition.get("sourceType") != "cube"
            or definition.get("dataSource", {}).get("cube", {}).get("objectId")
            != self.plan["model_id"]
        ):
            raise ValueError("Subset report does not consume the planned Mosaic model")
        if self.state.get("report_attribute") and (
            self.state["report_attribute"]["id"] != attrs[0]["id"]
            or [m["id"] for m in self.state["report_metrics"]] != [m["id"] for m in metrics]
        ):
            raise ValueError("Persistent report object IDs changed")
        self.state["binding_scope"] = "report_local_sql_projection" if local else "mosaic_model"
        self.state["report_attribute"] = {**self.plan["attribute"], "id": attrs[0]["id"]}
        self.state["report_metrics"] = [
            {**p, "id": actual["id"]} for p, actual in zip(self.plan["metrics"], metrics)
        ]
        self.checkpoint()

    def verify(self):
        """Call with a fresh authenticated connection to prove persisted content."""
        did = self.state["dashboard_id"]
        report = self.request(
            "get",
            f"/api/model/reports/{self.state['report_id']}",
            {200},
            params={"showExpressionAs": "tree"},
            timeout=120,
        ).json()
        self.save("report_readback.json", report)
        self.bind_report(report)
        definition = self.request(
            "get", f"/api/v2/dossiers/{did}/definition", {200}, timeout=120
        ).json()
        if {d["id"] for d in definition.get("datasets", [])} != {self.state["report_id"]}:
            raise ValueError("Persistent dashboard dataset differs from the planned report")
        self.save("definition.json", definition)
        instance = self.request(
            "post", f"/api/dossiers/{did}/instances", {201}, json={}, timeout=180
        ).json()
        mid = instance["mid"]
        results = []
        for chapter in definition["chapters"]:
            for page in chapter["pages"]:
                for viz in page.get("visualizations", []):
                    path = f"/api/v2/dossiers/{did}/instances/{mid}/chapters/{chapter['key']}/visualizations/{viz['key']}"
                    data = self.request(
                        "get", path, {200}, params={"limit": 1000}, timeout=180
                    ).json()
                    self.save("visualization_" + viz["key"] + ".json", data)
                    results.append((viz, data))
        if len(results) != 1:
            raise ValueError("Expected exactly one native grid visualization")
        self.state["fresh_session_reopened"] = True
        self.state["visualization"] = results[0][0]
        self.checkpoint()
        return results[0][1]

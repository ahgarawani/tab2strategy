# What to study, and how the intermediate representation becomes Strategy objects

Reviewed 15 November 2026 against the public Strategy education listings and this
repository. Relevance below is our assessment of the demo, not a claim that a
course or certification has been completed. Course names and numbering can change.
The education landing page loads dynamically; indexed official education listings
were used where direct retrieval returned only its loading shell.

## 1. What you can say in your presentation

After actually reviewing the material, a precise statement is:

> While working on the demo, I focused on semantic modeling, data connectivity,
> reusable metrics, dashboard construction, REST/Python automation, and access
> control. I used those topics to understand the extraction, translation,
> deployment and validation stages. Some advanced features are still review-gated.

Do not equate studying a topic with implementing every feature in it. In particular,
LOD/level metrics, general prompts, production security, shared enterprise schemas
and full appearance equivalence are not established by the current demo.

## 2. Study in this order

The following is a recommended selection from the
[official education listing](https://software.strategy.com/education), not a
copy of its syllabus. Existing supplied courseware is indexed in
[COURSEWARE_READING_MAP.md](../study/COURSEWARE_READING_MAP.md).

| Order | Track / selection | What to understand for this demo |
|---|---|---|
| 1 | Semantic Layer Fundamentals, chapters 1–5 | Why reusable definitions matter; how a connection, model, security policy and consumer fit together |
| 2 | Departmental Analyst, chapters 1–4, 7–8 | Reports/datasets, dimensions versus metrics, bar bindings, formatting, calculated measures, saving and sharing |
| 3 | Enterprise Analyst, chapters 1, 3–4, 10–11 | Enterprise metrics, conditional/level behavior, cached execution, and importing/preparing dashboard data; chapter 11 is a priority |
| 4 | Project Architect, chapters 1–2, then 4–5 | Grain, keys, relationships and schema objects; why names/types do not establish correct joins |
| 5 | Developer, chapters 1–2 | API/SDK concepts, authentication, resource identities, request/response contracts and repeatable workflows |
| 6 | Administrator, chapters 1–2 and 7 | Environment/project configuration, object privileges versus data access, and Python administration |
| 7 | Advanced Workshops, chapters 5–6 | Reading generated SQL and investigating results with Python/mstrio |
| 8 | Workshops, chapter 6 | Practice building a dashboard by hand, so you can recognize correct scripted output |

The catalog chapter titles most directly connected to the code are **Building
Mosaic models in Mosaic Studio**, **Importing and preparing data for Dashboards**,
**Leveraging the REST API for Strategy One workflows**, and **Automation for
Administrators**. Use the listing to verify the current registration options.

Departmental filtering/prompts and Enterprise level metrics are relevant next:
they explain migration difficulty even where our adapter rejects them. A running
calculation needs partition/order rules, and a fixed-level metric needs grain and
filter semantics. Reading about them does not make them automatically supported.

You previously selected Workshops 1–6. Chapters 1–5 concern Report Services
documents: useful for that artifact type, but secondary to this Library dashboard
migration. Workshop 6 is directly practical. Developer embedding, HyperSDK,
custom visual plug-ins, mobile development and Auto/AI authoring are lower priority
for this script-only runtime. Creating a custom visualization plug-in is a different
operation from placing a native bar on a dashboard.

## 3. There are three descriptions, not one magic JSON file

```text
TWB XML
  -> canonical workbook IR       what Tableau defines
  -> target model / visual plan  what a qualified adapter intends to create
  -> vendor API payloads or UI instructions
  -> saved Strategy objects + vendor-assigned IDs
```

The canonical IR describes sources, fields, formulas, dependencies, worksheets and
dashboards in the framework's own vocabulary. It is not a vendor import format.
A target plan adds a specific connection ID, target expressions, object types and
execution mode. A UI program adds concrete editor actions. Keeping these separate
allows the same source definition to feed different target adapters without
pretending that a neutral description can be posted directly to every API.

The semantic example below was re-extracted with the current parser from the
real-loaded Finance candidate. The visual example is a retained plan that actually
authored a Strategy dashboard. Both are **excerpts**, not standalone deployable
plans. Full matching evidence remains under `outputs`; deleting a demo target later
does not turn its historical deployment evidence into a currently live object.

## 4. Real semantic IR: Finance Revenue

Open [finance_semantic_ir_excerpt.json](../examples/finance_semantic_ir_excerpt.json).
Its actual source fingerprint is:

```text
1230d6a7988ee05866c17dd43f3f49125a1b9507ed0d78b93e91a30fc299f74d
```

Selected values from that real extraction:

```json
{
  "ir_version": "1.1",
  "sources": [{
    "id": "federated.a596672d80cf5d8db5b8977956d1d906",
    "table": "billing.invoice_payments",
    "connection": {"class": "postgres", "dbname": "stc_poc"},
    "joins": 0,
    "custom_sql": false
  }],
  "fields": [{
    "id": "field:642d95f970cfb495c9b2b868",
    "source_name": "[billed_amount]",
    "datatype": "real",
    "formula": null
  }, {
    "id": "field:5e196866be1b959086251ae9",
    "source_name": "[Revenue]",
    "caption": "Revenue",
    "datatype": "real",
    "formula": "SUM([billed_amount])",
    "dependency_ids": ["field:642d95f970cfb495c9b2b868"],
    "unresolved_references": []
  }]
}
```

Read it literally. The source is one physical table, not a JOIN whose cardinality
we have guessed. `formula: null` says billed_amount is physical. Revenue depends
on that exact scoped field. An empty unresolved list means the parser found the
reference; it does not alone establish that every business behavior is supported.

These IDs identify source objects inside our framework. They are not the IDs
Strategy will assign. Two workbooks can both have a field called Revenue and still
have different source identities, formulas and business meanings.

## 5. How that IR becomes a genuine Mosaic model

### A. Read, normalize and classify

`scripts/deploy_mosaic.py` calls `service.strategy_deploy.plan_model()`. Today this
function reads the TWB and calls the same parser/normalizer itself; it does not
accept an arbitrary user-edited IR JSON as deployment input. The saved IR is an
inspectable artifact of that same translation path.

`compile_workbook()` checks source constraints and classifies formulas. An exact
SUM over a physical numeric field is recognized. An unsupported LOD stays an
exception. The live numeric target rule requires explicit experimental opt-in.

### B. Build the target semantic plan

For Revenue, the qualified live expression is:

```text
ApplyAgg("SUM(#0)", [src_billed_amount]@ID)
```

The planner records the physical source, configured datasource/folder IDs,
source-derived attribute definitions, metric expression/type, exceptions and a
plan hash. `src_billed_amount` is a source form created by this bounded adapter;
`#0` binds its first argument. The code does not invent a new formula via an LLM.

The expression is scoped to live PostgreSQL execution. Cached execution uses
separately qualified rules; the current cached adapter supports a bounded text-key
COUNT, not arbitrary numeric SUM. Successful live SUM does not establish cached SUM.

### C. Ask the data service for actual source metadata

`Deployment.build()` creates a temporary data-server workspace and pipeline. Its
source-table request specifies the configured datasource and:

```json
{
  "name": "invoice_payments",
  "type": "source",
  "importSource": {
    "type": "single_table",
    "namespace": "billing",
    "tableName": "invoice_payments"
  }
}
```

This is shortened: the real request also contains `dataSourceId`. The service
returns the pipeline definition, including actual source metadata. Credentials are
configured separately, not embedded into the IR or examples.

### D. Create an isolated changeset and model

The adapter uses the public modeling routes. It creates a changeset, sends its ID
in `X-MSTR-MS-Changeset`, creates a data model with auto-join and inferred
hierarchies disabled, and creates a logical table from the returned pipeline.

The target returns logical-table and physical-column IDs. Those returned IDs are
used in later requests. We do not fabricate them from Tableau field captions.

### E. Create attribute forms over returned columns

For each eligible physical field, an attribute form points to the actual column
ID and logical-table ID. This simplified request fragment shows the relationship:

```json
{
  "information": {"name": "src_billed_amount"},
  "forms": [{
    "name": "ID",
    "expressions": [{
      "expression": {"tree": {
        "type": "column_reference",
        "objectId": "VENDOR_RETURNED_COLUMN_ID"
      }},
      "tables": [{
        "subType": "logical_table",
        "objectId": "VENDOR_RETURNED_TABLE_ID"
      }]
    }]
  }]
}
```

The placeholders explain vendor responses; they are not executable IDs. Exposing
columns as attribute forms is this adapter's implementation, not proof that we
have inferred enterprise facts, approved keys or a complete dimensional schema.

### F. Create the metric, check the response and commit

The metric request contains numeric type metadata and expression tokens:

```json
{
  "dataType": {"type": "numeric", "precision": 38, "scale": 12},
  "information": {"subType": "metric", "name": "Revenue"},
  "expression": {"tokens": [{
    "value": "ApplyAgg(\"SUM(#0)\", [src_billed_amount]@ID)",
    "type": "unknown", "level": "client", "state": "initial"
  }, {"state": "initial", "value": "", "type": "end_of_text"}]}
}
```

The endpoint is `/api/model/dataModels/{model_id}/metrics`. The adapter checks the
returned type, saves the vendor definition and source-to-target identity, then
commits when requested. Temporary changesets/workspaces have explicit cleanup.
Every write has a journal entry; an unknown outcome blocks a blind retry.

### G. Query and reconcile before accepting

The model is queried using its actual model, attribute and metric IDs. Results
are compared at explicit Channel keys with independent warehouse aggregation.
The historic Finance run returned Revenue 16,955,460 for Digital, 16,923,709 for
Partner and 16,892,281 for Retail, and its separate Tableau Revenue comparison
also matched exactly. That evidence is narrower than full dashboard equivalence.

The model's business logic is reusable only when a consumer references these
semantic object identities. A chart querying a separately compiled SQL expression
is not made Mosaic-backed just because a similar Mosaic model exists nearby.

## 6. Real visual plan and the generated browser instructions

### Current required-Mosaic example

The new genuine single-bar example is in
[mosaic_required_visual_plan_excerpt.json](../examples/mosaic_required_visual_plan_excerpt.json).
Its source IR is in
[requests_semantic_ir_excerpt.json](../examples/requests_semantic_ir_excerpt.json).
The complete target plan identifies:

```json
{
  "source_dashboard": "Mosaic Requests",
  "target_mode": "mosaic",
  "consumes_mosaic_model": true,
  "required_binding": "published_mosaic_model",
  "model_id": "3417F08E567F4C67AB4F2B1C0DA25751",
  "metrics": [{
    "source_id": "field:655d02fcd9e45ebda91733e8",
    "id": "5470294EE90F405DBFC16264C13AE686",
    "name": "Requests"
  }],
  "charts": [{
    "source_worksheet": "Requests by Agency",
    "title": "Requests by Agency",
    "metric_source_id": "field:655d02fcd9e45ebda91733e8",
    "metric_name": "Requests",
    "visualization": "horizontal_bar"
  }]
}
```

This is an excerpt of a real executed plan, not a JSON proposal. The source's
COUNT(unique_key) becomes the cached native expression
`NullToZero(Count<Distinct=False>([src_unique_key]@ID))`. The report references this
model, and its attribute and metric IDs are preserved through the native visual.
The bar was saved, reopened and reconciled exactly against genuine Tableau and
PostgreSQL exports across nine groups, including an all-NULL key group with zero.
Evidence: `outputs/curated_demo/chart_validation.log` and
`outputs/dashboard/curated_mosaic_requests/validation/reconciliation.json`.

`service.mosaic_visual.plan_mosaic_visual()` requires matching source hashes plus
publication/query/reconciliation acceptance, then compiles the same deterministic
UI vocabulary. It contains no SQL fallback. This is the required route in the
revised operating-guide exercise. It is bounded to the qualified cached-model,
single horizontal-bar pattern; full appearance parity is still incomplete.

### Historical report-local visual example

Open [service_assurance_visual_plan_excerpt.json](../examples/service_assurance_visual_plan_excerpt.json).
This excerpt comes from the saved Service Assurance two-bar pilot:

```json
{
  "source_dashboard": "Service Assurance - NYC311 Resolution",
  "target_mode": "freeform_sql_projection",
  "consumes_mosaic_model": false,
  "attribute": {
    "source_id": "field:3f09afac2cc7dfdfde39b0c6",
    "name": "Agency", "column": "agency"
  },
  "charts": [{
    "source_worksheet": "Service Assurance - Requests by Agency",
    "title": "Service Assurance - Requests by Agency",
    "metric_source_id": "field:8d7e5889c547d093671ed59d",
    "metric_name": "Requests", "group_name": "Agency",
    "visualization": "horizontal_bar",
    "source_zone": {"x": 800, "y": 1000, "w": 49200, "h": 98000}
  }]
}
```

The coordinates are Tableau's saved zone coordinates, not browser pixels.
The visual description tells the executor what should appear. The semantic IDs
say which definition it must bind. The caption alone is insufficient.

`service.visual_ir.instructions()` deterministically compiles that visual into:

```json
{
  "operation": "configure_chart",
  "index": 0,
  "duplicate_previous": false,
  "gallery_tab": "Bar",
  "gallery_button": "Horizontal Bar Chart",
  "expected_role": "Horizontal Bar Chart",
  "retain_metric": "Requests",
  "title": "Service Assurance - Requests by Agency",
  "replace_metric": null,
  "remove_metrics": ["Average Resolution Hours"]
}
```

The browser adapter opens the native editor, chooses that gallery item, removes
the unneeded measure from the first chart, sets the title, duplicates/rebinds the
second chart as instructed, saves, reopens and checks the result. Public API
read-back independently checks persisted dataset/metric identities and numbers.

This retained example deliberately says `consumes_mosaic_model: false`. It is real
historical visual-authoring evidence, not evidence for the new Mosaic-required
exercise. A Mosaic-backed visual must instead persist the model ID as its dataset
and retain the same metric ID. A rule that falls back to local SQL would violate
that exercise's requirement. Follow the revised operating guide for the currently
qualified required-model path and its verification status.

Constant colors now have a separate qualified source-style operation. Full fonts,
axes, geometry and interactions are still requirements needing additional rules;
storing their metadata is not the same as applying them.

## 7. The boundary that still needs human judgment

Code can decide whether a known rule matches. It cannot authorize whether billed
Revenue and collected Revenue should mean the same thing. A human supplies the
approved meaning and scoped names. An engineer implements and tests a missing
LOD/filter/relationship rule. The review CLI currently executes only deferral
and keeping conflicting metrics separately named; arbitrary policy JSON is not
an executable transformation language.

For your presentation, show both a successful rule and a correctly blocked case.
A visible exception is useful evidence of controlled automation, not a reason to
silently simplify the source business logic.

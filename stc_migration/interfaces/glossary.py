"""Shared explanations for CLI output and the TUI Learn page; no platform calls."""

TERMS = {
    "stage-debugger": (
        "Stage debugger",
        "Execution pauses at pipeline stage boundaries. Inspect saved IR, plans, contexts, logs and result evidence, then step one pending stage or continue to a breakpoint. This is not a live Python stack-frame debugger.",
    ),
    "replay": (
        "Historical replay",
        "Read immutable redacted snapshots from earlier stage boundaries without contacting Strategy. Object selection filters evidence; it does not execute a metric independently of its dependencies.",
    ),
    "debug-fork": (
        "Debug fork",
        "An offline new plan from pinned source/reference snapshots with isolated target journals. Use it to rerun extraction or a whole pipeline; qualified exact model reuse still follows the normal provenance rules.",
    ),
    "workbook": (
        "Tableau workbook",
        "A saved Tableau document containing sources, calculations, worksheets and dashboards. A readable workbook is not proof that every view executes correctly.",
    ),
    "worksheet": (
        "Worksheet",
        "One Tableau view, with its shelves, marks, calculations and filters.",
    ),
    "dashboard": (
        "Dashboard",
        "A page combining one or more views and interactions. Migrating one chart does not qualify every dashboard interaction.",
    ),
    "twb": (
        "TWB",
        "The native XML workbook definition. It references data; it is not a snapshot of the complete source database or all runtime results.",
    ),
    "twbx": (
        "TWBX",
        "A package containing a TWB and potentially local data/assets. The CLI fingerprints both the package file and the inner workbook definition.",
    ),
    "warehouse": (
        "Independent warehouse",
        "PostgreSQL holds the demo data independently of Tableau and Strategy. Both platforms access it; matching source data alone does not prove matching analytics.",
    ),
    "sds": (
        "Secure Data Service (SDS)",
        "The existing service connecting Strategy Cloud to the local warehouse. It does not translate workbook logic or author charts.",
    ),
    "grain": (
        "Grain",
        "What one row/result represents: one request row versus one aggregate per agency. Joins or grouping changes can change grain and multiply values.",
    ),
    "attribute": (
        "Attribute / dimension",
        "A category used to group/filter results, such as Agency. Its name alone does not prove a unique business key or valid relationship.",
    ),
    "metric": (
        "Metric / measure",
        "A numeric calculation such as COUNT(unique_key). Reusing one saved metric identity differs from copying its formula into separate reports.",
    ),
    "fact": (
        "Fact",
        "A quantitative business observation at a defined grain. This POC exposes physical-column forms; it does not automatically infer a complete enterprise fact schema.",
    ),
    "mosaic-model": (
        "Mosaic model",
        "A reusable semantic definition of source tables, attributes and metrics. The qualified consumer references the model through a saved report.",
    ),
    "mosaic-schema": (
        "Mosaic schema",
        "A broader shared semantic structure and relationships. Creating a standalone model does not establish an enterprise conformed schema.",
    ),
    "cached": (
        "Cached / in-memory",
        "Data is published into Strategy for execution. Publication and query checks are required; live SQL expressions are not automatically valid cached expressions.",
    ),
    "live": (
        "Connect-live",
        "Queries access the underlying source. Live-model qualification is separate from cached publication and dashboard-consumption qualification.",
    ),
    "ir": (
        "Intermediate representation (IR)",
        "The framework's canonical description of Tableau sources, fields, formula dependencies and visual metadata. It is not directly a vendor import format.",
    ),
    "model-plan": (
        "Model plan",
        "A target-specific proposal containing source bindings, attribute definitions, metric expressions and exceptions. An offline preview has unresolved target IDs.",
    ),
    "visual-plan": (
        "Visual plan",
        "Source-derived category, measure, chart type and layout requirements, plus deterministic UI instructions. Metadata retention is not complete formatting translation.",
    ),
    "preview": (
        "Offline preview",
        "Locally compiled source/target contract. Placeholder/unresolved IDs are not vendor-created objects or successful import evidence.",
    ),
    "source-id": (
        "Source object ID",
        "A framework identity scoped to a source revision/object. A caption such as Revenue is not a globally unique identity.",
    ),
    "target-id": (
        "Target object ID",
        "An ID actually returned by Strategy for a model, report, dashboard, attribute or metric. The adapters preserve and verify these identities.",
    ),
    "source-hash": (
        "Source definition hash",
        "Fingerprint of the native TWB bytes. Source revisions, plans, decisions and results are bound to matching definitions.",
    ),
    "file-hash": (
        "Source file hash",
        "Fingerprint of the whole saved file. For TWBX this differs from the inner TWB hash and catches changed package assets.",
    ),
    "plan-hash": (
        "Plan hash",
        "Fingerprint of a particular adapter plan and its bindings. Evidence from a different plan does not qualify a new plan.",
    ),
    "snapshot": (
        "Snapshot",
        "A preserved source/reference revision under a named run. Editing a snapshot blocks execution; it does not silently update approved inputs.",
    ),
    "run": (
        "Named pipeline run",
        "A durable local record with a spec, source/reference snapshots, stages, artifacts and logs. A run name is not a vendor dashboard ID.",
    ),
    "stage": (
        "Pipeline stage",
        "One operation: extract, model, model-check, dashboard, visual or dashboard-check. --until stops after a selected stage; resume keeps completed stages.",
    ),
    "journal": (
        "Deployment journal",
        "Records requests, outcomes and returned IDs. Preserve it on failure; deleting it can cause duplicate objects or lose unknown-write evidence.",
    ),
    "idempotency": (
        "Idempotency / safe reuse",
        "The adapters reuse known matching identities and guard uncertain outcomes. It is not permission to blindly replay a request whose outcome is unknown.",
    ),
    "changeset": (
        "Changeset",
        "An isolated modeling edit scope that can be committed or discarded. Creating an object in an uncommitted changeset is not persistent deployment proof.",
    ),
    "publication": (
        "Publication",
        "For cached models: populate/publish the cache. For dashboards: add the result to the user's Library. These are different operations; neither alone certifies parity.",
    ),
    "binding": (
        "Semantic binding",
        "The verified dependency chain dashboard -> report -> Mosaic model -> exact attribute/metric IDs. Matching captions alone are insufficient.",
    ),
    "sql-fallback": (
        "Report-local SQL route",
        "An explicitly selected adapter compiling supported logic into a report dataset. It does not consume Mosaic and is never silently substituted after Mosaic rejection.",
    ),
    "profile": (
        "Validation profile",
        "The declared table, grouping keys, metric mappings, reference SQL, genuine Tableau exports and tolerances used for reconciliation.",
    ),
    "crosstab": (
        "Tableau crosstab reference",
        "Actual values copied/exported from Tableau at known filters/grain. Expected numbers typed into a file are not genuine source evidence.",
    ),
    "reconciliation": (
        "Numerical reconciliation",
        "Comparison of results using equivalent keys, filters, metric definitions and aggregation grain. A warehouse match alone does not establish Tableau agreement.",
    ),
    "tolerance": (
        "Numerical tolerance",
        "The explicit accepted absolute difference. Do not loosen it merely to pass a failed check; exact COUNT comparisons use zero.",
    ),
    "null": (
        "NULL",
        "A missing value. COUNT(column) excludes NULLs and preserves non-NULL duplicates; COUNT DISTINCT and row count answer different questions. The diagnostic has 105 rows, 103 non-NULL key occurrences and 100 distinct keys.",
    ),
    "lod": (
        "Level of Detail (LOD)",
        "A Tableau calculation fixing, including or excluding grouping levels. Grain and filter-order behavior need a dedicated qualified conversion; a simple SUM is not a general replacement.",
    ),
    "table-calculation": (
        "Table calculation",
        "A calculation depending on a view's partition, order, frame or addressing. Formula text alone does not authorize a guessed translation.",
    ),
    "visual-parity": (
        "Visual parity",
        "Agreement of appearance for specified source/target states and dimensions. Native bar type and correct numbers do not establish identical fonts, layout or interactions.",
    ),
    "functional-parity": (
        "Functional parity",
        "Equivalent filter, parameter, drill, action and navigation behavior across tested states. A static screenshot does not prove it.",
    ),
    "security-parity": (
        "Security parity",
        "Equivalent access and data visibility, tested with authorized and denied personas. A successful administrator query is insufficient.",
    ),
    "full-acceptance": (
        "Full migration acceptance",
        "Matching source execution, Tableau numerical evidence, visual, functional and security gates for the stated scope. Pipeline completion alone is not full acceptance.",
    ),
    "retained-evidence": (
        "Retained versus fresh evidence",
        "Status/inventory summarize local retained files. Validate re-queries real targets. A retired object can have valid historical evidence without being currently available.",
    ),
    "review": (
        "Human review",
        "A finding needing an approved business decision, missing engineering rule, source evidence or operator investigation. Unknown semantics stay explicit rather than being guessed by AI.",
    ),
    "decision": (
        "Review decision / overlay",
        "A source-revision-bound human declaration. Current actions are defer and keep conflicting metrics separately named; recording a decision does not deploy or waive acceptance gates.",
    ),
    "read-only": (
        "Read-only vendor checks",
        "No persistent model/dashboard authoring. Query APIs may still create transient execution instances and local validation files.",
    ),
    "headless": (
        "Headless UI authoring",
        "A scripted browser operates normal Library controls without taking over the Windows desktop. Selectors are release-sensitive; this is not a supported chart-authoring REST contract.",
    ),
    "ossie": (
        "Candidate Ossie YAML",
        "Locally validated semantic interchange output. Schema validity does not prove successful Mosaic Studio import or numerical equivalence.",
    ),
    "paths": (
        "Paths in this workspace",
        "CLI/TUI fields use Ubuntu/WSL paths such as inputs/demo/example.twb. Artifact inspection is restricted to output directories and cannot expose arbitrary system files.",
    ),
    "inventory-id": (
        "Inventory object ID",
        "The framework ID printed by list/show, such as dashboard:<hash>. It is different from a raw vendor GUID; use the printed inventory ID for object-detail and artifact lookups.",
    ),
    "committed": (
        "committed",
        "True means the modeling changeset was persisted. It does not establish populated cached data, correct results or a completed dashboard.",
    ),
    "published": (
        "published",
        "For a cached model, data publication completed. Dashboard Library publication is a different operation. Freshness and reconciliation still need their own evidence.",
    ),
    "reconciliation_passed": (
        "reconciliation_passed",
        "The configured numerical comparisons passed for their recorded scope. It is not proof of every possible metric, filter, grain or user persona.",
    ),
    "consumes_mosaic_model": (
        "consumes_mosaic_model",
        "True identifies a model-backed binding that must preserve the model and semantic object IDs. False identifies a separate report-local route, even if a similar model exists.",
    ),
    "full_migration_verified": (
        "full_migration_verified",
        "The pipeline does not set this true merely because its stages passed. Full source, numerical, visual, functional and security acceptance remains separate.",
    ),
    "scope": (
        "Evidence scope",
        "The exact source revision, metrics, keys, filters, aggregation level and personas covered by a check. Evidence should not be extrapolated beyond that scope.",
    ),
    "parameter": (
        "Parameter / prompt",
        "A runtime input with a type, default and allowed values. Inventorying it does not create equivalent target interaction behavior.",
    ),
    "filter-context": (
        "Filter context",
        "Which rows and calculation contexts apply. Source, context, dimension, metric and action filters can affect results differently; matching table data alone is insufficient.",
    ),
    "exception": (
        "Exception / unsupported operation",
        "A recorded missing rule or qualification boundary. Read its adapter scope: an offline semantic exception does not prove that every visual adapter is incapable of the operation.",
    ),
}
STATE_DETAILS = {
    "debug_paused": "Execution stopped before the next stage. Inspect current artifacts or saved snapshots. Step executes one pending stage; continue crosses this breakpoint once and observes later breakpoints.",
    "succeeded": "Configured stages passed. Full visual, functional and security acceptance remains separate.",
    "ready": "Offline checks and required references are present. Vendor execution has not been proved by planning.",
    "needs_reference": "The source plan exists but genuine Tableau references must be attached before deployment.",
    "needs_review": "Planning rejected a source pattern or input. Inspect the recorded reason and artifacts; correct it in a new named plan.",
    "running": "A stage is executing. Inspect progress/logs rather than starting a second writer.",
    "failed": "A stage stopped on an error. Earlier completed stages remain recorded; inspect the diagnostic before resume.",
    "interrupted": "Execution was interrupted. A vendor request or UI edit may need investigation before a safe retry.",
    "pending": "For stages: not started. In a request journal: an attempted request may be in flight or uncertain after interruption; do not blindly replay it.",
    "awaiting_next_stage": "The user-requested --until point completed; resume continues remaining stages.",
    "partially_validated": "Selected checks passed, but other pipeline stages remain incomplete.",
    "query_verified": "A model query executed successfully. Inspect reconciliation_passed and the compared scope separately.",
    "migrated": "Matching source execution, Tableau numerical comparison, visual, functional and security gates passed for this object's scope.",
    "target_verified_source_or_parity_pending": "Retained numerical checks passed, but one or more source/full-parity acceptance gates remain open.",
    "not_migrated": "No matching saved target evidence was found; this is an inventory state, not a source-parser failure.",
    "target_created_unverified": "A target identity exists, but the required checks are incomplete.",
    "candidate": "An offline rule matched. Import, vendor execution and equivalence are not established by this label.",
    "manual_review": "The source expression or business interpretation needs a reviewed rule or decision.",
    "blocked_dependency": "An input calculation/reference cannot yet be converted safely.",
    "target_manual_review": "Source interpretation may be known, but the target conversion/type/execution rule is not qualified.",
    "retired": "The object was deliberately removed. Its evidence is historical; it cannot be revived by resuming an old journal.",
    "retained_evidence_only": "Local artifacts are available. This label is not a fresh assertion that the remote object still exists.",
    "partially_executed": "Some genuine Tableau view/export evidence exists; it does not qualify every workbook view, interaction or persona.",
    "not_verified": "The required evidence has not been established.",
    "historically_authored": "Retained history identifies genuine source authoring, not a fresh full-workbook execution.",
    "executed_with_exports": "Matching source execution/export attestation is recorded; inspect its exact scope.",
    "vendor_load_failed": "The actual vendor loader failed for this exact source revision.",
    "parse_failed": "The framework could not read the file into the expected source description.",
    "warehouse_verified": "Target values match the declared warehouse reference, without necessarily matching actual Tableau results.",
    "tableau_verified": "Retained target/Tableau numerical comparison passed for the specified keys, metrics and context.",
    "outcome_unknown": "A vendor request did not yield a known result. Inspect existing target identities before retrying.",
    "received": "A response was received. Its HTTP status and semantic checks determine success; received alone is not acceptance.",
    "committed_not_executed": "Persistent model metadata exists, but runtime results are not yet qualified.",
    "created_uncommitted": "Object created in an edit scope; persistence is not established until commit.",
    "publish_status_complete": "The cached publication job completed; query/reconciliation gates remain separate.",
    "partial_execution": "An initial genuine Tableau view/export was exercised. Remaining workbook views, dashboard states and personas are not implied.",
    "load_or_export_failed": "The source qualification attempt could not finish native loading or export. Inspect the actual error; parsing alone does not establish native execution.",
    "load_failed": "A source load failure is recorded for this revision. A corrected source must be tested again rather than inheriting old success.",
    "planned": "A target definition was prepared. No persistence or runtime equivalence is established by this label.",
    "unsupported": "This adapter lacks a qualified rule for the operation. It is not a universal claim that all vendor interfaces or all adapters are incapable.",
    "blocked": "A required input, dependency, decision or integration capability is missing. Other independent supported objects may still proceed.",
    "unverified": "The relevant acceptance evidence has not been established.",
    "verified": "A particular recorded gate passed. Inspect which gate and scope; this is not automatically full migration acceptance.",
    "not_executed_offline": "The offline compiler did not execute a vendor operation. Inspect the separate deployment/validation artifacts for actual execution evidence.",
    "not_published": "Model metadata may exist but cached data publication is not complete. Do not treat an empty or unpublished cache as a populated consumer.",
    "not_applicable_connect_live": "This is a live model, so the cached-publication workflow does not apply. Actual live querying/reconciliation is still required.",
}


def entries(states):
    result = [
        {"key": k, "section": "terms", "title": title, "description": description}
        for k, (title, description) in TERMS.items()
    ]
    for key in sorted(set(states) | set(STATE_DETAILS)):
        result.append(
            {
                "key": key,
                "section": "states",
                "title": key,
                "description": STATE_DETAILS.get(
                    key,
                    states.get(key, key).rstrip(".") + ". Inspect the related evidence and scope.",
                ),
            }
        )
    return result


def lookup(states, query=None, section="all"):
    rows = [r for r in entries(states) if section == "all" or r["section"] == section]
    if query:
        exact = [r for r in rows if r["key"].casefold() == query.casefold()]
        if exact:
            return exact
        rows = [r for r in rows if query.casefold() in (" ".join(r.values())).casefold()]
    return rows

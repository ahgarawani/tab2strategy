# Departmental estate stress qualification

The new test estate is specified in `config/stress_estate.json`. It exercises
multiple teams without making runtime business-governance decisions. Python
compiles exact rules; unknown cases become review records. There are no LLM calls
in the estate generator, planner, UI executor or reconciliation path.

**Retained execution on 14 November 2026:** eight genuine Strategy cloud dashboards
and twenty native visuals passed save/reopen, DOM and independent numerical checks.
Four unsupported dashboards were rejected. The combined report contains thirteen
review findings, including the Revenue definition conflict. All 69 local tests
passed with PostgreSQL contracts enabled. The source candidates remain unexecuted
in Tableau. See local execution report (`outputs/stress_estate/REPORT.md`) and
local review queue (`outputs/stress_estate/review_queue.json`).

## Reproduce

Run from the repository root in the existing WSL virtual environment:

```bash
.venv/bin/python tools/qualification/build_stress_estate.py
.venv/bin/python tools/qualification/run_stress_estate.py
.venv/bin/python tools/qualification/run_stress_estate.py --commit
```

The generator reads existing synthetic warehouse tables and writes only under
`outputs/stress_estate`. It does not change the warehouse or take over Desktop.
The planning command writes candidates and review reports without logging into
Strategy. The commit command uses the existing cloud project and source binding,
creates reports and dashboards, authors charts through headless Playwright, saves,
reopens, queries actual chart data and reconciles it. Qualified candidate targets
are added to the same user's Library. No other users are messaged.

To qualify one dashboard:

```bash
.venv/bin/python tools/qualification/run_stress_estate.py --commit --dashboard 'FIN | Commercial Summary'
```

A subset run reports that subset; a complete run rebuilds the estate-wide summary.
Independent workbook workers can use `--workbook finance_commercial`,
`--workbook finance_collections`, `--workbook it_service` or
`--workbook network_assurance` with `--commit`. They write separate batch summaries.
After those finish, `tools/qualification/run_stress_estate.py --collect` rebuilds the combined
summary and review queue from matching retained results without vendor operations.
Collection is explicitly historical evidence, not a fresh reconciliation run.
Each deployment has its own journal. A matching completed run reuses persistent
IDs; changed plans and uncertain prior writes stop for review. Do not delete
journals to bypass that guard. Rerunning a planner is not proof that a new vendor
execution occurred.

## Test specification

| Department / team | Source | Dashboards / worksheets | Distinct behaviors |
|---|---|---:|---|
| Finance / Commercial BI | billing.invoice_payments | 3 / 6 | Billed Revenue, invoice COUNT, write-offs, Digital filter, unsupported customer LOD |
| Finance / Collections Analytics | billing.invoice_payments | 3 / 6 | Collected Revenue, mean bill, different captions/orientations, unsupported running total |
| IT Operations / Service Assurance | itops.service_tickets | 3 / 6 | Ticket COUNT, guarded mean resolution time, non-NULL resolved count, P1 filter, unsupported window calculation |
| Network / Radio Performance | networkops.cell_incidents | 3 / 6 | Incident COUNT, summed downtime and subscriber impacts, Critical filter, unsupported pie/distinct expression |

There are **four workbooks, twelve dashboards and twenty-four worksheets** in
this generated specification. Eight dashboards / twenty visuals are intended to
qualify under the new bar rules. Four dashboards are intentional rejection cases.
These counts describe generated candidates, not genuine Tableau executions or
completed like-for-like migrations.

The teams have separate workbook identities, datasource identities, captions,
worksheet titles, metric definitions and grouping labels. Style intent is recorded
per team. Palette/font parity is not implemented; target geometry uses Strategy's
automatic tiling and is reported as a formatting gap. These fixtures are derived
from the known native seed, not independently authored holdouts.

## Source authoring boundary

Earlier wording suggesting that a Tableau API could directly construct these
visuals was too broad. Official interfaces have different responsibilities:

- [REST publishing](https://help.tableau.com/current/api/rest_api/en-us/REST/rest_api_concepts_publish.htm)
  uploads existing workbook/data-source files.
- [VizQL Data Service](https://help.tableau.com/current/api/vizql-data-service/en-us/)
  queries data independently of a visualization; it does not establish a workbook
  layout-authoring interface.
- [Document API](https://tableau.github.io/document-api-python/) describes itself
  as unsupported and explicitly excludes creating files from scratch.

Here the generator changes copies of a genuine native workbook's XML. That is an
experimental file-generation technique, not an officially supported chart API.
No Tableau Server URL/PAT is configured in this workspace. The source manifest
therefore records `source_tableau_execution_verified: false`. The new files must
be opened and executed in real Tableau, or published and validated through a real
Tableau deployment, before any source equivalence claim. Existing golden workbooks
and their retained exports remain separate evidence.

## Code boundaries

- `tools/qualification/build_stress_estate.py`: explicit fixture catalog plus warehouse
  metadata → deterministic seed-derived TWBs, normalized IR and source manifest.
- `service/adapters/dashboard_translation.py::plan_visual_dashboard`: source XML/IR →
  visual bindings, fixed filters, SQL projections and hashed deployment plans.
- `service/domain/visual_ir.py`: typed visual objects and pure instruction compilation.
- `service/adapters/strategy_ui.py`: execute the compiled public UI controls with strict
  locators and assertions. It chooses no measures, labels or semantics at runtime.
- `scripts/author_visual_dashboard.py`: headless login/session/save/reopen driver;
  preserves the existing two-bar adapter and dispatches the new plan revision.
- `service/adapters/stress_validation.py`: independently aggregate physical rows in Python.
- `service/adapters/strategy_query.py`: validates semantic IDs and complete row-category
  responses; additionally decodes the observed single-metric column-category
  topology used by vertical bars, rejecting missing or ambiguous headers.
- `tools/qualification/run_stress_estate.py`: orchestration, durable journals, references,
  actual native chart queries, reconciliation, mappings and review evidence.

The existing public REST report/dashboard bootstrap remains in use. Visualization
authoring goes through the Library UI; no private authoring endpoints or internal
metadata writes are introduced. The UI adapter is version-sensitive and must be
requalified after vendor UI changes.

The new planner supports one direct PostgreSQL table, one shared physical text
grouping, one unique metric per chart, one to four horizontal/vertical bars,
physical COUNT, numeric SUM/AVG/MIN/MAX, and the qualified guarded minute-duration
AVG rule. Shared fixed categorical member filters become SQL predicates; interactive
filter controls are not recreated. Different per-chart filters/grains, parameters,
LOD/table calculations, extra encodings and unsupported marks are rejected.

## Decisions that require humans

The `review_queue.json` and CSV contain stable review IDs, source hashes, scope,
status and reasons. They are generated findings; record decisions separately and
implement any approved mapping as a reviewed configuration/rule change. Editing a
finding does not silently authorize a new conversion rule.

Commercial Revenue is SUM(billed_amount); Collections Revenue is
SUM(collected_amount). Their definitions and target objects stay separate.
A deterministic same-caption/different-definition check flags the potential
conflict. It does not choose a canonical metric, declare one incorrect, or infer
that similarly named source fields are interchangeable.

Other review scopes include unsupported object conversion, missing genuine source
execution, formatting normalization and execution failures. A blocked dashboard
does not block other independently eligible dashboards. Unknown write outcomes
require reconciling the journal and target identity before retrying.

## Evidence and result interpretation

Inspect `outputs/stress_estate/run_summary.json`, `review_queue.json`,
`object_mappings.json`, `source_manifest.json`, and each target's:

- `dashboard_plan.json` / `source_ir.json` and persistent deployment journal;
- `reference_manifest.json`, raw-row-derived reference CSVs and actual chart CSVs;
- `ui_authoring.json`, screenshots and `ui_run.log`;
- `validation/reconciliation.json` and chart/semantic-ID mappings.

A successful target status is **target_sql_verified_source_pending**. It requires
saved/reopened DOM verification and matching actual chart results. It is not a
successful Tableau-equivalence status. Counts use tolerance zero; numeric
aggregates and mean duration use an explicit absolute tolerance of 0.000001 in
this stress contract. This policy is not a general currency standard.

Report-local SQL preserves scoped source formulas but does not create consolidated
Mosaic semantics. Universal semantic consolidation, exact formatting, interactions,
security and estate-wide coverage remain separate qualification tasks. No source
export is fabricated from the warehouse reference.

The reference reads a repeatable-read database snapshot before authoring; the
cloud executes later. There is no cross-platform transaction. These synthetic
tables remain fixed during qualification. Changing source systems need coordinated
snapshots or revision-aware reconciliation; matching connection names alone do
not establish the same data state.

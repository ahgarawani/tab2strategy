# Generalizing the Tableau-to-Strategy migration approach

Research completed: 2026-11-13 (Africa/Cairo). Decision: continue developing the migration framework,
with an explicit supported subset and measured exceptions. The current demo is a
successful example of one translation pattern; it is not evidence of estate-wide
conversion coverage or production reliability.

This assessment combines inspection of the implementation, retained real-platform
evidence, the supplied `project_init` documents, and current official documentation
retrieved directly and through Context7. No new target objects were created for
this research. Recommendations and coverage expectations below are engineering
judgments, not vendor guarantees. No AI agent is required at migration runtime.

## 1. What is actually established

The genuine Tableau dashboard NYC311 Resolution has a genuine persisted Strategy
counterpart with two horizontal bars: Requests by Agency and Resolution Hours by
Agency. The scripts derive the selected source worksheets, titles and supported
calculations, create a Freeform SQL report and dashboard through public REST,
author the bars through deterministic headless Playwright, save, reopen, and query
the final chart results. The warehouse contains one million public NYC311 rows.

Requests matches SQL and the saved genuine Tableau export exactly across 17
agency groups. Average Resolution Hours matches within the declared `1e-6` hour
tolerance, including the precision limit of the source export. Evidence is in
`outputs/dashboard/nyc311_resolution_automated`, with dashboard ID
`33471CA28E475A0A4A06AEA40219C956`. See [the demonstration record](TWO_CHART_DEMO.md).

Important boundaries:

- This dashboard uses **report-local SQL definitions**, not the reusable Mosaic
  model. The separately deployed and queried live Mosaic model is another verified
  component; those two proofs have not been joined into the final semantic path.
- Only the selected dashboard and its two measures have this structural and
  numerical evidence. Full workbook behavior, filters, actions, security and
  pixel-perfect appearance are not established.
- Native Tableau reference exports were acquired manually. Tableau Server/Cloud
  discovery and reference acquisition have not been exercised against a real
  source estate.
- A fresh UI authoring run and an existing-target rerun succeeded. Earlier runs
  stopped on readiness/assertion failures. This is useful debugging evidence,
  insufficient for a reliability estimate.
- The previously recorded 57 passing tests include unit tests, offline contracts
  and a PostgreSQL calculation contract. They are not 57 migrated dashboards.
- Cached publication of the million-row Mosaic model timed out. A corrected native
  count expression passed a small real cached-model diagnostic; that does not
  establish large cached-model publication or arbitrary metric correctness.

## 2. Generalization by pipeline stage

| Stage | Current evidence | Generalization assessment | Work required |
|---|---|---|---|
| Content discovery/download | Source adapter exists; genuine local TWBs parsed | Strong architectural potential through supported discovery APIs | Real source access, permissions, pagination, revisions, shared datasources, lineage reconciliation |
| Native metadata interpretation | Partial TWB/TWBX parser and typed IR | Extensible, with workbook-version compatibility risk | Explicit feature detection, richer relationships/filter/interaction metadata, unknown-node handling |
| Calculation conversion | Small conservative set; duration has a PostgreSQL contract | Good for qualified expression families; complex context needs separate rules | Typed expression trees, grain, filter phase, dialect and null/precision contracts |
| Reusable Mosaic semantic deployment | Real REST-created live model queried | Promising public API surface; current subset is small | Broader native metrics, relationships, hierarchy, security, update/reuse and dashboard binding |
| Persistent report/dashboard creation | Real public REST deployment and reopen | Reusable foundation | More dataset/report types, permissions, lifecycle and failure recovery |
| Chart/layout reconstruction | Two bars authored using standard UI | Extendable by chart/layout families; release-sensitive | Declarative visualization plan and versioned UI adapters, or confirmed public authoring alternative |
| Numerical validation | SQL, Tableau exports, actual Strategy chart results | Strong reusable design | Source export automation, pagination, multiple grains, filter/user contexts, coherent snapshots |
| Functional/security validation | Selected chart structure only | Mostly unimplemented | Interaction scenarios, drill paths, parameter states, identity and denied-access tests |
| Factory operation | Same-plan journals and guarded reuse | Partial foundation | Cross-revision identity, concurrency control, compensating recovery, packaging and monitoring |

The expected unit of reuse is a **qualified translation rule**, such as a row-level
duration aggregated by AVG, or a bar chart with one category and one measure. A new
workbook can use a rule only when its semantics and required environment satisfy
that rule's preconditions. Renaming a field or changing its identifier should not
require writing a new converter. Adding a new calculation family may require one.

## 3. Supported API boundaries

### Tableau

The REST API provides workbook download and view-data export operations, with
permissions. Dashboard crosstab export can return only its first view: reconciliation
must address each required worksheet explicitly rather than treating one dashboard
export as complete. Establish source view identities and filter context, and select
the API version supported by the actual server.
[Official workbook/view methods](https://help.tableau.com/current/api/rest_api/en-us/REST/rest_api_ref_workbooks_and_views.htm).

The Metadata API is useful for lineage and dependencies, with permission-scoped
results. Its current prerequisites differ by deployment: Tableau Cloud requires
Data Management from October 2026, with a transition until June 2027 for existing
unlicensed users. Server has separate enablement requirements. Do not assume a
Desktop trial grants a complete server discovery environment.
[Official Metadata API prerequisites](https://help.tableau.com/current/api/metadata_api/en-us/docs/meta_api_start.html).

The Tableau Document API explicitly describes its file-update mechanism as
unsupported. Native XML interpretation therefore needs compatibility fixtures and
explicit failures; adopting that library would not make all workbook XML a stable,
vendor-supported authoring contract. It also does not offer general workbook
creation from scratch.
[Official Document API description](https://tableau.github.io/document-api-python/).

**Important newer alternative:** Tableau published an officially supported TWB XSD
baseline in February 2026, organized by release, with guidance for direct workbook
authoring. Its structure checks do not validate all connections, calculations or
named references, so schema validity alone cannot establish a working workbook.
This materially improves the case for scripted synthetic workbook generation and
version-aware parsing; it does not make the older Document API supported.
[Official Tableau document schemas](https://github.com/tableau/tableau-document-schemas).

The schema repository also states support exclusions for XML validation and
loadability failures despite schema validity, and excludes TWBX. Pin by document
compatibility, not application build alone: this demo's TWB declares version `18.1`
despite a `2026.3.0` Desktop source build. No schema compatibility test was performed
in this research.

From REST API 3.29 (Cloud June 2026 / Server 2026.2), Tableau also documents TWB
syntactic and loadability validation endpoints, including `validateWorkbook`.
These need a compatible real server and have not been exercised here. They do not
prove data-result equivalence or accept a TWBX directly.
[Official workbook validation methods](https://help.tableau.com/current/api/rest_api/en-us/REST/rest_api_ref_workbooks_and_views.htm#validate_workbook).

### Strategy

Strategy documents public REST creation of Mosaic models and their component
objects using changesets. That is a credible programmatic semantic deployment
route, and parts have already been exercised in this tenant.
[Create a model from scratch](https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/end-to-end/create-a-data-model-from-scratch/).

Public dashboard-instance creation from existing reports/datasets also exists;
persistence and reopening are verified in this project. This operation does not
by itself establish an arbitrary chart/layout authoring schema.
[Create dashboard instances](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-dossiers/create-instance/).

The Embedding SDK can open a new or existing dashboard in its authoring UI and
report save/close events. Its documented authoring restrictions distinguish these
functions from general consumption APIs. It is not evidence of an available
declarative persistent chart-layout compiler.
[Embedding authoring constraints](https://microstrategy.github.io/embedding-sdk-docs/add-functionality/authoring-library/).

`mstrio-py` remains useful for supported data and administration workflows. The
presence of a Python SDK does not guarantee that every UI authoring operation has
a public SDK method. Qualify specific methods against the installed release.
[Official SDK repository](https://github.com/MicroStrategy/mstrio-py).

The tenant audit retained 795 default OpenAPI paths and 1,211 with all visibility
levels. Expanded visibility includes internal/deprecated operations. No supported
arbitrary chart/layout write contract was established in that audit. This is a
bounded finding, not proof that no Strategy SDK or future release can author
charts. See [the operation-level API audit](DASHBOARD_API_AUDIT.md).

### YAML and package formats are different interfaces

Current Ossie import documentation identifies lossy behavior involving metric
levels, hierarchy, security and aggregation metadata. It also describes relationship
limitations and partial imports without an all-or-nothing guarantee. Therefore a
valid YAML file and a successful import response are insufficient: compare intended
and actual objects, inspect warnings, and reconcile semantics before acceptance.
The candidate schema pinned in this repository has not been verified by an actual
Mosaic Studio import. [Official Ossie import/export limitations](https://www2.strategy.com/producthelp/Current/Mosaic/en-us/Content/mosaic_osi_import.htm).

Mosaic model backup YAML has a different contract. The public restore API restores
an existing model from an export; it explicitly does not support creating new
models or directly editing model objects from that YAML.
[Official model restore API](https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/manage-data-models/restore-a-data-model/).

The current release notes put `.mstr` file workflows into maintenance-only support
from April 2026, with specified workflows requiring an environment feature flag.
That weakens `.mstr` package generation/import as a new migration foundation; it
does not establish a supported way to generate dashboard packages. The same notes
show evolving Mosaic features, so current documentation cannot establish that
every feature exists in a particular installed patch.
[Official Strategy release notes](https://www2.strategy.com/producthelp/current/readme/en-us/content/whats_new.htm).

## 4. Where semantic equivalence becomes difficult

### Aggregation and fixed-grain SQL projections

The current report produces one row per Agency. That is sufficient for the selected
two charts. It discards information needed for unplanned date filtering, drilling
into individual requests, or comparing alternative grouping dimensions.

For example, merging agency averages with a simple AVG is generally wrong. If one
agency has 10 eligible requests averaging 2 hours and another has 100 averaging 20,
the combined result is `(10*2 + 100*20)/110`, approximately 18.36 hours, not 11.
Retaining eligible duration sum and eligible count permits weighted recomputation
over retained dimensions. It still cannot recover dimensions or rows removed by
the original projection. Distinct counts need their own treatment; group-level
distinct counts cannot generally be summed where keys overlap.

Consequently, Freeform SQL is a legitimate explicitly scoped fallback. Making one
fixed aggregation per chart the universal target would undermine reusable metrics
and interactive equivalence. The preferred end state is source facts and dimensions
with qualified Mosaic metrics, consumed by dashboards through a validated binding.
A materialized presentation dataset generated from Mosaic might be an alternative,
but its refresh, security and retained-grain contracts would need proof; it is not
currently implemented.

### Filter order and level of detail

Identical expression text can mean different things under different filter scopes.
Tableau documents that FIXED LOD expressions are evaluated before ordinary dimension
filters, while table calculations have different placement in its operations
pipeline. Translating every filter into one SQL WHERE clause can change results.
[Tableau order of operations](https://help.tableau.com/current/pro/desktop/en-us/order_of_operations.htm).

Table calculations also depend on partitioning and addressing within the view.
Running totals, rankings and percentages need sort, partition, restart and visible
domain information, not just a function-name replacement.
[Tableau table calculations](https://help.tableau.com/current/pro/desktop/en-us/calculations_tablecalculations.htm).

These features are not inherently impossible to migrate. Each needs a verified
mapping to appropriate target metric levels, filters, SQL or presentation behavior.
Until then, the correct conversion status is explicit review/unsupported.

### Relationships and multiple sources

Tableau logical relationships differ from physical joins; flattening them into an
unconditional join can alter aggregation. Source relationship semantics and the
facts' individual grains must survive extraction.
[Tableau relationships versus joins](https://help.tableau.com/current/pro/desktop/en-us/datasource_relationships_learnmorepage.htm).

For this project, PostgreSQL timestamp behavior is the qualified duration contract.
Teradata, Oracle and SQL Server need their own SQL lowering and tests for date
boundaries, nulls, division, precision, identifiers, collation and time zones.
Reusing the PostgreSQL expression unchanged would be an unsupported assumption.
Mixed-source models also add identity matching, refresh consistency and connectivity
requirements. Simulating several schemas in one database tests logical separation;
it does not test heterogeneous drivers, authentication or database behavior.

Mosaic itself distinguishes live and in-memory models: the documented live mode
uses relational sources and excludes wrangling and publish/refresh operations;
in-memory mode stores results and supports publish/refresh. Deployment and validation
must select a suitable contract rather than assume both modes are interchangeable.
[Official query modes](https://www2.strategy.com/producthelp/Current/Mosaic/en-us/Content/adm_query_mode.htm).

### Metric conflicts and security

Two departments' Revenue metrics may differ by recognition date, refunds, tax,
currency or scope. Automation can extract definitions, identify candidate conflicts,
version them and reconcile differences. It cannot infer which policy the enterprise
should approve. Preserve both definitions and their ownership until governance
decides whether to standardize, alias or retain separate metrics. A semantic layer
makes the decision reusable; it does not decide the business policy automatically.

Source user filters, database security and content permissions must be mapped
explicitly. A shared warehouse service account and matching administrator totals
do not establish end-user equivalence. Test authorized results and denied access
for each relevant persona, including exports, caches and drill paths. A dashboard
filter is not a substitute for an authorization rule.

## 5. How far the UI fallback can extend

The working authoring script is an adapter for one UI workflow. It assumes two
charts, English labels, a fixed viewport, particular editor containers and a known
starting state. Some selections use CSS classes and `.first`/`.last`. Those choices
can become ambiguous with additional objects or an updated editor.

Playwright recommends role/label-oriented locators and warns about fragile DOM
coupling and positional selection. Auto-waiting helps locate actionable elements;
we still need application-level save completion and public semantic readback.
[Official locator guidance](https://playwright.dev/python/docs/locators).

Generalization is practical through a declarative chart plan and small adapters:

- Represent chart family, source sheet ID, category/measure bindings, aggregation,
  sort, title, formatting, filter scope and layout separately from browser clicks.
- Qualify families incrementally: grids, ordinary bars, lines and KPI cards first;
  then multi-series charts, multiple axes, maps, small multiples and custom visuals.
  This ordering is an engineering expectation, not measured estate coverage.
- Handle an arbitrary supported number of charts through stable target mappings;
  reject unsupported layout/encoding combinations before mutating the target.
- Scope actions to a uniquely identified chart. Read back actual field IDs and
  results after save, then reopen in a new session and check consumption behavior.
- Version the adapter with Strategy build, editor variant, browser, locale and
  viewport. Test upgrade compatibility before allowing production writes.
- Define recovery for a known starting grid, an already completed dashboard, and
  partial/unknown edits. Do not retry an uncertain save by blindly creating objects.

SSO/MFA, expired sessions, permissions, modal dialogs, alternate editor variants,
mobile layouts and concurrent authors require additional contracts. Headless UI
execution can run without taking over the desktop, but remains dependent on the
vendor UI. No evidence here establishes vendor support or licensing approval for
unattended authoring; confirm those deployment conditions with Strategy.

A reusable native template could reduce UI work. This project verified an in-memory
clone of an explicitly marked grid template retaining its dataset. Rebinding a
bar-chart template to another dataset, updating all field IDs and interactions, and
persisting it correctly remain unverified. Template reuse is an experiment to
qualify, not an available universal solution.

## 6. What the supplied STC files establish

The supplied assessment presentation reports 199 inventory rows, 192 unique workbook
names, 699 dashboards, 5,871 sheets and 84 workbooks exceeding 20 sheets. Its source
technology counts are led by Teradata, with sqlproxy, Oracle, Excel, SQL Server and
other sources. These are assessment-reported planning facts, not current API
discovery or semantic-feature counts.

Direct inspection of the supplied spreadsheet XML confirmed:

| Supplied extract | Observed records | Interpretation |
|---|---:|---|
| Environment Details / Usage - Active Reports | 39,018 | 183 distinct nonblank workbook names; 6,824 rows have no workbook name |
| Environment Details / Active Reports | 184 rows after header | 183 distinct nonblank workbook names and one blank row |
| Environment Details / Subscription | 335 | 72 distinct workbook names; records are not distinct migration jobs |
| Environment Details / Subscription Reports | 72 | Workbook-name list, not native workbook definitions |
| Tableau utilization export | 49,932 | 484 distinct nonblank workbook names; 14,431 blank-name rows |

The utilization export and the assessment's 192-name baseline do not describe an
already reconciled common scope. Do not add the extracts or replace the baseline
with 484: dates, sites, projects, events and stable content IDs need reconciliation.

The file named `Tableau_Site_Mapping_170926.xls` is a ZIP containing Office theme
parts and no workbook part. It could not be read as a spreadsheet. The workbook
details spreadsheet cited by the presentation is not present under that cited
filename in `project_init`. Accordingly, the aggregate workbook/sheet counts cannot
be independently recomputed from the native inventory source currently supplied.
No private workbook names, users or endpoints are reproduced here.

Local aggregate evidence and input hashes are retained in
`outputs/research/verified_inventory_counts.json`; presentation/proposal text
extractions remain in the ignored research directory.

None of these files supplies a feature inventory of native STC workbook formulas,
LODs, table calculations, actions, layouts or security rules. Therefore **no defensible
percentage of STC dashboards eligible for automatic conversion can be stated yet**.
Prioritize by usage plus business criticality, but classify conversion feasibility
from native definitions. Subscriptions and schedules are another migration workstream
outside the current dashboard demo.

## 7. Measuring reliability and coverage honestly

Track separate outcomes: feature eligibility, first-pass completion, completion
after safe retry, semantic correctness, functional/security acceptance and human
effort. A visual success rate cannot stand in for a business correctness rate.

For scale intuition only, if 100 independent UI actions each had a 99% success
probability, an uninterrupted sequence would succeed approximately `0.99^100`, or
36.6% of the time. Real actions are not independent; this is not a prediction for
the current script. It illustrates why fewer actions, meaningful checkpoints and
safe recovery matter.

Likewise, a hypothetical 99% first-pass job success rate across 699 jobs implies
about seven expected first-pass failures. That is separate from correctness and
does not mean seven dashboards require manual migration.

Under an independent, representative binomial sampling model, zero failures in
100 runs gives a one-sided 95% upper bound on failure probability of approximately
2.95%; at 300 runs it is approximately 0.994% (`1 - 0.05^(1/n)`). Repeating one
unchanged dashboard does not satisfy the representative-sampling premise. The
current small sample supports no production success-rate claim.

The retained rerun took about 2 minutes 48 seconds, including login, authoring,
save and consumption reopen. Multiplying that by 699 would not be an estate
estimate: target complexity, source acquisition, semantic deployment, validation,
retries, subscriptions and reviewer work have not been benchmarked.

Report automation coverage with denominators and scope: workbooks, worksheets,
metrics, interactions and effort are different measures. Report unique business
definitions separately from repeated uses of those definitions. Never classify
rejected features as migrated or hide manual setup inside an automated run.

## 8. Specific implementation gaps exposed by this review

| Gap | Consequence | Priority |
|---|---|---|
| Exactly two zones, shared text category, single PostgreSQL table | Current adapter cannot handle ordinary three-chart dashboards or different grains | First generalization milestone |
| Formula recognition covers a small family | Many ordinary calculations remain blocked; broad regex rewriting would be unsafe | Typed expression compiler with qualified rules |
| Final visuals consume report-local SQL | Universal semantic reuse is not demonstrated end to end | Qualify direct Mosaic-to-dashboard binding |
| Workbook hash participates in object identity | A source revision changes identities and obstructs safe updates/reuse | Stable site/content/local-object identity plus separate revision hash |
| Same-plan journals, without cross-run locking | Concurrent execution/revised plans can duplicate or conflict | Single worker initially; locking and explicit update policy before scaling |
| UI has version/locale/position assumptions | Updates or more objects can break authoring | Versioned page adapters and semantic postconditions |
| Validation rejects incomplete result pages rather than fetching them | More than the supported result window cannot be validated | Explicit pagination and complete key-set reconciliation |
| Only current context reconciled | Correct default totals can hide filter/drill/security differences | Scenario-based equivalence contracts |
| Optional new commands run in host `.venv` | Complete containerized reproducibility remains unfinished | Lock compatible dependencies and package browser/system libraries |
| Report generator says “no AI or UI migration runtime” | Wording contradicts its own UI evidence | Correct runtime label to distinguish no-AI execution from headless UI use |

The last item is a reporting defect observed in
`tools/qualification/report_dashboard_migration.py`, not a new discovery about runtime behavior.
It is recorded here without regenerating historical vendor evidence during a
research-only change.

## 9. Prioritized evidence plan

1. **Build a feature inventory and eligibility report.** Pin an appropriate official
   Tableau TWB schema and distinguish structural validity from conversion support.
   Extend read-only extraction
   to record source type, relations/grain, calculation families, filter phases,
   parameters, encodings, layouts, interactions, security references and refresh
   dependencies. Every unknown has a reason code. Output per-object support
   decisions and predicted manual work before deployment.
2. **Generalize a small chart family.** Separate the present two-bar workflow into
   a typed chart/layout plan and a release-specific authoring adapter. Demonstrate
   previously unseen native workbooks with one, three and several charts, changed
   names, mixed supported measures and changed data. Include expected rejections.
3. **Complete the semantic path.** Qualify reusable Mosaic measures and the route
   by which the final dashboard consumes them. Verify field bindings, reuse across
   two dashboards, edits, aggregation at another grain and filter behavior. Keep
   report-local fallback explicitly labelled in every mapping/report.
4. **Add one interaction with its semantics.** A date or category filter should
   alter both charts as specified. Test defaults, multiple selections, nulls,
   empty results and clearing. Then add a parameter and a drill path separately.
5. **Challenge correctness.** Use duplicate keys, nulls, unmatched joins, date
   boundaries, time zones, zero denominators, uneven group sizes and target-only
   planning periods. Test Finance, IT and Network families. Add LOD/table-calculation
   cases with known expected outcomes before enabling corresponding rules.
6. **Challenge operation.** Test fresh creation, no-op rerun, changed source,
   expired authentication, denied permission, timeout after mutation and recovery.
   Record first-pass/retry outcomes separately. Run a holdout corpus through the
   same adapter without workbook-specific edits.
7. **Measure estate coverage once native STC metadata is available.** Reconcile
   content IDs and scope, classify feature combinations, sample each important
   complexity/domain/source stratum, and report coverage and effort with uncertainty.

Suggested starting corpus: 12–20 genuine Tableau synthetic dashboards covering the
above patterns, followed by an untouched holdout set. Include independently
Desktop-authored workbooks to avoid testing only the compiler's own assumptions.
Schema-guided generated TWBs are also candidates once opened/executed in Tableau
and, when available, checked using the compatible server validation API. This is a useful
engineering qualification corpus, not a statistically sufficient estate sample.
Large row counts test execution; varied definitions and interactions test migration.

Acceptance requires correct numerical results under equivalent keys, grain,
filter/parameter state, snapshot and user permissions; persisted native objects;
and evidence that rejected features did not silently disappear. Cosmetic differences
need their own acceptance policy. Business owners should approve deliberate semantic
changes separately from like-for-like migration validation.

## 10. Vendor questions that would change the design

Ask Strategy for build-specific documentation or a supported example for:

- Persistent chart type, field placement and layout authoring from scripts.
- Cloning a native chart template while rebinding all dataset/metric/attribute IDs,
  selectors and filters, then saving a standalone dashboard.
- Supported dashboard consumption of REST-authored live Mosaic models, with the
  expected dataset/report type and privileges for this tenant.
- The supported Ossie schema/dialect for this build and a machine-readable warning
  and object-mapping contract; which gaps need additional modeling APIs.
- Unattended authoring/service-account licensing, supported authentication and
  concurrent session limits; whether UI automation is an accepted deployment route.
- Any supported server SDK alternative, including access/runtime requirements,
  before concluding that public REST plus UI is the best available authoring path.

These are specific qualification questions. They do not block extending the local
IR, rule tests, eligibility reporting or the existing qualified dashboard family.

## Recommendation

Retain the warehouse, adapters, conservative IR/compiler, public API deployment
and independent validation. Evolve them into a capability-driven migration engine.
Treat visual authoring as an independently replaceable adapter, and qualify the
Mosaic-to-dashboard path before presenting the result as semantic-layer migration.

The evidence supports further investment in scripted migration of defined patterns.
It does not yet support a universal converter, a production reliability commitment,
or a claimed percentage of the STC estate. The next convincing demonstration is a
holdout workbook converted by the same scripts, with reusable Mosaic metrics and
at least one validated interaction—not another replay of the unchanged two bars.

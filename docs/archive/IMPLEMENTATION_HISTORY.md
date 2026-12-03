# Implementation history through 19 November 2026

Updated: 2026-11-19.

The meeting workspace lists rejected planning attempts and their original reason in Review queue. Enter on a rejected run opens its retained files. Normal CLI/TUI run, resume and validate now capture replayable boundaries through the existing debugger. Earlier unsaved boundaries cannot be recovered. The local meeting rehearsal includes an extracted Requests checkpoint and a rejected Double Requests plan. The live stress rehearsal then completed Requests and Alternate COUNT Field using fresh Tableau exports, published Mosaic models and replayable Playwright instructions. Both runs are visible in the TUI. The PostgreSQL-enabled suite ran 153 tests with two optional image tests skipped. See the [generalization stress results](GENERALIZATION_STRESS_RUN.md). See the [draft modeling review policy](../team/MODELING_REVIEW_DRAFT.md).

Prior status, 2026-11-16. Local tests and real vendor execution are distinguished below.

**Debugger hardening and prepared walkthrough:** local checkpoints can now capture
planned/current artifacts without vendor execution. Boundary pause requests also
work during ordinary Run/Resume, are consumed under the run lock, and cannot be
lost by a second writer. Downstream invalidation clears stale completion fields
while preserving prior attempts. Forks retain the current source's inventory
identity, falling back to the pinned revision if the original changed. Raw CSI
arrow sequences are accepted alongside application-mode terminal keys. All 142
tests pass with PostgreSQL contracts. A source-only export passes too, with three
expected optional/environment skips. A real PTY verified raw CSI arrows and saved
checkpoint IR browsing. The ignored local `debug-walkthrough` run
was forked from genuine Requests inputs, checkpointed and replayed for the Requests
object entirely offline; no new vendor stage executed. Inventory counts and the
original golden workbook hash are unchanged. See the prepared walkthrough in
[PIPELINE_DEBUGGER.md](../PIPELINE_DEBUGGER.md).

**Data-first terminal workspace:** `./migrate` now opens actual overview/run,
inventory, review, artifact, environment and glossary records immediately, with
selection-driven inspectors and searchable full documents. The Debug page adds
stage controls, local breakpoints, immutable history/artifact browsing, source
object traces and offline forks. Long operations use a separate CLI process, so
the workspace stays usable; progress/output, explicit interruption and boundary
pause remain visible. Type/state filters, retired-target labels, empty states and
small-terminal resizing are handled directly. F2 exposes all operations and F4
all parser options; input forms are reserved for parameterized actions. The
previous command-building navigation is removed. All 137 local tests pass with
PostgreSQL contracts, including real child-process streaming/interruption tests.
Read-only tab/selection/JSON inspection was also exercised in a genuine PTY.
No vendor deployment was performed for this interface change.

**Stage debugger:** CLI `debug` adds single-stage stepping, continue-to-breakpoint,
boundary pause requests, redacted immutable artifact/context snapshots, historical
object-focused replay, explicit guarded stage reruns and offline isolated forks.
Target journals, source fingerprints, prerequisites and retirement guards remain
in force. Reruns invalidate downstream checks; target-writing reruns need the
explicit write flag. Thirteen new deterministic tests exercise this behavior; all
128 local tests pass with PostgreSQL contracts. This is stage orchestration, not
a live Python variable debugger, and no new vendor execution was performed. See
[PIPELINE_DEBUGGER.md](../PIPELINE_DEBUGGER.md).

**Repository hygiene (2026-11-16):** source, declarative configuration, tests and
current operating documentation are tracked in a local Git repository on `main`.
Credentials, trial/vendor runtimes, workbooks, generated evidence, courseware and
private study packs remain local and excluded. The root README is the setup entry
point; its previous accumulated milestones are preserved under `docs/archive/`.
Verification: all 115 tests pass locally with PostgreSQL contracts enabled. A clean
export of only staged source also runs all 115 tests successfully (three expected
skips: the opt-in PostgreSQL contract and two optional image comparisons). Staged
files were checked against configured secret values and private-key markers with
no findings; whitespace checks pass. No new vendor execution was performed. The
repository has no remote; credentials and historical evidence are not distributed.

**Tabbed interface and CLI/TUI parity:** bare `./migrate` now launches horizontal
Overview, Pipeline, Inventory, Artifacts, Reviews, Tools and Learn pages in an
interactive terminal. The previous menu subcommand is removed. All CLI operations
and their arguments (including optional/output flags) generate TUI forms from the
same argparse registry and execute the same handlers. F5 executes, F6 previews the
equivalent CLI command, and form values persist between visits. New CLI `help` and
`glossary` commands expose the TUI's help content non-interactively too.

Learn is searchable and explains source/target terminology, pipeline/model/source
states, hashes, journals, uncertain outcomes and separate numerical/visual/
functional/security acceptance. Tests enforce coverage of every CLI action/field
and every displayed state. Tab navigation, glossary lookup, CLI preview and a
read-only status action were exercised in a real PTY. All 115 tests pass with
PostgreSQL contracts. No vendor deployment was triggered for this UI change.

**Arrow-key menu:** `./migrate menu` supports Up/Down, Enter, Esc/q, Home/End and
number shortcuts through the standard terminal library. Selection highlighting
works with color disabled, and terminal state is restored on exit. Unsupported or
small terminals retain numbered input. Verified in a real PTY by navigating to
the read-only review queue. All 109 local tests pass with PostgreSQL contracts;
four new tests cover navigation, cancellation, wrapping, resize and fallback.

**Unified CLI implemented and live-verified:** `./migrate` now provides guided
menu, offline plan, artifact inspection, configure, run, semantic-only stop points,
resume, fresh validation, doctor, inventory and review modes. Human output includes
readable stage descriptions, appropriate terminal colors and paging; JSON output
is ANSI-free and progress uses stderr. Legacy `python -m service.cli control`
delegates to the same implementation. See [CLI_GUIDE.md](../CLI_GUIDE.md).

Runs retain source/reference snapshots, definition and file fingerprints (separate
for TWBX), stage status/attempts, redacted logs and explicit route/provenance. Source
or snapshot changes block execution; per-run locks prevent concurrent writers.
Exact qualified model provenance can be reused, followed by actual target checks.
The default single-bar route requires cached Mosaic; SQL fallback is explicit.

**Real cloud evidence:** run `cli-live-check-v2` reused and verified the retained
Mosaic model, created a temporary model-backed report/dashboard, authored/saved/
reopened a native blue bar and reconciled all nine groups exactly against PostgreSQL
and genuine Tableau. An editor loading timeout stopped the first UI attempt;
CLI resume completed only the pending stages without repeating model/report
creation. Standalone CLI validate then passed fresh model/chart checks without
persistent authoring or Library publication. The initial invalid-bracket naming
attempt is retained; default naming and local validation were corrected from the
actual vendor error. Both successful and failed evidence remain inspectable.

The temporary dashboard/report were retired after verification. The two retained
demo dashboards and one POC model remain; CLI history labels retired targets and
does not revive them. Full appearance, interaction and security parity remain
separate acceptance gates. The operating-guide lab now uses the CLI throughout.
All **105 tests pass**, including PostgreSQL contracts and 21 new CLI/pipeline
tests. These distinguish offline/test-adapter contracts from genuine vendor runs.

**Current active demo supersedes the historical estate counts below:** two active
native Tableau workbooks with two dashboards/three worksheets live under
`inputs/demo`. Both were opened in genuine Desktop and have genuine initial-view
exports; the Resolution dashboard was also captured. The active CLI now indexes
two target dashboards and one retained POC Mosaic model. Cleanup deleted 19 owned
POC dashboards, 16 obsolete reports and five obsolete POC models after dependency
checks. Two unrelated vendor-provided sample models remain untouched. Definitions,
ownership evidence and retirement events are retained under `outputs/cleanup`;
retired IDs cannot reappear as active objects from old journals. Original golden
source bytes are unchanged. Historical sources remain outside active inventory.

**Required Mosaic visual verified against real Strategy:** cached model
`3417F08E567F4C67AB4F2B1C0DA25751` supplies Requests metric
`5470294EE90F405DBFC16264C13AE686` to native bar dashboard
`C1FB3E1DBD40878676906499768478B9`, through report
`844549254A4A6F17B20A33AB29B64E6D`. Public read-back checks the report's cube source
and preserved semantic IDs; there is no SQL fallback. The headless browser saved
and reopened the bar with source color #2563eb. Actual chart values match fresh
genuine Tableau and PostgreSQL references exactly at nine Agency groups, totaling
103 non-NULL key occurrences over 105 diagnostic rows. Full typography, axis
caption, sizing and interaction/security parity remain incomplete.

The other retained target is Resolution dashboard
`994F55ECE144B5F5B84A61A71AF3821A`, with two horizontal blue bars; both pass fresh
Tableau/SQL numerical comparisons. Its dataset remains report-local SQL, and no
Mosaic model is retained just for it. The operating-guide exercise now exclusively
uses the required-model route. Its profile is `config/training_mosaic_validation.json`;
the older Finance SQL exercise is archived. The user's future self-authored lab is
still unexecuted. Education mapping and real IR/payload excerpts are documented in
`EDUCATION_AND_IR_WALKTHROUGH.md`. All 84 tests pass with PostgreSQL contracts.

**Hands-on framework guide:** `FRAMEWORK_OPERATING_GUIDE.md` now starts with the
business problem, vocabulary and one calculation's complete path before the CLI
reference. It includes a user-authored two-chart Finance lab, exact commands,
three-way Tableau/warehouse/Strategy validation, a separate Mosaic lab, review
examples and an unsupported-LOD exercise. The supplied
`config/training_finance_validation.json` and `.sql` profile bind the actual source
table, metrics and expected user-export locations. All 17 shell blocks pass syntax
checks; documented totals were checked against read-only PostgreSQL; offline
Finance formula/layout/profile compatibility was checked on an explicitly labeled
contract fixture. The user's future workbook and vendor lab execution remain
unverified. All 80 existing tests pass with PostgreSQL contracts enabled.

**Current verification:** 80 local tests pass with PostgreSQL contracts enabled.
The current registry contains 19 workbook records, 86 worksheet definitions and
43 dashboard definitions, including four historical candidates and contract inputs.
No dashboard passes all source, numerical, visual, functional and security gates.
These totals are inventory counts, not fully qualified migration counts.

**Presentation improvement tested against real Strategy:** the Service Assurance
pilot (`22852453A74EE3BDF4A7BC909E1E0A95`) applies exact source constant mark color
`#2563eb` to both native bars through deterministic headless Library controls,
saves and reopens consumption view. The retained screenshot confirms blue bars.
Missing/default and data-driven color semantics remain explicit unsupported cases.
This does not establish canvas/font/axis/interaction or complete visual parity.
Replay evidence is in `outputs/fidelity_pilot`; the reusable chart numerical
validator is `tools/qualification/validate_visual_dashboard.py`.

**Control and real source qualification:** `./migrate` now indexes the curated
inventory, object/target mappings, separate numerical/visual/source states, committed
Mosaic objects and persistent human decisions in a local SQLite registry. JSON
review templates support explicit deferral or separate metric naming; validated
overlays can be supplied to a new semantic deployment. Source-revision changes
invalidate stale review applicability. No business decision was approved by an AI.
See [FRAMEWORK_OPERATING_GUIDE.md](../FRAMEWORK_OPERATING_GUIDE.md).

The Desktop bridge is recovered using a workspace copy of the Windows launcher;
Windows system executable permissions were not changed. Genuine Tableau rejected
the old Finance stress candidate and several intermediate generator revisions.
Required format/datasource/dashboard/window structures were corrected against
actual load failures, which remain recorded by source hash. Twelve additional
workbooks (four enterprise plus eight complete-native-seed team variants) now load
in genuine Desktop, containing 28 dashboard and 56 worksheet definitions. Each
initial worksheet has a genuine crosstab and screenshot. This is partial execution,
not qualification of every worksheet, dashboard, action or security context.

**New genuine Mosaic example:** live model `AE7B78F2E0AD49CB87810621E17746E2`
has seven source-derived attributes and three Finance metrics: Revenue, Invoices
and Write-offs. All match independent physical-row references exactly by Channel.
Revenue also matches the genuine Tableau initial-view crosstab exactly. Direct
numeric live aggregates are explicit experimental opt-in; cached/general numeric
coverage is unverified. The LOD metric remains excluded for review. This creates
a model, not a consolidated Mosaic schema, and does not change the existing
report-local bar binding.

IR 1.1 adds field formats/semantic roles and structured filter/style/encoding/layout
metadata. Strict image comparison records image hashes/dimensions and fails any
changed pixel by default, without resizing. That is an acceptance tool, not proof
that the present visuals are identical. Full source styling/layout/interaction and
security parity remain incomplete; the control CLI does not mark those partial
targets as fully migrated.

**Focused training document:** the PDF/Word manual at
`docs/study/FOCUSED_STRATEGY_COURSE` condenses the 41 requested source courses,
prioritizes Importing and Preparing Data for Dashboards, adds guided exercises and
indexes 288 original non-setup exercises. It covers both requested Administrator
courses, six workshops and the five-course Developer path; mobile development is
excluded. Fifty selected exercise files are copied byte-for-byte with provenance
by `tools/training/prepare_focused_course_resources.py`. Rendering and preparation are
local documentation capabilities, not additional vendor execution. Rebuild the
manual with `tools/training/build_focused_course.py`, using optional
`service/requirements-docs.txt` in the isolated render-dependency directory and
the existing optional Playwright browser.

**Departmental stress estate:** [STRESS_ESTATE.md](STRESS_ESTATE.md) describes a
declarative four-workbook / twelve-dashboard / twenty-four-worksheet candidate
estate over the existing synthetic Finance, IT and Network data. The generalized
visual planner and instruction executor add one-to-four horizontal/vertical bars,
numeric aggregate rules and fixed categorical equality filters. Unknown semantics
are queued for human review; conflicting Revenue definitions remain separate.
All 69 local tests pass, including PostgreSQL contracts and eight new semantic/
rejection tests. Source generation is experimental seed-derived TWB modification;
no new candidates have been executed in genuine Tableau. Current environment has
no Tableau Server URL/PAT. Target execution evidence is maintained separately in
`outputs/stress_estate/run_summary.json`; source parity must not be inferred from
target-versus-warehouse qualification. Palette/font and exact layout parity,
interactive filters and Mosaic consolidation remain limitations.

**Stress target execution verified (2026-11-14):** eight genuine Strategy cloud
dashboards containing twenty native horizontal/vertical bars were created through
scripts, saved, reopened and reconciled against independent raw-row warehouse
references. Four unsupported candidate dashboards were rejected. The combined
report retains thirteen findings: four source-execution gaps, four formatting gaps,
four unsupported conversions and one conflicting Revenue definition. The target
status is `target_sql_verified_source_pending`; no new Tableau parity is claimed.
The run exposed and fixed a column-category response parsing defect for vertical
bars, with a retained real response and rejection tests. All four source candidates
reproduce byte-for-byte and the golden native source hash is unchanged. See
`outputs/stress_estate/REPORT.md`, mappings, review queue and per-target evidence.

**Course exercise integration:** the supplied exercise ZIP is indexed and 16
selected resources are prepared by `tools/training/prepare_course_exercises.py` with
source hashes, independent numerical checkpoints and an adapted read-only notebook.
The study pack includes [course exercises](../study/COURSE_EXERCISES.md) paired with
courseware pages. Original files remain unchanged. An invalid `2/29/2025` revenue
date is quarantined in a separate practice CSV with an explicit reconciliation
policy. These are local preparation capabilities; no archive scripts were executed
and no additional vendor dashboard or migration success is claimed.

**Presenter preparation:** [DEMO_STUDY_GUIDE.md](../training/DEMO_STUDY_GUIDE.md) and the study
pack map selected lessons from the supplied 4,913-page courseware to the actual
build. They include manual Tableau/Strategy/Mosaic exercises, individual API calls,
safe rehearsal commands, a presentation runbook and self-tests. These instructional
procedures are not additional live vendor-validation claims. Warehouse counts were
rechecked read-only; golden sources and target objects were not changed to prepare
the notes.

**API authoring qualification:** public API-only two-bar template cloning now
passes persistence/reopen and exact chart-result reconciliation. Different-dataset
template creation retained the old report and added the requested model, so it was
rejected rather than saved as migrated. Public replacement mapping remains
underspecified; its diagnostic empty-value probe returned HTTP 400. No universal
API-authoring impossibility claim is justified. See
[API_AUTHORING_QUALIFICATION.md](API_AUTHORING_QUALIFICATION.md) for evidence,
alternatives and the prepared, unsent vendor request.

**Reusable semantic consumption:** two new native dashboards use the same metric
ID from the published 105-row diagnostic Mosaic model at Agency and Status grains;
both match independent SQL exactly. This is verified cached-model/native-grid
consumption, not the million-row two-bar dashboard or new Tableau parity. A generated
three-chart filtered source candidate and SQL oracles are prepared; genuine Tableau
execution is blocked because Windows PowerShell interop now returns Permission
denied. The candidate is explicitly rejected by the current two-chart adapter.

**Generalization research:** [GENERALIZATION_ASSESSMENT.md](GENERALIZATION_ASSESSMENT.md)
reviews current code, retained vendor evidence, official integration contracts and
the supplied STC extracts. The architecture can be extended through qualified
translation rules. That assessment predates the stress adapter above; the original
genuine Tableau-parity proof remains the narrow two-chart pattern.
No estate-wide coverage or production reliability percentage is established.
Priority gaps are direct Mosaic dashboard consumption, feature eligibility
inventory, broader chart plans, interaction/security validation and safe updates.
This research added documentation and local aggregate evidence; no new vendor
deployment or broader vendor qualification was performed.

New source-side research finding: Tableau now publishes an official TWB XSD
baseline and documents workbook validation from REST API 3.29. These are candidates
for version-aware parsing and synthetic corpus generation, not yet integrated or
tested here. The older Document API remains explicitly unsupported; that finding
must not be generalized to the newer official schema and validation interfaces.

**Latest verified result:** two genuine Strategy horizontal bars for the selected NYC311 Resolution dashboard, authored by standalone Python/headless UI scripts and reconciled against SQL and Tableau exports. Requests is exact; Average Resolution Hours is within 1e-6 hours. 57 tests pass with the local PostgreSQL contract enabled. This visual path uses report-local SQL projections and a release-sensitive UI fallback; direct Mosaic visual consumption and full workbook/estate migration remain unfinished. See [TWO_CHART_DEMO.md](TWO_CHART_DEMO.md). Historical assessments below retain their original scope and are superseded by the latest milestones.

## Technical assessment

The POC has a useful independent warehouse and honest vendor integration boundaries. Retain it and evolve incrementally. A partial scripted migration engine now derives typed metadata and conservative semantic candidates from genuine Tableau workbooks. The older warehouse-view candidate generator remains separate. Full deployment and Tableau-to-Strategy parity are not yet verified.

| Capability | Implemented | Verification |
|---|---|---|
| Warehouse schemas, synthetic facts, analytical views | Yes | PostgreSQL 16 container queried locally; counts below |
| Reader provisioning | Yes | Executed successfully, including repeat provisioning |
| Reference exports and hashes | Yes | Executed in Docker; 330 Finance, 84 IT, 660 Network rows |
| Pilot catalog and exception queue | Yes | Unit tested; 63 sheets, 4 dashboards, 29 visuals remain designs |
| Tableau PAT download | Yes | No vendor login attempted; credentials unavailable |
| TWB/TWBX inventory | Partial | Offline tests plus two genuine Desktop workbooks extracted locally |
| Ossie candidates / target REST semantic deployment | Partial | Ossie import unverified; real Mosaic model committed and queried via REST |
| Strategy authentication, discovery and model authoring contract | Yes | Real cloud tenant authenticated; uncommitted model created/read/discarded; no data-bearing deployment |
| CSV reconciliation | Yes | Genuine Tableau vs PostgreSQL exports reconciled; no Strategy result exports yet |
| Native dashboard reconstruction, interactions, security | Partial native Tableau authoring | Two Desktop workbooks; Strategy reconstruction pending |
| Typed IR, dependencies, compiler and actual target mappings | Partial | Two real metrics deployed/reconciled; unsupported calculations remain explicit |
| Structured logs, atomic run manifests, resumable execution | Missing | Planned |

## Defects addressed in this milestone

- Docker 29 did not publish a port for the internal-only warehouse network. Added a dedicated bridge; verified localhost publishing.
- Schema SQL was mode 640, unreadable by container PostgreSQL. Changed to 644. Init failure previously left a live empty database; healthcheck now requires the Finance view.
- Excluded precomputed Finance rates and IT averages from candidate facts to prevent implicit SUM aggregation. Ratios are defined using additive totals. Weighted IT resolution duration requires sum/count components before it can be modeled safely.
- Pinned upstream Apache Ossie JSON Schema plus revision provenance under service/resources/ossie. Candidates use that schema's single-model document and version, replacing the legacy semantic_model wrapper. This is an upstream contract, NOT a verified Strategy release contract.
- Moved reconciliation into an independent module. Empty results cannot establish parity; asymmetric schemas, malformed rows, blank/duplicate keys, duplicate headers, nonfinite numbers and invalid tolerances are rejected or reported as failures.
- Created random local development passwords in ignored .env; credentials were not printed. Added .venv exclusion. No .git directory exists here, so tracked-file state cannot be verified until placed under Git.

## Official integration findings and unverified assumptions

[Strategy Ossie import documentation](https://www2.strategy.com/producthelp/Current/Mosaic/en-us/Content/mosaic_osi_import.htm) confirms Studio import with source and namespace mapping. Import can partially succeed: object counts and warnings must be reconciled, not just success response. Confirm installed release and feature availability before using candidates. The pinned Apache development schema may differ from the release accepted by Mosaic. ANSI_SQL and three-part source identifiers are retained; NULLIF expression acceptance still needs release testing. Never use schema validation as proof of import or semantic correctness.

[Apache schema](https://github.com/apache/ossie/blob/main/core-spec/ossie-schema.json) is pinned by commit in service/resources/ossie/PROVENANCE.json. Schema validity does not validate metric reference resolution or SQL semantics. Qualified model-level references and release-specific importer treatment need a contract fixture exported from the actual target.

[Tableau Document API](https://tableau.github.io/document-api-python/) explicitly calls itself unsupported. Direct XML inspection is best effort, not a supported universal authoring mechanism. [TSC API reference](https://tableau.github.io/server-client-python/docs/api-ref) and installed SDK signatures should be checked together because documentation generations differ. No changes to dashboard creation endpoints are justified by the current evidence. Strategy probe reads an existing definition only; mstrio is not installed or integrated.

## Known limitations

- XML extraction misses logical relationships, join predicates, full filter semantics and order, parameter domains/defaults, table calculation addressing, dependencies and actions. Risk detection is heuristic; absence of flags does not imply support. Formula text may contain literals; protect inputs/outputs as potentially sensitive.
- Finance view is monthly/region/segment grain; cannot reproduce account LOD or invoice drilldown. Targets extend beyond actual periods and the actual-driven left join excludes target-only periods. A complete target coverage reconciliation is required.
- IT team and priority are correlated by synthetic generation; Network region and dates are also correlated. Expand data variation before using these domains for coverage claims.
- Provisioning grants current tables only, does not revoke preexisting role privileges, and is not a general permission hardening tool. No schema migrations or default privileges for future objects.
- Dependency ranges and Docker tags float. Capture resolved versions for each run; lock once compatibility matrix is selected.
- Local .env is not a production secret mechanism. Optional Tableau container overlay remains untested, including vendor environment variable compatibility and host prerequisites.

## Prioritized implementation plan

1. **Local foundation (current):** validate Compose, warehouse counts, reader permissions, exports, schema contracts and regression tests; record limitations and recovery instructions.
2. **Canonical extraction milestone:** introduce versioned typed dataclasses for workbooks, scoped fields, formulas, relations, filters and parameters. Stable IDs include source identity/revision; preserve source provenance. Explicit statuses: extracted, candidate, manual_review, unsupported, validated. Unknown expressions default to manual review. Emit deterministic IR, exceptions and source-to-target mappings with null target IDs until deployment.
3. **Finance semantic contracts:** declarative metric/grain/filter specifications; additive and ratio conversions first. Account LOD, running totals, parameter switching and security remain gated. Add raw aggregation vs mart checks, missing target checks and sum/count weighted-average contracts.
4. **Pipeline reliability:** separate source/target adapters from CLI and orchestration; atomic per-run artifacts, configuration validation, structured logs, input hashes, adapter versions and resumable stage manifests. Keep one worker and PostgreSQL; no extra infrastructure needed.
5. **Vendor contract milestone:** obtain actual Tableau workbook, target Strategy build and supported authentication. Download/extract it; import a small candidate in Mosaic Studio and record field/metric counts, warnings, generated SQL and published ID. Pin a release-specific contract fixture and dependency lock.
6. **Finance Control Tower demonstration:** author genuine Tableau and Strategy dashboards using the existing recipe; capture IDs and equivalent period/region/segment exports plus parameter/filter/drill/security scenarios. Report automated/partial/manual outcomes per source object and operation. Do not infer estate automation percentages from design counts.

## Outstanding dependencies

Real Tableau access/PAT and native workbook; Strategy release/build, licenses, Mosaic privileges and real datasource; approved warehouse connectivity from both products; independent platform result exports. Genuine Tableau Desktop is now tested locally (see later milestone); Tableau Cloud/Server and Strategy remain unverified.

## Learning milestone — 2026-11-11

Added warehouse/02_learning_demo.sql and docs/training/LEARNING_DEMO.md: two invoices,
three payments, two conflicting departmental Revenue views, and an explicitly
named comparison view. Applied SQL twice successfully against local PostgreSQL;
verified monthly totals and join fanout (575 inflated versus 345 correct).
Reprovisioned readers. Existing 12 regression tests passed. This is a teaching
scenario in the shared warehouse; genuine Tableau worksheets, Strategy metrics,
independent sources and migration remain subsequent steps.

## Native authoring preparation — 2026-11-11

Added declarative learning metric contracts, learning-prepare CLI command and
TABLEAU_QUICKSTART.md. The reference pack queries PostgreSQL in a read-only,
repeatable-read transaction and records CSV hashes. Tableau authoring now uses
raw tables and workbook-local calculations, rather than hiding definitions in SQL
views. The local .env still has no configured Tableau or Strategy integration
credentials. No Desktop UI control is available in this session. Native workbook
authoring and vendor deployment require those real integration steps.

## Large-data starter milestone — 2026-11-11

The user clarified that "start simple" means simple native workbooks over a large
dataset. Imported 1,000,000 public NYC 311 records into public_data.nyc311 using
tools/qualification/import_nyc311.py. This is public operational data, not STC or synthetic
telecom data. Seven selected fields exclude addresses and narrative text. Cached
API pages, source queries, selection caveats and hashes are in ignored
outputs/nyc311_snapshot. API ordering is by source row ID, not a random sample.

tools/qualification/validate_nyc311.py authenticated as the migration reader, verified unique
keys and absence of table write privileges, and exported borough (7 groups), month
(36 groups), and agency (17 groups) references. Each request-count aggregation
reconciled to 1,000,000. Found 5,990 negative-duration rows; duration references
exclude them and preserve nulls. SQL definitions are config/nyc311_validation.sql.
All 12 existing regression tests passed. No workbook has yet been saved.

Windows UI Automation access was established through WSL interop; Tableau Desktop
2026.3 is running and authenticated. This supersedes the earlier note that no UI
access was available. The PostgreSQL connection dialog reports a missing driver.
Downloaded pgJDBC 42.7.14 from jdbc.postgresql.org, but installing it in the
vendor-documented C:\Program Files\Tableau\Drivers location was denied by Windows
permissions. User action requested to copy the driver with administrator approval.
Actual connection, native authoring, metadata extraction from these workbooks,
and Strategy deployment remain pending. GUI automation is an authoring aid, not
an official persistent-dashboard API.

## Genuine Tableau milestone achieved — 2026-11-11

Two genuine Desktop-authored workbooks now exist under inputs, connected live to
public_data.nyc311 (1,000,000 rows). Overview has 2 worksheets/1 dashboard;
Resolution is derived from Overview and has 4 worksheets/2 dashboards, including
retained overview content. See TEST_EVIDENCE.md for exact native formulas and scope.
The user installed the missing JDBC driver; the earlier driver blocker is resolved.

Native Desktop exports reconcile to independent SQL for 17 agency counts (exact)
and 17 average durations (absolute tolerance 0.000001 hours). tools/qualification/verify_native_workbooks.py
and tools/qualification/reconcile_tableau_nyc311.py record reproducible checks and hashes.
The source extractor now handles connection-tree relations without double-counting
object-graph copies and resolves a single federated PostgreSQL connection. The
regression suite now has 13 passing tests.

Next practical milestone: derive a typed IR and conservative conversion of these
actual workbook calculations. The governed target candidate must be traceable to
extracted source field IDs, including Average Resolution Hours' dependency on the
row calculation. Validate the deployed Strategy release before Mosaic import.
No Strategy or Cloud validation was performed during this desktop session.

## Scope correction and scripted compiler milestone — 2026-11-11

Migration runtime is scripts only. AI-assisted Desktop operation was fixture
creation and does not count toward migration automation. The earlier request for
Strategy access should not have displaced offline compiler development.

Implemented service/domain/workbook.py with typed dataclasses, versioned IR, revision-
scoped deterministic IDs, scoped dependencies, conservative conversion rules,
source-to-target candidate mappings, explicit exceptions and artifact hashes.
CLI: migrate-offline. Both genuine workbooks ran without UI or AI calls. The
resolution workbook yields 2 candidate calculations, 1 manual-review expression,
and 1 blocked calculated dependency. Visual/dashboard creation remains explicitly
unsupported by the implementation, not declared impossible in the vendor platform.
Candidate YAML derives from extracted workbook content and validates against the
pinned upstream development schema. Dataset-scoped metrics require actual target
release verification; no import or deployment claim is made. Generated count/rate
SQL matched independent PostgreSQL references over 17 agency groups. 18 tests pass,
including deterministic output, source gating, dependency reporting and unsupported
syntax. See SCRIPTED_MIGRATION.md for command, scope and next steps.

## Strategy target discovery and SDK — 2026-11-11

Configured the supplied Library base and user-reported build 11.6.1000.01589 in
ignored .env. Actual tenant status and deployed OpenAPI were retrieved anonymously
without UI control. The specification advertises 795 paths, including model,
table, attribute, metric creation and publication. That is advertisement evidence,
not authenticated privilege or execution validation. Native YAML restore must not
be treated as generated Ossie import. See STRATEGY_CAPABILITIES.md.

Installed optional official mstrio-py 11.6.10.101 in project .venv; verified imports.
Added SDK session/project-discovery adapter and probe script, with URL normalization,
TLS/timeouts, secret omission and cleanup tests. 21 tests pass. Authentication is
still pending local credentials or supported token configuration; no objects were
written. SDK reviewed classes do not cover every advertised Mosaic modeling route;
use documented REST for verified gaps rather than UI or AI runtime fallbacks.

Local deployment research: vendor supports Windows/Linux Intelligence Server
installations, but full Mosaic dependencies and license entitlement must be
confirmed. Legacy MEP mainstream support ends December 31, 2026; paid Extended
Lifecycle Support runs through December 31, 2028 per vendor EOS whitepaper.
A local cloud-trial license or supported turnkey Docker image is not assumed.

## Authenticated Strategy connection verified — 2026-11-11

User configured local credentials. Official mstrio-py 11.6.10.101 authenticated
successfully with TLS verification, reported Intelligence Server 11.6.1000, and
listed one accessible project. Selected that project in local .env where its ID
was previously empty. Read-only inventory found two existing sample Mosaic models;
the project datasource listing returned empty. This does not establish datasource
creation rights or warehouse connectivity. Sessions were closed; no persistent
objects were created or modified. Evidence: outputs/strategy_discovery/sdk_probe.json
and project_inventory.json. Full build suffix remains user-reported.

Official container deployment is confirmed by the Strategy Customer Managed Cloud
Service Guide (April 2026): Docker service images, Kubernetes, Strategy Operator,
and vendor-provided registry/Helm artifacts. This does not establish a licensed,
supported single-container or laptop Compose deployment. A fully local end-to-end
vendor demo remains unverified and would need compatible licensed source/target
platforms and dependent services. SDS supports a local container agent for cloud
warehouse connectivity in eligible MCE/MCS container environments, with DGS enabled;
it is a connector, not the Strategy analytics server. Trial eligibility is untested.

## Scripted target authoring contract — 2026-11-11

Implemented service/adapters/strategy_model.py and tools/qualification/strategy_model_contract.py.
A source-derived model plan was executed against the real Strategy trial through
mstrio-py transport and documented REST: create isolated schema changeset, create
connect_live model, read back its name, discard changeset, then verify HTTP 404
outside the changeset. Cleanup succeeded. Nothing was committed or published.
Evidence: outputs/strategy_contract/plan.json and result.json. This proves scripted
model-shell authoring on this tenant, not table/metric deployment or migration parity.

Read-only preflight found accessible datasource/driver metadata and schema/modeling
privileges. Database gateway entries are drivers, not proof of an SDS agent.
The REST server settings request returned 401, so DGS enablement remains unknown.
The existing datasource inventory does not establish a working POC warehouse binding.

Implemented a target binding gate: tools/operations/strategy_warehouse_check.py requires an
explicit STRATEGY_WAREHOUSE_DATASOURCE_ID, refreshes namespace/table catalogs and
checks physical column names against the workbook. Missing binding exits 2 with a
structured blocked report and no target writes. Fixture tests cover escaped catalog
IDs, refreshed reads and missing columns; live catalog execution is unverified.
Current local test suite: 24 tests pass.

Outstanding dependency: Strategy Cloud cannot reach the local loopback warehouse.
Need either a vendor-supported SDS connection with eligible trial/DGS enablement
and vendor package, or PostgreSQL hosted on a reachable service. Keep credentials
in local ignored .env, currently mode 600. No public exposure or alternate dataset
has been introduced to bypass this prerequisite.

Next milestones:
1. Establish and verify the same warehouse datasource through the binding gate.
2. Add source table/pipeline, attributes and supported compiled metrics through
   the documented model APIs; track target IDs and rerun behavior.
3. Commit/publish a data-bearing model and execute independent result checks.
4. Verify persistent dashboard authoring support separately; reconstruct and
   reconcile only after its supported interface is established.
Ossie import, published Strategy dashboards and end-to-end parity remain unverified.

## SDS route selected — 2026-11-11

User selected SDS connectivity. Current official guidance prefers Linux service
installation; its documented Linux host is RHEL 9.x. Windows container deployment
is documented but discouraged when Linux is available. For the existing Windows
POC it is a possible convenience path, subject to host resources and trial support.
Docker currently reports 16 CPUs and 14,579,269,632 bytes memory (about 13.6 GiB),
below the documented 32 GB SDS requirement. Physical Windows RAM was not checked.
No SDS package installed or resources reconfigured in this step.

Need cloud administrator confirmation of MCE/MCS container eligibility, DGS
enablement, Mosaic SDS support and compatible agent release for build
11.6.1000.01589. Obtain the vendor container package from Federated Data Connectors
if using the Windows route. The current Ubuntu WSL host is not the documented
RHEL host for Linux deployment. A separate SDS container will need an explicit
private route to PostgreSQL; its localhost is not the warehouse container.

References checked:
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/secure_data_service.htm
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/mosaic_model_sds.htm
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/sds_limitations.htm

## SDS package acquired — 2026-11-11

Downloaded the user-supplied HTTPS S3 package into ignored
secrets/sds/secure-data-service-container.zip. Size 1834241475 bytes;
SHA-256 72c6e0ec649612f6a62b070459224f0895459b2895ed387c8185005d30701b4d. Download pinned to S3 object version
PXo464z210P5g0U1JZug7lEvgUbse7C1. All nine ZIP members passed CRC checks.
Local receipt: secrets/sds/download_provenance.json. No vendor signature or
published checksum was provided, so CRC/hash are integrity and traceability checks,
not independent vendor authenticity verification.

Inspected configuration and launchers without executing them. Package names
image dgs-sds:m2610-.-11.6.1000.00564 and a matching updater. Supplied Compose
publishes host ports and gives the updater Docker socket access. Review deployment
configuration and private warehouse networking before starting. No Docker images
loaded, containers started or cloud settings modified. Resource sufficiency,
trial/DGS enablement and release compatibility remain outstanding.

## SDS deployed and registered — 2026-11-11

Loaded the acquired vendor image and deployed through docker-compose.sds.yml with
named volumes, localhost ports, outbound networking and private warehouse access.
Added tools/operations/start_sds.sh and tools/operations/verify_sds.py. Native listener and web UI
started; HTTP 200. Real cloud authentication and command channel CONNECTED, cloud
agent inventory lists stc-sds-agent. Restart preserved settings and restored the
connection automatically. Local read-only database login configured in SDS.

Network-namespace psql query returned all 1,000,000 rows with no DML privileges;
container curl reached cloud with TLS verification. These are local connectivity
checks, not Strategy/SDS driver query execution. Reports: outputs/sds/local_checks.json
and registration.json. 24 unit tests pass; shell syntax and Python compilation pass.
Cloud registration reported IServer 11.6.1000.00739, Library 11.6.1000.00429J,
which differ from the earlier user-reported full build; do not assume release parity.

DGS reachability/agent registration is now tested, replacing the previous unknown.
The Strategy warehouse datasource binding is still missing: the public reviewed
REST schema/docs did not establish SDS routing configuration. No speculative cloud
datasource was created. Need verify this interface or perform documented one-time
Mosaic source setup, then execute catalog and numerical checks through the real
cloud-to-SDS route. See SDS_SETUP.md for exact connection values and remaining work.

Bootstrap used local endpoints observed in the vendor SDS UI; their public API
support is unverified and exploratory scripts are not shipped as migration adapters.
Host RAM/OS remains below/outside documented deployment requirements; 8 GiB POC cap,
about 487 MiB observed idle, no load validation. Packaged client logs trust-all TLS
behavior; SDK/curl verification does not validate agent channel certificate checking.
Vendor updater omitted; deployment pins the image and needs explicit upgrade handling.

## Real Strategy-to-PostgreSQL datasource verified — 2026-11-12

Discovered USING_DGC_ID and USING_DGC_NAME in the tenant's supplied connection
editor (mojo-di.js, SHA-256 17bf160e24cebe911f99f2395e707f3bdab7646bca5be74ef777473bf782adb1).
These connection-string keywords are empirically verified on this tenant;
public keyword documentation/other-release compatibility remains unverified.
The public REST connection-test route returned its documented 204 success.

Implemented typed SDS PostgreSQL config and REST provisioning adapter in
service/adapters/strategy_datasource.py; tools/operations/provision_strategy_sds.py creates a
persistent datasource and saves its ID locally. Repeated execution reused the
same datasource without creating duplicates. Drift refuses overwrite. Cloud
metadata has placeholder credentials; real reader password stays in SDS. No UI
or AI runtime was involved. Serial/name-based provisioning only; concurrency and
cross-release behavior need further engineering.

Real catalog inspection exposed a deployed/spec discrepancy: actual table columns
are under columns, advertised TableSchema uses columnInfo. The binding adapter now
supports both explicit shapes and rejects unknown responses. The refreshed catalog
matched public_data.nyc311 and all seven workbook physical columns. The cloud
preview/count route returned 1,000,000 total rows, matching independent local SQL.
Evidence: outputs/strategy_discovery/warehouse_binding.json and outputs/sds artifacts.
This supersedes the missing datasource blocker; cloud-to-local warehouse querying
through SDS is now tested. It does not establish metric or dashboard parity.

28 local tests pass, including successful empty-204 handling, idempotent reuse,
drift refusal, unsafe connection value rejection and catalog response variants.
Generated settings stay in ignored .env, mode 600. No source table or data-bearing
Mosaic model was published in this milestone. Next: use the verified datasource
ID to build a source-derived model table, attributes and supported compiled metrics,
then commit/publish and reconcile outputs with Tableau/SQL. Continue separately
verifying persistent dashboard authoring. Existing host sizing/TLS limitations apply.

## Genuine source-derived Mosaic model and reconciliation — 2026-11-12

Implemented service/adapters/strategy_deploy.py and service/adapters/strategy_query.py plus deployment,
validation and reporting commands. The adapter reads the native resolution workbook,
normalizes it, compiles supported calculations and uses public modeling/workspace
APIs to create a table, seven direct-column attributes and Requests/Closed Rate
metrics. No AI/UI runtime, hardcoded dashboard recipe or YAML restoration was used.

Real contract build created/discarded all planned definitions. A subsequent run
committed model 076102FE11934BB0ABFF7422807C85B9, named
STC_Migration_49d09d176ae6_714f2b64. Model read-back and v2 cube-instance execution
returned genuine data through SDS. Same-plan rerun verified/reused the existing
model, source table, attribute expressions and metric definitions without duplicates.
Temporary workspaces and changesets were deleted successfully.

Release findings: minimal workspace request succeeds; datasetServeMode=connect_live
in that request failed despite advertised schema support. Source import needed a
longer timeout. Connect-live models reject cache publication with ERR006; the real
committed model is directly queryable. Publication is recorded as not applicable,
not successful cache publication. These findings are verified on this tenant only.

Verified numerical coverage:
- Agency grain: 17 groups, Requests exact against SQL and saved genuine Tableau
  crosstab; Closed Rate against independent SQL within absolute 1e-12.
- Borough grain: 7 groups, both metrics against independent SQL with the same
  tolerances. All groups included, including 8,609 NULL-borough requests. Explicit
  NULL-label normalization rejects ambiguous SQL empty keys and label collisions.
No mismatches in these contexts. Closed Rate does not yet have a Tableau export.

Generated source IR, actual object mappings, exception list, request/response
artifacts, canonical result CSVs, migration report and hash manifest under
outputs/mosaic/nyc311_resolution. Details/reproducible commands: MOSAIC_MIGRATION.md.

Resolution Hours remains manual review and Average Resolution Hours blocked by
that dependency. All four worksheet and two dashboard operations remain explicit
exceptions. No persistent Strategy dashboard was authored. Filters, parameters,
LOD, table calculations, drilldowns, interactions, alternate sources/joins,
zero-denominator execution and full workbook parity remain unverified.

Known limits: PostgreSQL ApplyAgg subset, private target folder, SDK-version-coupled
response parser, serial same-plan reruns only, no cross-revision deduplication or
automatic uncertain-commit recovery. Live schema changes can invalidate optional
pipeline caches. Fresh source imports are the default. Existing SDS sizing/TLS
limitations remain. Next milestones: extend calculation/dependency rules and
validate persistent dashboard authoring/import through a supported interface.

## Numeric-type correction and final verified scope — 2026-11-12

A final runtime check caught ApplyAgg metrics inferred as text, despite correct
numeric-looking values. Corrected the owned model through documented metric PUT
and model PATCH operations in a changeset; model ID is unchanged, current name is
STC_Migration_49d09d176ae6_80a46cc9. Adapter revision v2 requests explicit int64 and
numeric metadata, checks creation read-back, and rejects text result types/wrong
semantic object IDs. A fresh real typed contract build passed and was discarded.
Same-plan rerun verified/reused the typed persistent model.

Runtime results now have Int64 Requests and double Closed Rate. The typed rates
are returned at ten fractional decimals. Therefore the strict 1e-12 rate comparison
FAILS; its evidence is retained. The active POC profiles explicitly accept absolute
1e-10, with observed maximum errors 4.992446668e-11 (17 agencies) and
3.671568301e-11 (7 borough groups). Requests remains exact vs SQL at both grains
and vs saved Tableau agency export. Earlier 1e-12 matches were on the initial
text-typed output and are superseded by this typed-result finding. Rounding location
within the vendor stack is unverified; no full-precision rate equivalence claim.
This limitation is surfaced separately in the migration report, not silently waived.

38 local tests pass. Added real typed-response parsing, semantic-ID/text-type
rejection, NULL-bucket preservation/ambiguity rejection and numeric-error evidence
checks. Deployment/report artifacts include canonical IR, real target IDs, raw
queries, independent references, per-metric validation coverage, explicit remaining
exceptions and a hash manifest. Counts/rate validations cover all rows without
filters; no broader workbook parity is claimed.

Current target deployment/query CLIs run in host .venv with optional SDK. Docker
packaging of those new commands remains pending. General cross-revision upgrades,
concurrent runs, filtered/zero-denominator tests, unsupported calculations and
persistent dashboard authoring remain outstanding. See MOSAIC_MIGRATION.md.

## Persistent dashboard API milestone — 2026-11-12

Implemented: bounded worksheet-to-grid planning and public REST authoring in
`service/adapters/strategy_dashboard.py`, exposed by `scripts/deploy_dashboard.py`.
The planner derives the direct dimension and calculated measure from canonical
Tableau shelves and resolves their actual migrated semantic IDs. It rejects
unsupported shelf expressions, missing objects, extracted filters and source-hash
mismatches. Plans, requests and target IDs are journaled. Same-plan saved objects
are reused; uncertain requests block automatic retries. This remains a serial,
limited pilot adapter, with partial filter-extraction coverage.

Tested locally: 43 tests pass. New cases check source-derived grid definitions,
unsupported/filtered/date-grain rejection, source-hash drift, reuse/uncertain
requests, original-instance publication polling and table-level publication
errors. These tests are contract fixtures, not substitutes for vendor execution.

Tested against real Strategy: public draft/save APIs created persistent dashboard
FA5A1239B3478B56B19B72A5EC195F98 in private My Dashboards. Its definition was read
and its instance reopened after logout in a fresh connection. This is a contract
object, not a populated or numerically reconciled dashboard. A subset report was
also created and saved. Building a dashboard from that report against the live
Mosaic model failed because the cube was not published. Existing live-model
numerical evidence remains valid for its original documented contexts.

An additional in-memory model B028D6F948B94BAB9E410DF94E2D45C1 was committed from
the same source for the subset-report experiment. Cache publication must be
verified independently; HTTP 204 is not success evidence. Corrected the publisher
to poll the original publishing instance before deleting it, with explicit
completion/error/timeout states and configurable CLI timeout. A fresh instance's
status=1 was insufficient evidence: cube execution still reported not published.
Query failures now retain the vendor response in ignored local evidence.

Not yet verified: populated dashboard creation from the new in-memory model,
visualization numerical equivalence, source chart/layout reconstruction,
interactions or full workbook parity. The dashboard CLI gates execution on a
published, queried and reconciled cache. No changed status is applied to the
historical source/semantic deployment exception snapshots; the new adapter needs
its own successful execution evidence. Ossie import is still unverified.

Next milestones: complete/diagnose in-memory publication; reconcile the cached
model; execute native-grid authoring and reconcile the actual visualization
against SQL and the saved genuine Tableau crosstab; then validate chart/layout
creation through a supported interface. See DASHBOARD_AUTOMATION.md for contracts,
reproducible commands and exact limits.

Publication run outcome: the corrected original-instance poll reached its
600-second experimental deadline with status 6 and table status `publishing`.
Journal records `published=false`, `publication_status=timed_out_outcome_unknown`
and temporary instance cleanup HTTP 204. A later public cube HEAD returned HTTP
200 with X-MSTR-CubeStatus=0. PostgreSQL still showed an active ClientWrite stream
after cleanup, so cancellation/completion is not established; inspect ongoing
server work before retrying publication. The configured CLI default for subsequent
runs is 1,800 seconds and can be overridden. This timeout does not establish that
in-memory publication is unsupported. The dashboard --commit command was attempted
and correctly refused before authoring because publication/query/reconciliation
prerequisites had not passed. No populated agency dashboard was created.

## Populated native-grid milestone and cached COUNT correction — 2026-11-12

**Implemented and tested against real Strategy:** optional source-derived Freeform
SQL projection -> persistent report -> native grid dashboard -> fresh-session
reopen -> visualization query -> SQL/Tableau reconciliation -> own-Library
publication -> native PDF export. Dashboard
13403A6D5544DDFDB89CAF92CD8985FB is populated with all 17 agency groups from the
million-row source. Requests is Int64 and exactly matches both independent SQL
and the saved genuine Tableau crosstab. No AI or Desktop/UI migration runtime.
Artifacts, journal, report-local mappings, reconciliation, PDF and hash manifest:
outputs/dashboard/nyc311_agency_sql. Reproducible commands: DASHBOARD_AUTOMATION.md.

**Explicit limitation:** this dashboard's SQL is compiled from the Tableau COUNT
rule and uses report-local objects. It does not consume reusable Mosaic metrics.
The original verified live Mosaic model remains independent and unchanged. This
is a numerically equivalent native grid fallback, not a like-for-like chart or
complete semantic-layer migration. Same-plan IDs were reused on real reruns;
read-back now rejects SQL/source/column/object/dataset drift. Interrupted successful
creates block automatic duplication. New target-plan guards preserve older journals.

**Cached-mode findings:** the old million-row cache still did not complete within
1,800 seconds. Temporary-instance cleanup returned 204. Its remaining, identified
PostgreSQL source query was cancelled, leaving no active Strategy source query.
A small generated offline workbook/105-row diagnostic fixture proved publication
works, but old cached ApplyAgg metrics returned NULL. Native non-distinct Count
preserved duplicates but needed NullToZero to return SQL's zero for an all-NULL
group. The corrected cached-mode adapter now emits this text-column COUNT rule
and leaves Closed Rate as target manual review. A fresh real model
DE52CD0D269A4D2F84FF4AADEDB28CE7 passed publication/query and exact SQL comparisons
across nine groups, including duplicate keys, NULL inputs and a key repeated across
agencies. This is a contract test, not a Desktop-authored dashboard or full-source
verification. Cached count results are double; high-cardinality precision remains
unverified. Fresh output directories are required for new adapter revisions.

**Authoring audit:** reviewed default 795-path and expanded 1,211-path tenant
OpenAPI. Additional generic manipulations are marked internal and support selector
conversion only; deprecated JSON/import operations do not supply an arbitrary
chart/layout authoring contract. No internal authoring calls were used. Marking an
owned diagnostic native grid as a template then cloning an in-memory draft through
public APIs succeeded. Chart conversion and dataset rebinding remain unverified.
See DASHBOARD_API_AUDIT.md. A manually authored template or a confirmed supported
vendor authoring interface is still needed for a matching bar chart.

50 local tests pass. Relevant coverage: real grid payload parsing, exact count
preservation, SQL projection safety/unsupported contexts, server-assigned mappings,
target drift, interrupted creates, revision guards and cached COUNT/ratio planning.
Source/target fixtures contain public demo data, not STC production data. New
commands still run in host .venv; container packaging remains outstanding.

Next milestones: resolve bulk SDS transfer performance; validate corrected native
COUNT on the genuine full-source workbook/model; validate cached conditional
metrics; establish supported chart/layout authoring or explicitly manual template
bootstrap; reconcile the resulting chart and its filter contexts. A fixed-grain
presentation dataset populated from verified live Mosaic queries is another
proposed option, with snapshot/filter limitations to evaluate explicitly.

## Two native horizontal bars: selected-dashboard parity — 2026-11-12

Supersedes the earlier one-grid-only visual milestone. Implemented a bounded
source-derived two-chart plan and guarded duration/AVG dependency translation.
Public API report/dashboard deployment is followed by deterministic headless
Playwright UI authoring, public API reconciliation and native export. No AI is
required at runtime and the user's desktop is not driven. The UI fallback is
explicit and release-sensitive; it is not described as a supported chart-authoring
API. Full details and commands: TWO_CHART_DEMO.md.

Real target 33471CA28E475A0A4A06AEA40219C956 now contains Requests by Agency and
Resolution Hours by Agency as native horizontal bars side by side. A standalone
script authored and saved a fresh dashboard; a separate rerun reused the two
charts without duplication, saved and reopened consumption view. Public metadata
returns two bar_chart objects, and both chart data sets were queried/reconciled
afterward in a fresh session. Source titles, metric identities, horizontal
orientation and side-by-side placement are verified. Native PDF and actual
consumption screenshot are in outputs/dashboard/nyc311_resolution_automated.

Both charts cover 17 agencies from the million-row source. Requests matches SQL
and the genuine Tableau export exactly. Average Resolution Hours matches SQL
within max 4.524132870e-11 and the six-decimal Tableau export within max 4.984e-7;
explicit accepted tolerance is 1e-6 hours. The rule preserves minute-boundary
DATEDIFF, timestamp guard, NULL handling and AVG's eligible-row denominator.
Source physical timestamp types are checked before deployment. Boundary/NULL/
negative-date cases passed against real PostgreSQL. 57 tests pass with that
contract enabled; actual chart payload fixtures additionally reject wrong metric
IDs, visual types, filters and mismatched chart key sets.

Remaining limits: this uses a source-derived SQL projection and report-local
objects, not direct Mosaic metric consumption. Existing live Mosaic capabilities
are unchanged. The standard offline/Mosaic compiler's historical duration
exceptions are not silently overwritten; the new visual adapter has its own
verified rule/evidence. Style/axis ticks/fonts and truncated Agency headings are
not pixel-perfect. Other workbook content, filters/actions/parameters, general
visual grammars, broader source systems and production UI robustness remain
unverified. Newer integration/UI CLIs still need Docker packaging. The selected
two-chart result does not establish full workbook/estate migration completion.

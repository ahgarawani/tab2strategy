# Local execution evidence — 2026-11-10

This supersedes the original eight-test-only evidence. No Tableau or Strategy environment was contacted.

## Environment and commands

Docker Engine 29.4.0, Compose v5.1.3, host Python 3.10.12, PostgreSQL 16.15. A project .venv installed service/requirements.txt successfully; resolved versions are in ignored outputs/local_python_dependencies.txt. Docker worker uses Python 3.12.

- `.env` created from example with four independent randomly generated passwords; contents never printed. `.env`, secrets, inputs, outputs and .venv are ignored. No Git metadata exists, so no tracked-file audit or commit was possible.
- Initial image pull failed because configured docker-credential-desktop.exe was unavailable. Retried public pulls with isolated `/tmp/stc-docker-config` containing an empty config; user's global config unchanged.
- `docker compose up -d warehouse` executed. Initial SQL permissions failure diagnosed from container logs. SQL set to 644, confirmed empty application schema, then applied with `psql -v ON_ERROR_STOP=1 --single-transaction`; no volume deletion.
- Warehouse healthcheck now verifies Finance view availability. Added dedicated warehouse_host bridge to allow localhost port publishing under this Docker Engine; `docker compose port warehouse 5432` returns 127.0.0.1:54329.
- `docker compose --profile provision run --rm provision` succeeded; repeated successfully.
- `docker compose run --rm migration` succeeded, generating catalog readiness, three SQL reference exports, hashes, and three schema-validated candidate YAMLs.
- `python3 -m unittest discover -s tests -v`: 12 tests passed. Also passed in the project .venv. All 12 also passed in the Docker worker under Python 3.12.
- `docker compose config --quiet` passed.

## Database evidence

Queried actual container PostgreSQL: crm.accounts 7,000; billing.invoice_payments 95,000; planning.collection_targets 345; itops.service_tickets 9,500; networkops.cell_incidents 42,000.

`tools/operations/validate_warehouse.py` executed against TCP localhost using all three reader credentials. Each reader authenticated, read exact expected counts, had no INSERT/UPDATE/DELETE/TRUNCATE privileges on source tables and no CREATE privilege on mart or the database. Finance grain uniqueness, absence of missing targets for actual rows, and raw-to-monthly collected totals passed. Structured evidence is in ignored outputs/warehouse_validation.json. This checks current provisioned roles, not hypothetical preexisting privilege inheritance or future objects.

Actual SQL exports: Finance 330 rows, IT 84 rows, Network 660 rows. The 345 targets exceed the 330 Finance actual groups; target-only periods are excluded by the current view. Reference hashes are recorded in outputs/warehouse_reference_manifest.json.

## Contract tests

12 tests cover catalog design scope, candidate schema and dialect structure, rejection of obsolete wrapper, unsafe nonadditive facts excluded, offline XML extraction and LOD flag, credential omission from parsed connection metadata, and CSV tolerance/mismatch/missing/duplicate key behavior plus schema/empty/nonfinite validation.

The Apache schema is pinned by commit under service/resources/ossie, including upstream license and notice. Passing that schema is not proof the target Strategy release accepts the format or that imported metrics compute correctly.

## Not verified

Genuine Tableau workbook authoring/publication/download; production XML coverage; Strategy login/definition contract for the target build; Mosaic import/publish; dashboard reconstruction and interactions; independently exported Tableau/Strategy numerical parity. Optional licensed Tableau container overlay remains unexecuted.

## 2026-11-11 learning reference pack

Executed `docker compose run --rm migration python -m service.cli learning-prepare`
using the migration reader. Sales export: December 115, January 230; Collections:
January 150, February 130. Verified all three CSV hashes against the manifest.
All 12 existing regression tests passed after adding the command. This is direct
PostgreSQL evidence; the Tableau workbook and Strategy model remain uncreated.

## 2026-11-11 public large-data import

Imported 1,000,000 NYC 311 requests via bounded paginated official API downloads
and PostgreSQL COPY. Cached source pages and manifest under outputs/nyc311_snapshot.
Validated exact count and unique keys using poc_migration_ro. Borough, monthly,
and agency SQL exports reconcile request counts to 1,000,000; their hashes are in
outputs/nyc311_reference/manifest.json. Source timestamps include 5,990 negative
durations; valid-duration averages exclude them. Dataset is not a random sample.
All 12 existing regression tests passed. Native Tableau authoring is blocked on
Windows administrator access to install its missing PostgreSQL JDBC driver.

## 2026-11-11 genuine Tableau Desktop starter workbooks

Supersedes earlier statements that native workbooks were uncreated or that no
Tableau product was tested. User copied official pgJDBC 42.7.14 into the protected
Windows driver folder. Restarted blank Tableau Desktop and authenticated to local
PostgreSQL as poc_tableau_ro. Authoring performed through native Desktop 2026.3 UI.
No workbook XML was generated or edited to manufacture these artifacts.

- inputs/nyc311_overview.twb: Requests by Borough, Monthly Requests, NYC311 Overview dashboard.
- inputs/nyc311_resolution.twb: retains the overview content and adds Requests by Agency,
  Resolution Hours by Agency, and NYC311 Resolution dashboard. This is a derived
  workbook, not an additional independent business domain.
- Native formulas: Requests = COUNT(unique_key); guarded minute-boundary duration;
  Average Resolution Hours referencing that duration; Closed Rate. Closed Rate is
  defined but not visualized or independently reconciled yet.
- tools/qualification/verify_native_workbooks.py passed: genuine PostgreSQL source mapping,
  populated worksheet shelves, expected dashboards and no nonempty password
  attributes. SHA256 and names recorded in outputs/native_workbook_evidence.json.
- Ran the CLI extractor against both saved workbooks; inventories retained as
  outputs/nyc311_overview_inventory.json and outputs/nyc311_resolution_inventory.json.
- Actual Tableau exports obtained with Worksheet > Copy > Crosstab, saved as TSV
  under outputs/tableau_exports. Explicitly normalized en-US thousands separators
  and mapped the unnamed measure header per worksheet. Resolution export set to
  six decimal places before copying.
- tools/qualification/reconcile_tableau_nyc311.py: all 17 agency request counts match SQL exactly;
  all 17 agency average durations match within 0.000001 hours. No missing keys or
  mismatches. SQL uses minute boundaries matching Tableau DATEDIFF semantics.
- Found/fixed an extractor defect where object-graph copies were counted as a
  second physical table. Read mappings from datasource connection trees and unwrap
  a single federated connection. Added regression test; 13 tests pass.
- Captured real Desktop dashboard screenshot: outputs/nyc311_resolution_dashboard.png.

Verified: local genuine Tableau Desktop authoring, live PostgreSQL query execution,
offline metadata extraction and two Tableau-vs-SQL reconciliations. Not verified:
Cloud publication/REST pull, full semantic conversion, Mosaic import, Strategy
native dashboards or Tableau-vs-Strategy parity. Zero heuristic risk flags does
not mean all workbook semantics are supported.

## 2026-11-11 script-only conversion milestone

Ran migrate-offline on both genuine workbooks. Overview: 1 extracted calculation,
1 candidate. Resolution: 4 extracted calculations, 2 candidates, 1 manual review,
1 blocked dependency. Both emit typed IR, scoped mappings, exception reports and
upstream-schema-valid YAML. Test suite expanded to 18 passing tests. Repeated
compiler runs produce identical artifact bytes for identical inputs/configuration.
Generated COUNT and conditional closed-rate SQL executed read-only on PostgreSQL
and matched independent references for all 17 agencies (tolerance 1e-12 for this
SQL check). outputs/migration/nyc311_resolution/sql_validation.json records this
local check. This validation did not execute in Strategy. Dataset-scoped candidate
metrics and schema version are not yet verified against a Mosaic release.

## 2026-11-11 authenticated real Strategy SDK discovery

tools/operations/probe_strategy_sdk.py succeeded using user-supplied local .env credentials.
Official mstrio-py 11.6.10.101 reports Intelligence Server 11.6.1000 and one project.
Read-only follow-up selected that project and listed two existing sample Mosaic
models. The project datasource list was empty. No model/dashboard/datasource writes
were requested. Authentication and metadata reads are now tested against the real
Strategy tenant; model deployment and warehouse connectivity remain unverified.

## 2026-11-11 real Strategy model authoring contract

The scripted adapter created an isolated schema changeset, created a source-derived
connect_live model shell, read it back, discarded the changeset and confirmed
HTTP 404 for the model outside the changeset. No commit or publish was performed.
Evidence: outputs/strategy_contract/{plan,result}.json. This is real vendor API
execution, not a fixture, but includes no source tables or calculated metrics.

24 local unit tests pass, including model cleanup on failure and datasource catalog
binding checks against contract fixtures. The warehouse binding command currently
exits 2 with blocked_missing_source_binding, as intended. No live warehouse catalog
check, target metric execution or Tableau-to-Strategy reconciliation is claimed.

## 2026-11-11 SDS deployment and restart test

Real vendor image loaded (image ID in outputs/sds/local_checks.json). Local web
HTTP 200; native port 55555 listener started. Authenticated cloud registration,
CONNECTED command channel and cloud agent inventory verified. Restarted SDS and
verified automatic reconnection and configuration persistence. Real SDS local
read-only login created. Warehouse remained healthy throughout.

Read-only SQL from an ephemeral psql client sharing SDS's network namespace counted
1,000,000 NYC311 rows; INSERT/UPDATE/DELETE privileges false. Container curl reached
real tenant status with TLS verification. This does NOT execute through SDS's own
database driver. Strategy datasource catalog, model queries and numerical parity
remain unverified. Source binding is still absent.

24 local tests pass. Shell startup syntax and Python verification script compile.
See docs/SDS_SETUP.md for experimental bootstrap API and host sizing/TLS limitations.

## 2026-11-12 genuine cloud-to-SDS warehouse connection

Public POST /api/datasources/connections/test returned documented 204 No Content.
Created STC_POC_PostgreSQL_SDS through the public REST API; rerun returned created=false
and reused the same ID. Only placeholder warehouse credentials stored in cloud.
Real refreshed catalog found the genuine workbook's table and all seven columns.
Strategy preview/count through SDS returned totalRowCount=1,000,000, exactly equal
to independent local SQL COUNT(*) using a read-only transaction. This is a real
Strategy warehouse query, not the earlier network-namespace psql test.

28 local tests pass. Catalog contract test covers actual columns and advertised
columnInfo; invalid preview counts fail. Provisioning covers empty 204 success,
repeat reuse, drift refusal and failed preflight preventing creation. Response
artifacts: outputs/strategy_discovery/warehouse_binding.json and outputs/sds.
Neither table count nor catalog equality verifies converted calculations, LOD,
filters, a published Mosaic model, or full dashboard migration.

## 2026-11-12 source-derived real Mosaic semantic migration

Native inputs/nyc311_resolution.twb produced a real committed live Mosaic model
via Python and public REST APIs: one table, seven attributes, Requests and Closed
Rate. Model ID 076102FE11934BB0ABFF7422807C85B9. Contract build discarded temporary
objects; committed build persisted. Same-plan rerun checked definitions and reused
that model. No AI/UI or generated YAML restore was involved.

Real v2 cube queries through SDS:
- 17 agency groups: Requests exact SQL and saved Tableau export match; Closed Rate
  SQL match within 1e-12. Zero mismatches.
- 7 borough groups: both metrics SQL match with identical tolerances. NULL bucket
  (8,609 requests) retained; SQL had zero empty-string borough keys, allowing an
  explicitly configured NULL label without conflation. Zero mismatches.

Cache publish request returned ERR006 for connect_live; committed live model was
queryable without that workflow. Marked not applicable rather than published.
Resolution Hours, Average Resolution Hours and visualization operations remain
undeployed exceptions. These results do not establish filtered/full dashboard parity.

Artifacts: outputs/mosaic/nyc311_resolution/{deployment,deployed_object_mappings,
migration_report,manifest}.json and validation/{agency,borough}/reconciliation.json.
Captured real cube response fixture and parser/async/NULL tests supplement deployment
contract tests for cleanup, ordering, deterministic plans and unsafe conversion gates.

## Final typed-metric evidence — 2026-11-12

Initial numeric-looking results had text metadata. Corrected metric types and
verified a fresh real contract build with numeric metadata. Persistent model now
returns Int64 Requests and double Closed Rate. Type-aware validation rejects text
outputs and incorrect semantic IDs.

Typed Requests: exact SQL match for all 17 agencies and 7 borough groups; exact
saved Tableau request-export match for 17 agencies. Typed Closed Rate: maximum
absolute differences 4.992446668e-11 / 3.671568301e-11 respectively. Active POC
tolerance is explicitly 1e-10. The [strict validation profile](config/nyc311_mosaic_validation_strict.json) reproduces the tighter threshold. Strict 1e-12 fails and is retained under
validation/agency/strict_precision_1e-12.json. These final typed results supersede
the earlier text-output precision claim; rounding location is unverified.

38 local tests pass. No data-bearing cache publication occurred: live models use
commit/query. No dashboards, unsupported duration calculations, filters or
interactions were migrated. Full-precision rate/full-workbook parity is unverified.

## Dashboard persistence and publication lifecycle — 2026-11-12

43 local tests passed in the host `.venv`. This adds source-shelf grid planning,
rejection of unsupported contexts/source drift, journal reuse/uncertainty and
publication polling/table-error cleanup tests.

Real vendor persistence evidence: ignored `outputs/dashboard/draft_save_probe.json`
and `persisted_definition.json` record public draft creation, Save As, logout and
fresh-session definition/instance access for dashboard
FA5A1239B3478B56B19B72A5EC195F98. No populated visualization equivalence is claimed.
`subset_probe.json` records a saved subset report; `report_dashboard_error.json`
records failure to execute it as a dashboard against the live model (cube not
published). The separate in-memory experiment and its publication/query evidence
are under `outputs/mosaic/nyc311_dashboard_model`.

The publisher now follows the documented publish → poll original instance →
cleanup sequence. An accepted publish request or status from an unrelated fresh
instance does not count as successful cache loading. See
`docs/archive/DASHBOARD_AUTOMATION.md` and `docs/IMPLEMENTATION_STATUS.md` for current scope.

Corrected publication run reached its 600-second deadline while table state was
still `publishing` (status 6). Outcome is unknown, not success. Instance cleanup
returned 204; cube HEAD afterward returned 200/status 0, while an active PostgreSQL
ClientWrite stream remained. Dashboard execution gating was tested against the
real journal and refused authoring before prerequisites passed. Inspect server
work before another publication attempt; do not blindly start duplicate loads.

## Populated native grid, actual values and cache semantics — 2026-11-12

50 local tests pass. Real cloud dashboard 13403A6D5544DDFDB89CAF92CD8985FB and report
4AE1E5AC3D40DEC1DD5CDB8BA9A12A22 were created through the public APIs, reopened in a
new session and queried. All 17 agency Requests values matched independent SQL
and the saved Tableau crosstab exactly (zero tolerance, zero mismatches); total
1,000,000. Native metric metadata is Int64. The dashboard was published only to
the authenticated user's own Library. Native PDF export is 53,580 bytes, one page;
PDF text includes the agency counts. Evidence/report/mappings/manifest/PDF are in
outputs/dashboard/nyc311_agency_sql. This is a report-local SQL fallback; it does
not consume Mosaic objects and does not reconstruct the Tableau bar chart/layout.
Repeated runs reused persistent IDs. Report/dataset drift checks passed on real
read-back, accounting for server-added column object IDs.

The old full-cache attempt timed out at 1,800 seconds. Its remaining owned source
query was cancelled via PostgreSQL pg_cancel_backend, with only idle Strategy
sessions observed afterward. No completed full-source cache publication is claimed.
Small real-vendor diagnostic publication succeeded, exposing NULL ApplyAgg results.
A plain native Count failed the all-NULL group (NULL vs SQL 0), retained as failed
evidence. NullToZero with explicit Distinct=False then passed duplicate/NULL cases.
The corrected cached adapter built model DE52CD0D269A4D2F84FF4AADEDB28CE7; its nine
groups matched independent SQL exactly over 105 rows / 103 non-NULL COUNT inputs.
Runtime count type is double. This generated workbook is a contract fixture and
has not been validated in Tableau Desktop. Cached Closed Rate is now an explicit
exception. Live-mode deployed metrics and their earlier validation are unchanged.

Expanded OpenAPI audit identified internal/deprecated operations; none was used
as a chart-authoring shortcut. A public template-clone contract succeeded after
marking the owned diagnostic grid as a template. Source chart fidelity, field
rebinding, interactions and full workbook equivalence remain unverified.

## Two horizontal bar charts — 2026-11-12

Standalone headless script created and saved both native horizontal bars on fresh
dashboard 33471CA28E475A0A4A06AEA40219C956, report
9FDA1EE5EB4010BA477296B0091AD6B6. A separate rerun verified/reused both charts without
duplicating them and reopened consumption view. DOM evidence identifies two
Horizontal Bar Chart containers, side by side, with the source worksheet titles
and the correct rendered metric axes. Public metadata confirms two bar_chart
visualizations. Fresh API queries of K52 (Requests) and W62 (Average Resolution
Hours) passed SQL and genuine Tableau-export reconciliation across 17 agencies.
Counts match exactly; durations have max SQL error 4.524132870e-11 and Tableau-export
error 4.984e-7 under explicit 1e-6 tolerance. Native export and real screenshot are
retained under outputs/dashboard/nyc311_resolution_automated.

57 tests pass with RUN_POSTGRES_CONTRACT=1, covering guarded minute-boundary
calculation semantics, dependency/physical-type rejection, selected desktop layout,
real two-chart API responses and identity/key/filter/type mismatches. Earlier UI
replays stopped on readiness/verification assertions before save; corrected checks
and the successful standalone replay/rerun are recorded. The final browser adapter
keeps credentials in memory and does not save authentication state. It invokes
normal product controls, with no AI runtime or private authoring request replay.
This is an explicit, version-sensitive UI fallback over a report-local SQL
projection; direct Mosaic dashboard consumption and pixel-perfect/full-workbook
parity remain unverified. See docs/archive/TWO_CHART_DEMO.md.

## Public API template and Mosaic consumption qualification — 2026-11-14

Public object copy/template/draft/saveAs APIs produced native two-bar dashboard
C699D6C01E4C7422B8ACB6A620ABC462 without browser authoring. Fresh-session definitions
and both actual chart results preserve the original dataset and values exactly
across 17 agencies. A genuine native overview PDF exported successfully (77,912
bytes). New field binding, independent coordinates and de novo visual authoring
are not established by this clone.

The different-dataset template probe returned 201 but retained the original report
alongside the requested Mosaic model. The dataset gate recorded failure and did
not save that draft. A separate unsaved-instance replacement-shape probe returned
400/ERR006 with contradictory path text; no supported replacement mapping follows.

Two saved dashboards (4079A940FF4124DD51325589B70ADDD4 and
430132EE70461651E4E65BA7CBCBE8A2) reference the same metric ID from the published
105-row Mosaic diagnostic model. Native grid queries reconcile to PostgreSQL
exactly at Agency (9 groups) and Status (3 groups) grains. Same-plan rerun reused
the report/dashboard IDs and revalidated them. This is a real semantic-consumption
proof at diagnostic scale, not the full-source bar dashboard or Tableau parity.

61 tests pass with RUN_POSTGRES_CONTRACT=1, including template dataset/structure
rejection and unexpected Mosaic model binding rejection. Log:
outputs/api_qualification/local_tests.log. New source candidate: 3 worksheets,
two grains and common status-filter policy, with SQL oracles. It remains unexecuted
in Tableau and is rejected by the two-chart adapter. Windows PowerShell execution
returned Permission denied; no new genuine source-platform validation is claimed.

Full evidence and alternatives: docs/archive/API_AUTHORING_QUALIFICATION.md.

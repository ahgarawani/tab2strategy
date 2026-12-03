# Scripted persistent dashboard experiment

Historical experiment. For current prerequisites and execution commands, use the [operating guide](../FRAMEWORK_OPERATING_GUIDE.md).

This extends the semantic migration with a bounded native-grid adapter. It does
not yet reproduce Tableau charts, dashboard composition, formatting or actions.
The migration runtime is Python plus the official SDK HTTP transport, with public
REST endpoints; no AI or Desktop automation is involved.

## What has actually been verified

On the configured Strategy trial, a dashboard draft based on the migrated live
Mosaic model was saved to private My Dashboards through:

1. `POST /api/dossiers/draft/instances`
2. `POST /api/documents/{id}/instances/{mid}/saveAs`
3. Logout and a fresh authenticated connection.
4. `GET /api/v2/dossiers/{id}/definition` and
   `POST /api/dossiers/{id}/instances`.

The persisted contract object is `FA5A1239B3478B56B19B72A5EC195F98`, named
`STC Dashboard API Contract 80a46cc9`. Evidence is in ignored
`outputs/dashboard/draft_save_probe.json` and `persisted_definition.json`.
This proves persistence, not a populated or numerically validated visualization.

A subset report with selected attributes and metrics was also created and saved
through the Modeling REST API. Creating a dashboard from this report using the
connect-live model failed with "Intelligent Cube ... is not published". Thus
successful report creation alone does not prove this route works for live models.
The existing, reconciled live model is preserved.

## Adapter under validation

`service/adapters/strategy_dashboard.py` reads the canonical source worksheet shelves and
resolves their field IDs to committed Mosaic attribute/metric IDs. It accepts
only one direct discrete row dimension and one migrated calculated measure on
columns, with no extracted filters. Unsupported dates, measures, mismatched
source hashes and ambiguous fields fail before authoring.

It creates and saves a subset report, creates a native dashboard from that report,
and saves a persistent dashboard. The verifier uses a new connection, reopens the
saved object and requests its visualization data. Journals prevent same-plan
reruns from creating duplicates after recorded successful saves and block retries
when a prior request has an uncertain outcome. This is serial execution, not a
transaction spanning source/target systems; interruptions may need reconciliation.
Journal reuse does not yet detect target edits made outside this adapter.
Full filter extraction, crash recovery, cross-revision upgrades and concurrent
runs remain outside the verified scope.

The CLI currently requires a published, queried and reconciled in-memory model.
It will refuse to present an unverified cache as a usable target. A second model
`B028D6F948B94BAB9E410DF94E2D45C1` was created for that experiment, with the same
unfiltered million-row PostgreSQL source and source-derived calculations.
Use `--publish-timeout` to set the polling deadline (default 1,800 seconds).
Publication results and subsequent query evidence, rather than an HTTP 204
acknowledgement, determine readiness. An early attempt deleted its publishing
instance immediately; the publisher now polls the original instance with the
required `X-MSTR-DataModelInstanceId` header before cleanup.

## Reproduce

Run from the repository with the existing ignored `.env`, authenticated Strategy
trial and running warehouse/SDS. Optional SDK dependencies must be in `.venv`.
Source workbooks, caches and vendor evidence are local ignored inputs/outputs.

```bash
.venv/bin/python scripts/deploy_mosaic.py \
  --path inputs/nyc311_resolution.twb \
  --output outputs/mosaic/nyc311_dashboard_model \
  --serve-mode in_memory --commit --publish \
  --pipeline-cache outputs/mosaic/typed_contract

.venv/bin/python scripts/reconcile_mosaic.py \
  --deployment outputs/mosaic/nyc311_dashboard_model \
  --config config/nyc311_mosaic_validation.json

# Plan only; omitting --commit creates no report/dashboard.
.venv/bin/python scripts/deploy_dashboard.py \
  --deployment outputs/mosaic/nyc311_dashboard_model \
  --worksheet 'Requests by Agency' --output outputs/dashboard/nyc311_agency

# Execute only after cache publication and reconciliation pass.
.venv/bin/python scripts/deploy_dashboard.py \
  --deployment outputs/mosaic/nyc311_dashboard_model \
  --worksheet 'Requests by Agency' --output outputs/dashboard/nyc311_agency --commit

.venv/bin/python -m unittest discover -s tests -v
```

A successful dashboard creation/reopen still requires reconciliation of actual
visualization values against independent SQL and the saved Tableau crosstab.
No full Tableau-to-Strategy dashboard equivalence is claimed by these commands.
The contract object need not be shown as the final demo. Ossie import remains
unverified; this experiment uses direct modeling APIs.

## Official contracts

- [Create a report](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-reports/manage-report-objects/create-a-new-report/)
- [Create a dashboard instance](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-dossiers/create-instance/create-instance/)
- [Publish and poll a Mosaic model](https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/publish/refresh-a-data-model/)
- The deployed public OpenAPI snapshot in `outputs/strategy_discovery/openapi.json`
  includes draft creation, report modeling, document Save As and visualization
  query contracts. Availability is checked on this tenant; other releases need
  their own contract verification. The manipulation API does not establish support
  for arbitrary chart/layout authoring.

## Latest execution result

The corrected original-instance publication poll timed out after 600 seconds,
with table state `publishing` (status 6). The deployment journal records
`timed_out_outcome_unknown`, not published. Temporary-instance cleanup returned
204; a later cube HEAD returned 200/status 0. PostgreSQL still showed ClientWrite
after cleanup, so server work may continue: inspect it before starting another
load. The CLI now allows a longer configured deadline. The grid execution command
was attempted and refused before authoring because cache publication/query/
reconciliation had not passed. A populated, reconciled grid remains outstanding.

## Verified populated native grid — 2026-11-12

A second, explicit `--report-mode sql-projection` route is now verified. It derives
`COUNT(unique_key)` and agency grouping from the source worksheet/semantic plan,
creates a Freeform SQL report against the real SDS PostgreSQL datasource, then
creates and saves a native Strategy grid. The database executes aggregation over
**all one million rows**; it does not transfer one million detail rows into a
cache. The report has its own server-assigned attribute and metric IDs and does
**not** consume the reusable Mosaic objects. This is a supported fallback with
an explicit semantic-layer limitation, not proof of direct Mosaic dashboard reuse.

Verified persistent objects:

- Dashboard: `13403A6D5544DDFDB89CAF92CD8985FB`.
- Report: `4AE1E5AC3D40DEC1DD5CDB8BA9A12A22`.
- Name: `SQL Grid Requests by Agency 253218e6`.
- Published to the authenticated user's own Library only.
- Fresh-session definition, report binding and visualization queries passed.
- Actual grid: 17 agencies, Requests runtime type Int64; all counts match independent
  read-only PostgreSQL SQL and the genuine saved Tableau crosstab **exactly**.
- Native Strategy PDF export succeeded (53,580 bytes, one page). Parsed PDF text
  includes the same agency/count values; this is vendor rendering, not a recreated
  image. No interactive UI inspection or chart-fidelity claim is made.

```bash
.venv/bin/python scripts/deploy_dashboard.py \
  --deployment outputs/mosaic/nyc311_resolution \
  --worksheet 'Requests by Agency' --output outputs/dashboard/nyc311_agency_sql \
  --report-mode sql-projection --commit
.venv/bin/python scripts/reconcile_dashboard.py \
  --dashboard outputs/dashboard/nyc311_agency_sql \
  --config config/nyc311_dashboard_validation.json --publish-to-own-library
.venv/bin/python tools/operations/export_dashboard_pdf.py \
  --dashboard outputs/dashboard/nyc311_agency_sql \
  --output outputs/dashboard/nyc311_agency_sql/native_dashboard.pdf
.venv/bin/python tools/qualification/report_dashboard_migration.py \
  --dashboard outputs/dashboard/nyc311_agency_sql
```

Run the existing source/live-model setup in MOSAIC_MIGRATION.md first. These
commands require the original local workbook/IR, ignored credentials, real cloud
trial, running SDS/warehouse and the saved Tableau export. They run in host
`.venv`; Docker packaging of these newer commands remains pending.

The SQL route is opt-in. It accepts only a supported physical text dimension and
one physical-column COUNT. It refuses extracted filters, unsupported shelves,
source-hash drift or unconverted measures. It never converts COUNT into COUNT(*)
or COUNT(DISTINCT). The datasource must be associated with the project; the CLI
adds the existing owned datasource when missing without replacing the project's
primary datasource. The FFSQL API rejects the Mosaic `utf8_char` type; it needs
`variable_length_string`. Omitting local object IDs lets the server allocate them;
supplying a new UUID incorrectly requests an existing metadata object.

Same-plan rerun was verified to reuse the report/dashboard IDs without repeating
persistent creation. Read-back rejects changed SQL, datasource, column mappings,
object IDs and dashboard dataset binding. A crash after successful creation but
before ID adoption blocks automatic retry, with response artifacts available for
reconciliation. General upgrades and concurrent runs remain unsupported.

Source bar charts, layout, formatting, filters and interactions remain outside
this result. See DASHBOARD_API_AUDIT.md for the supported authoring boundary.

## Cached-mode correction and diagnostic coverage

The full old ApplyAgg model reached a second, 1,800-second deadline while still
streaming. Its temporary instance was deleted and the remaining owned PostgreSQL
query was cancelled; idle source sessions were verified afterward. No successful
million-row publication is claimed. Its original output/journal is retained.

A separate generated offline workbook and warehouse fixture isolated correctness
from volume: 100 public rows plus five duplicate/NULL cases. This is an API
contract fixture, not a Tableau Desktop-authored dashboard. Publication succeeded,
but the old cached ApplyAgg Requests/Closed Rate returned NULL. Native Count with
Distinct=False preserved duplicates but returned NULL for the all-NULL group.
`NullToZero(Count<Distinct=False>([src_unique_key]@ID))` matched SQL, including zero
for that group and a repeated key in another agency.

Adapter revision `mosaic-in-memory-count-v1` now uses that rule for physical text
COUNT inputs. The cached conditional ratio is an explicit target exception; it is
not silently emitted as ApplyAgg. The live v2 adapter and existing live model are
unchanged. Output-plan guards prevent overwriting another revision's target IDs.

The corrected adapter created/published model
`DE52CD0D269A4D2F84FF4AADEDB28CE7`, queried it and reconciled all nine groups exactly
against SQL: 105 physical rows, 103 non-NULL inputs. Runtime numeric type is double,
so no general very-large-integer precision guarantee is claimed. No Tableau export
comparison or million-row verification applies to this diagnostic model.

```bash
# Resets only the owned migration_contract fixture; leaves public_data intact.
.venv/bin/python tools/qualification/prepare_count_contract.py
.venv/bin/python scripts/deploy_mosaic.py \
  --path inputs/publication_contract_100.twb --output outputs/mosaic/publication_count_v1 \
  --serve-mode in_memory --commit --publish --publish-timeout 300
.venv/bin/python scripts/reconcile_mosaic.py \
  --deployment outputs/mosaic/publication_count_v1 --config config/contract_count_validation.json
```

Use a fresh output directory for different revisions. The legacy table/file name
`nyc311_100` denotes the base sample; its completed diagnostic fixture has 105 rows.
Outstanding: bulk SDS transfer performance, corrected full-source cache deployment,
cached conditional metrics and direct Mosaic-backed populated dashboard parity.

# Scripted Mosaic semantic migration

Historical experiment. For current prerequisites and execution commands, use the [operating guide](../FRAMEWORK_OPERATING_GUIDE.md).

Verified on the real Strategy trial on 2026-11-12 (Cairo date): genuine Tableau TWB
-> typed metadata -> conservative compiler -> real Mosaic table/attributes/metrics
-> committed live model -> real REST query -> numerical reconciliation. No AI,
Desktop control or browser automation was used in this migration runtime.

This is a semantic subset migration, not a completed dashboard migration.

## Result

Model: STC_Migration_49d09d176ae6_80a46cc9

Model ID: 076102FE11934BB0ABFF7422807C85B9

Source: inputs/nyc311_resolution.twb, public_data.nyc311 through SDS.
Seven physical-column attributes and two calculated metrics were committed.

| Source calculation | Target result | Validation |
|---|---|---|
| Requests: COUNT(unique_key) | Real Mosaic metric | Exact SQL match across 17 agencies and 7 borough groups; exact saved Tableau export match across 17 agencies |
| Closed Rate: conditional sum / count | Real Mosaic metric | SQL match across both grains within absolute 1e-10 (typed response precision limit below); no Tableau rate export available |
| Resolution Hours | Not deployed | Manual review; date/row calculation rule missing |
| Average Resolution Hours | Not deployed | Blocked on calculated dependency |

The same rate definition recomputed correctly at borough grain; agency rates were
not added together. The source contains 8,609 NULL-borough rows and no empty-string
borough values. Strategy labels the NULL element with a blank form value. The
borough validation profile explicitly maps that to __NULL_BOROUGH__, after rejecting
SQL empty-string keys and sentinel collisions. Those rows remain in the comparison.

Validation context: all rows, no date/status/department filters. Filtered execution,
zero-denominator contexts, parameters, table calculations, LOD, drilldowns and
interactions are not established by this result. Four worksheets and two dashboards
remain explicit unsupported operations in the generated exception report.

## Numeric types and precision limit

The initial pass-through definitions inferred text result types. That defect was
corrected in this owned POC model through a changeset, and the adapter now requests
and checks numeric metadata during creation. A new real contract run accepted the
explicit numeric types. Queries return Int64 for Requests and double for Closed Rate;
the validator rejects text-typed results and mismatched semantic object IDs.

Typed rates are observed at ten fractional decimal places. The strict absolute
1e-12 comparison fails (retained as validation/agency/strict_precision_1e-12.json).
The active POC profiles explicitly use absolute 1e-10 for rates; they do not hide
this tighter-check failure. Maximum observed differences: 4.992446668e-11 at agency
grain and 3.671568301e-11 at borough grain. Counts remain exact, including Tableau
agency counts. The location of rounding inside the vendor stack is unverified;
full-precision rate equivalence is not claimed. Future validations need their own
approved precision policy. Other offline aggregate candidates remain target review-
gated until their output types/precision are verified.

## Run

Use the optional pinned Strategy SDK requirements, configured local .env credentials,
a running SDS agent and the verified warehouse datasource. Keep all runs for a given
output directory serial. Do not run deployment and validation concurrently there.

```bash
# Build in a temporary changeset, then discard; validates the target contract.
.venv/bin/python scripts/deploy_mosaic.py \
  --path inputs/nyc311_resolution.twb \
  --output outputs/mosaic/resolution_contract

# Commit the source-derived semantic subset. Same-plan reruns verify/reuse it.
.venv/bin/python scripts/deploy_mosaic.py \
  --path inputs/nyc311_resolution.twb \
  --output outputs/mosaic/nyc311_resolution --commit

.venv/bin/python scripts/reconcile_mosaic.py \
  --deployment outputs/mosaic/nyc311_resolution \
  --config config/nyc311_mosaic_validation.json

.venv/bin/python scripts/reconcile_mosaic.py \
  --deployment outputs/mosaic/nyc311_resolution \
  --config config/nyc311_mosaic_borough_validation.json

.venv/bin/python tools/qualification/report_mosaic_migration.py \
  --deployment outputs/mosaic/nyc311_resolution
```

A just-validated pipeline can optionally be reused with --pipeline-cache pointing
to the contract output directory. The cache must match the source hash and exact
unfiltered datasource/table binding. Independently changing warehouse schemas can
invalidate cached metadata; fresh imports are the default.

## Release-specific lifecycle

The source-table import exceeded 30 seconds, so that operation has a 180-second
request timeout and no automatic retry. The minimal documented workspace request
worked; including datasetServeMode=connect_live returned InvalidFormatException,
despite the published schema advertising that field/value.

On this tenant, connect_live models are queryable after commit and do not have the
cache publication workflow. Calling /api/dataModels/{id}/publish returned ERR006:
Connect-live data models have no publish workflow. The adapter now records cache
publication as not applicable for this mode, then verifies execution through
POST /api/v2/cubes/{id}/instances. No in-memory publication support is claimed.

## Conversion and execution

The adapter consumes normalized workbook fields and compiler statuses, not dashboard
recipes. It creates a workspace/source pipeline, embeds its definition into a model
table, creates direct column attributes and supported metrics, then commits only
after all planned definitions have been accepted. A contract run never commits.
Temporary workspaces/changesets are cleaned up; failures and ambiguous HTTP outcomes
are journaled. Cleanup failure does not mask the original modeling error.

Supported metrics use the vendor ApplyAgg pass-through function with PostgreSQL
aggregate expressions and explicit attribute ID forms. COUNT targets the physical
column (not COUNT DISTINCT); the rate retains CASE, SUM, COUNT and NULLIF semantics.
This is a dialect-specific implementation, not a general Tableau expression engine.
Generated Apache Ossie YAML remains a separate unverified candidate; no YAML import
was attempted in this milestone.

Names/IDs are tied to the source revision and plan. Same-plan reruns inspect the
persistent model, source binding, attribute column references and metric definitions
before reuse. Drift refuses overwrite. Cross-revision deduplication, automatic
recovery from uncertain commits and concurrent runs are not implemented.

Cube-instance results are parsed using the same Parser utility as the pinned SDK's
Cube.to_dataframe. The utility is version-coupled. A captured real response is a
contract fixture in tests/fixtures; those parser tests require the optional SDK.
Incomplete/empty result sets are rejected instead of silently validating a page.

## Evidence

outputs/mosaic/nyc311_resolution contains:

- source/: canonical IR, original compiler mappings and explicit exceptions.
- plan.json and deployment.json: source hash, exact source-derived formulas,
  executed API steps and actual target object IDs.
- deployed_object_mappings.json: source-to-target IDs and metric validation coverage.
- validation/agency and validation/borough: raw query responses, normalized CSVs,
  independently queried SQL references and reconciliation reports.
- migration_report.json and manifest.json: achieved scope, remaining exceptions and
  artifact hashes. Historical exploratory errors are retained as diagnostic evidence.

The saved Tableau crosstab was obtained earlier from genuine Desktop. Its hash and
normalization are recorded; obtaining a fresh Tableau export is not automated here.
SDS host sizing and packaged TLS behavior limitations in SDS_SETUP.md still apply.

Primary references:
- https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/end-to-end/create-a-data-model-from-scratch/
- https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/manage-data-model-metrics/create-update-and-delete-a-metric/
- https://www2.strategy.com/producthelp/10.7/manuals/en/FunctionsReference.pdf
- Deployed tenant OpenAPI snapshot: outputs/strategy_discovery/openapi.json

These vendor commands were executed from the host .venv. Packaging the new CLI
scripts and optional SDK into the default Docker migration worker remains pending.
The independent warehouse and SDS container remain running independently.

# Scripted migration: recorded executable scope

Historical experiment. For current prerequisites and execution commands, use the [operating guide](../FRAMEWORK_OPERATING_GUIDE.md).

The runtime migration must be repeatable Python scripts, without an AI agent or
Desktop UI. Desktop UI automation was used only to author genuine source test
fixtures. It is not migration implementation or evidence of target automation.

Run against any supported single-source TWB/TWBX:

```bash
.venv/bin/python -m service.cli migrate-offline \
  --path inputs/nyc311_resolution.twb \
  --output outputs/migration/nyc311_resolution \
  --target-source PG_STC_POC
```

Container equivalent (requires an already-running warehouse because of current
Compose service dependencies, although the compiler itself uses no database):

```bash
docker compose run --rm migration python -m service.cli migrate-offline \
  --path /app/inputs/nyc311_resolution.twb \
  --output /app/outputs/migration/nyc311_resolution \
  --target-source PG_STC_POC
```

No credentials, LLM calls or UI access are required by the compiler. The symbolic
PG_STC_POC alias is an explicit target binding request, not a provisioned datasource.

Artifacts:

- workbook_ir.json: versioned typed semantic inventory, source hash, scoped field
  IDs, raw formulas and calculated dependencies; preserves worksheet shelves.
- object_mappings.json: each source calculation's status, rule, dependencies and
  target candidate name. Real target IDs remain null until deployment.
- candidate_ossie.yaml: generated from these extracted fields, not the pilot catalog.
- exceptions.json: unknown calculations, blocked dependencies, unimplemented visuals,
  dashboards and parameters. Nothing is silently delegated to AI or dropped.
- migration_report.json: explicit counts, scope and verification boundaries.
- manifest.json: deterministic hashes of compiler-produced artifacts.

Supported rules are fully matched direct COUNT/SUM/AVG/MIN/MAX expressions over
physical fields (non-COUNT aggregates currently numeric only), and conditional
SUM(IF dimension = literal THEN 1 ELSE 0 END)/COUNT(field). Unknown syntax fails
closed. Only one direct PostgreSQL schema.table source is accepted. Joins, custom
SQL, multiple sources and calculated dependencies are review-gated. Physical field
names must be portable identifiers; literal values are SQL-escaped. Source metadata
is best effort and must be validated against physical schema in the target adapter.

Result on the genuine resolution workbook: 4 calculated fields, 2 candidates,
1 manual review (DATEDIFF), 1 blocked dependency (average of that row calculation).
All four worksheet operations and both dashboard operations are unsupported by
this compiler. They are still represented in exceptions. Closed Rate is defined
in the source but not visualized, and is included in semantic conversion scope.

Generated request-count and closed-rate expressions were executed read-only in
PostgreSQL and matched independent reference SQL for 17 agency groups. This is
local SQL validation, not Strategy evaluation of those expressions.

The candidate follows a pinned upstream Apache development schema and uses
dataset-scoped metrics. Acceptance of that schema version, metric scope, dialect,
source mapping and generated SQL by the actual Mosaic release remains unverified.
The existing view-based ossie command is a separate design generator and must not
be described as a Tableau conversion.

IDs are scoped to workbook content hash and source datasource/field identifiers;
they are deterministic for identical input, not durable cross-revision estate IDs.
Artifact writes replace individual files atomically; entire runs are not an atomic
transaction and concurrent runs must use separate output directories.

Next work:

1. Expand tested expression rules and dependency/grain semantics.
2. Verify release-specific Strategy model creation/import and publication interfaces;
   implement a scripted target adapter where supported.
3. Investigate persistent dashboard authoring/import separately. Neither failure
   to find an API nor an existing execution API proves authoring is impossible.
4. Run independent Tableau/Strategy exports and reconcile matching contexts.

If a step cannot be scripted through a verified interface, report the specific
capability gap with evidence. An AI/UI fallback requires an explicit scope decision;
it is not assumed to be part of the migration pipeline.

## Target contract and warehouse gate

With credentials configured in ignored .env and the optional Strategy SDK installed:

```bash
# Read-only capability inventory
.venv/bin/python scripts/strategy_preflight.py
# Prepare source-derived model plan (no object creation)
.venv/bin/python tools/qualification/strategy_model_contract.py --path inputs/nyc311_resolution.twb
# Real API contract: create/read/discard an uncommitted model; never publish
.venv/bin/python tools/qualification/strategy_model_contract.py --path inputs/nyc311_resolution.twb --execute
# After configuring the same warehouse in Strategy and setting its datasource ID
.venv/bin/python tools/operations/strategy_warehouse_check.py --path inputs/nyc311_resolution.twb
```

The contract execution passed on the real trial. The warehouse gate currently
exits 2 because no POC datasource binding exists. Catalog checks validate column
presence only; independent result reconciliation remains necessary. Strategy Cloud
requires supported access to PostgreSQL through SDS or a reachable hosted warehouse.

## Verified SDS target datasource — 2026-11-12

The missing source-binding prerequisite is resolved. Run
tools/operations/provision_strategy_sds.py with configured local SDS agent ID/name to create
or reuse the verified PostgreSQL datasource. It stores the target datasource ID in
ignored .env. tools/operations/strategy_warehouse_check.py --path inputs/nyc311_resolution.twb
--preview passed against real Strategy: seven columns and 1,000,000 rows, matching
independent local SQL. The previous missing-binding exit applies only when no ID
is configured. See SDS_SETUP.md for release-specific routing evidence and limits.
A data-bearing semantic model and converted metric execution remain the next work.

## Semantic deployment and vendor results — 2026-11-12

The real source-derived Mosaic deployment is now verified. See MOSAIC_MIGRATION.md
for commands, actual IDs and lifecycle behavior. Requests and Closed Rate execute
in the live model; 17 agency and 7 borough groups match independent SQL. Requests
also matches the saved Tableau agency export exactly. Remaining calculations and
all visualization operations stay in exceptions. Connect-live commit/query does
not use the cache publication workflow. Ossie import remains unverified.

Final typed-result qualification: Requests is exact; the numeric Closed Rate
response is observed at ten fractional decimals and matches SQL within the explicit
1e-10 POC tolerance. The stricter 1e-12 check fails and remains in the audit evidence.
See MOSAIC_MIGRATION.md rather than relying on the earlier text-output precision.

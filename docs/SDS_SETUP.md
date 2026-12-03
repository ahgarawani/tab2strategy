# Local SDS POC deployment

The 12 November 2026 trial used the vendor image `dgs-sds:m2610-.-11.6.1000.00564`.
The agent reconnected after a restart, and Strategy successfully queried PostgreSQL through SDS.
Use the checks below to determine the state of your installation.

## Start and verify

The verified package must be extracted under secrets/sds/runtime. If restoring on
a new machine, extract secrets/sds/secure-data-service-container.zip there first.
The warehouse Compose stack and its warehouse_private network must already exist.

```bash
bash tools/operations/start_sds.sh
.venv/bin/python tools/operations/verify_sds.py
docker compose -p stc-sds --profile sds ps dgs-sds
```

The start script loads the pinned vendor image when missing and applies the same
volume ownership preparation as the supplied launcher. The launcher selects the existing `stc-sds` project so Compose reuses the registered agent and its named volumes.
Stop with `docker compose -p stc-sds --profile sds stop dgs-sds`; do not remove volumes
unless intentionally deleting the agent registration and stored logins.

Open http://localhost:8080/ on the PC. HTTPS is also exposed on port 8443 using
the vendor's default certificate. All published ports bind to 127.0.0.1. SDS has
outbound access and shares only the warehouse's private Docker network. PostgreSQL
remains independently deployable and loopback-published for Tableau.

## Real checks completed

- Native SDS listener and Java configuration service started.
- Local web interface returns HTTP 200.
- Registered STC Migration POC against the supplied cloud Library.
- Authentication and command channel connected; cloud lists stc-sds-agent.
- Restart retained registration and automatically restored the command channel.
- An ephemeral psql client in SDS's network namespace queried 1,000,000 NYC311
  rows as poc_strategy_ro; INSERT/UPDATE/DELETE privileges are false.
- Curl inside SDS reached the cloud status endpoint with certificate verification.
- Warehouse stayed healthy; agent uses approximately 487 MiB at idle in this test.

Evidence: outputs/sds/local_checks.json and registration.json. The psql test is
network/permission evidence; it does not execute a query through SDS's own driver.

## Strategy warehouse binding

The local SDS database login STC_POC_PostgreSQL_RO is created using the real
poc_strategy_ro credentials stored locally. No actual warehouse password was sent
to Strategy Cloud. The vendor's documented Mosaic configuration uses:

| Setting | Value |
|---|---|
| Database | PostgreSQL |
| Host | warehouse |
| Port | 5432 |
| Database name | stc_poc |
| Gateway Agent | stc-sds-agent |
| Authentication | Standard |
| Use Vault | Disabled |
| Username in Mosaic SDS connection | STC_POC_PostgreSQL_RO (local SDS login name) |
| Password in Mosaic SDS connection | Non-secret placeholder, replaced by SDS |

The supported UI path is Mosaic Studio > Sources > Add Database > PostgreSQL >
select the SDS agent > Test > Save. The tenant's shipped mojo-di.js connection editor appends USING_DGC_ID and
USING_DGC_NAME to the connection string. These were observed rather than guessed,
and tested using the public REST connection-test endpoint (204 success). Public
keyword documentation was not found; compatibility is verified for this tenant,
not claimed for arbitrary Strategy releases.

tools/operations/provision_strategy_sds.py creates the datasource through POST /api/datasources,
stores its ID in ignored .env, and reuses an exact matching definition on reruns.
Configuration drift fails without overwriting. Actual warehouse passwords remain
in SDS; cloud metadata contains a placeholder. Environment settings required:
STRATEGY_SDS_AGENT_ID and STRATEGY_SDS_AGENT_NAME, plus the existing SDK credentials.

```bash
.venv/bin/python tools/operations/provision_strategy_sds.py
.venv/bin/python tools/operations/strategy_warehouse_check.py --path inputs/nyc311_resolution.twb --preview
```

Provisioning is serial and name-based; concurrent multi-process provisioning is
not supported. These are connection checks and do not publish a Mosaic model.

Verified on 2026-11-12: cloud datasource E1E38443D8494395C69E3FB01EE2711A
(STC_POC_PostgreSQL_SDS) created, read back and reused without duplicates. Real
Strategy catalog requests found public_data.nyc311 and all seven source columns.
The preview endpoint with includeRowCount=true returned 1,000,000 total rows,
matching an independent local read-only SQL count. Preview data was returned;
its nested array count is recorded without assuming row/column orientation.
The cloud routing and warehouse query prerequisite is now verified.

Evidence: outputs/sds/connection_test.json, datasource_provision.json,
connection_test_plan.json and outputs/strategy_discovery/warehouse_binding.json.
No data-bearing model was published; calculation/filter/dashboard equivalence is
not established by a table count. No AI or Desktop UI was used for this milestone.

## Verification and support boundaries

The POC registration and local login setup used HTTP calls observed in the supplied
SDS UI client. No public SDK/OpenAPI contract was found for these local endpoints;
exploratory bootstrap scripts remain under ignored outputs/sds. They are not part
of the supported migration adapter or proof of public API support.

The vendor auto-updater is not deployed; the agent image is pinned. The supplied
updater requests Docker socket access. Plan upgrades explicitly using vendor guidance.

Docker exposes about 13.6 GiB RAM; the POC caps SDS at 8 GiB. This is below the
published 32 GB sizing. Ubuntu WSL is also not the documented RHEL Linux host.
Startup success does not validate sizing, supportability, concurrency or load.

The supplied agent logs that its internal HTTP client trusts all certificates;
inspection found this behavior in the packaged OkHttp configuration. Our SDK and
curl checks verify cloud certificates, but that does not establish certificate
verification for the agent's own channel. Resolve this with Strategy before any
production use; vendor binaries were not modified.

References:
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/secure_data_service.htm
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/mosaic_model_sds.htm

## Subsequent semantic milestone — 2026-11-12

The warehouse binding has now been used by a genuine source-derived live Mosaic
model. Two metrics execute through SDS and reconcile at agency/borough grains.
See MOSAIC_MIGRATION.md for exact coverage, commands and undeployed exceptions.
This supersedes the earlier connection-only milestone without claiming full
workbook/dashboard equivalence or YAML import verification.

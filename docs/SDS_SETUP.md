# Secure Data Service setup

Use the local SDS agent when Strategy Cloud needs to query the project warehouse. The Compose service uses the pinned vendor image and persisted agent registration.

## Start and verify

The verified package must be extracted under secrets/sds/runtime. If restoring on
a new machine, extract secrets/sds/secure-data-service-container.zip there first.
The warehouse Compose stack and its warehouse_private network must already exist.

```bash
bash tools/operations/start_sds.sh
.venv/bin/python tools/operations/verify_sds.py
docker compose -f docker-compose.sds.yml ps dgs-sds
```

The start script loads the pinned vendor image when missing and applies the same
volume ownership preparation as the supplied launcher. The SDS Compose file declares the existing `stc-sds` project so Compose reuses the registered agent and its named volumes.
Stop with `docker compose -f docker-compose.sds.yml stop dgs-sds`; do not remove volumes
unless intentionally deleting the agent registration and stored logins.

Open http://localhost:8080/ on the PC. HTTPS is also exposed on port 8443 using
the vendor's default certificate. All published ports bind to 127.0.0.1. SDS has
outbound access and shares only the warehouse's private Docker network. PostgreSQL
remains independently deployable and loopback-published for Tableau.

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

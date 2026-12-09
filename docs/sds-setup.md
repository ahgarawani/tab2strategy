# Secure Data Service setup

Strategy Secure Data Service (SDS) lets Strategy Cloud read the local warehouse. Most teammates never need to touch it: only whoever maintains the shared Strategy connection does.

## Why it is needed

The migration is only proved when Strategy and Tableau read the **same data** ([decision 11](decisions.md#11-a-local-postgresql-warehouse-shared-by-tableau-and-strategy)). Tableau Desktop reaches the warehouse directly on this PC. Strategy runs in the cloud, and cannot open a connection into a private PC or office network. Opening the warehouse to the internet is not acceptable, and the warehouse password must not be stored in Strategy Cloud.

SDS solves both problems: a small agent runs next to the warehouse and connects **out** to Strategy Cloud, the same way a browser does. Strategy sends its queries back over that connection, and the agent runs them against the warehouse with a password that never leaves the PC.

## How it works

```mermaid
flowchart TB
    subgraph PC["This PC"]
        TD["Tableau Desktop"]
        TOOL["Migration tool"]
        subgraph DOCKER["Docker"]
            SDS["SDS agent"]
            WH[("PostgreSQL warehouse")]
            SDS --> WH
        end
        TD --> WH
        TOOL --> WH
    end
    SC["Strategy Cloud"] <--> SDS
```

The two-way arrow represents one HTTPS connection opened by SDS. Cloud queries return over that connection. Desktop and the migration tool use the loopback warehouse port (54329 by default). The agent uses the private Docker network on port 5432.

1. The agent runs as a Docker container (`docker-compose.sds.yml`). It joins the warehouse's private network, so it reaches PostgreSQL at host `warehouse`, port `5432`. Nothing new is opened on the PC: its own web pages listen only on `127.0.0.1`.
2. The agent is **registered** with the Strategy Cloud tenant, which gives it an agent ID and name. Strategy then knows where to send queries for it.
3. Inside the agent, a **local database login** named `<prefix>_RO` (`T2S_PostgreSQL_RO` by default; the prefix is the `STRATEGY_SDS_DATASOURCE_PREFIX` setting) holds the real `poc_strategy_ro` password. Strategy refers to the login by name only.
4. In Strategy, a **datasource** named `<prefix>_SDS` (`T2S_PostgreSQL_SDS` by default) points at the agent: its connection string names the agent (`USING_DGC_ID`, `USING_DGC_NAME`), and its password is a placeholder that the agent replaces. The ID of this datasource is `STRATEGY_WAREHOUSE_DATASOURCE_ID` in `.env`, which the migration uses to verify bindings.

## How it was set up

This is the history of the proof-of-concept setup, so it can be repeated on another machine.

1. **Downloaded the vendor package.** The Strategy SDS container package for release 11.6.1000.00564 (October 2026, about 1.8 GB) was downloaded from Strategy. Its SHA-256 and archive checksums were verified and recorded in `secrets/sds/download_provenance.json`. The package is vendor material, so it lives in the ignored `secrets/sds/` folder and is never committed.
2. **Extracted it** to `secrets/sds/runtime/`, which holds the Docker image `dgs-sds.tar` and the vendor's own launch scripts. A second copy in `secrets/sds/inspection/` was used only to read the vendor scripts.
3. **Started the agent** with `tools/start_sds.sh`. It loads the pinned image if it is missing, prepares the volume ownership the same way the vendor launcher does, and starts the container through `docker-compose.sds.yml`. The vendor's auto-updater was deliberately left out: it needs access to the Docker socket, and the image stays pinned.
4. **Registered the agent and created the local login** in the agent's web page at http://localhost:8080/. The agent ID and name were stored in `.env` as `STRATEGY_SDS_AGENT_ID` and `STRATEGY_SDS_AGENT_NAME` (`./dev env --only sds`).
5. **Created the Strategy datasource** with `tools/provision_strategy_sds.py`, which tests the connection first, then creates or reuses the datasource and writes its ID to `.env`.
6. **Checked it** with `tools/verify_sds.py` (local agent checks) and `tools/strategy_warehouse_check.py` (a query through Strategy).

The sections below give the exact commands and settings.

## Start and verify

The verified package must be extracted under secrets/sds/runtime. If restoring on
a new machine, extract secrets/sds/secure-data-service-container.zip there first.
The warehouse Compose stack and its warehouse_private network must already exist.

```bash
bash tools/start_sds.sh
.venv/bin/python tools/verify_sds.py
docker compose -f docker-compose.sds.yml ps dgs-sds
```

The start script loads the pinned vendor image when missing and applies the same
volume ownership preparation as the supplied launcher. The SDS Compose file names its project with the `SDS_DOCKER_PROJECT` setting (`t2s-sds` by default; the container is that name plus `-agent`). Keep the name an agent was started with, so Compose reuses the registered agent and its named volumes.
Stop with `docker compose -f docker-compose.sds.yml stop dgs-sds`; do not remove volumes
unless intentionally deleting the agent registration and stored logins.

Open http://localhost:8080/ on the PC. HTTPS is also exposed on port 8443 using
the vendor's default certificate. All published ports bind to 127.0.0.1. SDS has
outbound access and shares only the warehouse's private Docker network. PostgreSQL
remains independently deployable and loopback-published for Tableau.

## Strategy warehouse binding

The local SDS database login `<prefix>_RO` is created using the real
poc_strategy_ro credentials stored locally. No actual warehouse password was sent
to Strategy Cloud. The vendor's documented Mosaic configuration uses:

| Setting | Value |
|---|---|
| Database | PostgreSQL |
| Host | warehouse |
| Port | 5432 |
| Database name | tab2strategy |
| Gateway Agent | `<SDS_DOCKER_PROJECT>-agent` (`t2s-sds-agent` by default) |
| Authentication | Standard |
| Use Vault | Disabled |
| Username in Mosaic SDS connection | `<prefix>_RO` (local SDS login name) |
| Password in Mosaic SDS connection | Non-secret placeholder, replaced by SDS |

The supported UI path is Mosaic Studio > Sources > Add Database > PostgreSQL >
select the SDS agent > Test > Save. The tenant's shipped mojo-di.js connection editor appends USING_DGC_ID and
USING_DGC_NAME to the connection string. These were observed rather than guessed,
and tested using the public REST connection-test endpoint (204 success). Public
keyword documentation was not found; compatibility is verified for this tenant,
not claimed for arbitrary Strategy releases.

tools/provision_strategy_sds.py creates the datasource through POST /api/datasources,
stores its ID in ignored .env, and reuses an exact matching definition on reruns.
Configuration drift fails without overwriting. Actual warehouse passwords remain
in SDS; cloud metadata contains a placeholder. Environment settings required:
STRATEGY_SDS_AGENT_ID and STRATEGY_SDS_AGENT_NAME, plus the existing SDK credentials.

```bash
.venv/bin/python tools/provision_strategy_sds.py
.venv/bin/python tools/strategy_warehouse_check.py --path examples/requests/requests.twb --preview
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

See also: [Design decisions](decisions.md#12-reach-the-local-warehouse-from-strategy-cloud-through-sds) · [tools/README](../tools/README.md) · [Operator guide](operations.md)

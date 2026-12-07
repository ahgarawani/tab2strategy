# STC Tableau-to-Strategy migration framework

A Python proof of concept for migrating genuine Tableau workbook definitions to Strategy semantic objects and dashboards, backed by an independent PostgreSQL warehouse. Unsupported conversions are recorded for review. There is no AI agent in the migration runtime.

The default route verifies an existing published Mosaic model and authors a single horizontal bar. Other qualified routes have their own source, binding and validation requirements. See [routes and qualification boundaries](docs/LOW_LEVEL_DESIGN.md#route-and-stage-selection).

Planning runs offline. **`./migrate run` writes to the configured Strategy environment.** Review the plan and supply genuine Tableau references before deployment.

## Local setup

Use Linux or WSL. Python 3.12 is the tested version. The local warehouse uses Docker Compose v2. Offline extraction and tests do not require vendor credentials.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r service/requirements.txt
# Create only if .env does not already exist; never overwrite existing credentials.
test -f .env || (umask 077; cp .env.example .env)
```

Set distinct development passwords in `.env`. The warehouse listens on localhost at the port set by `PGHOST_PORT` (default `54329`).

```bash
docker compose up -d warehouse
docker compose --profile provision run --rm provision
docker compose run --rm migration
```

The base Compose file runs the warehouse, provisioning job and migration service. SDS runs as a separate project and joins the warehouse network. Start it using the [SDS setup guide](docs/SDS_SETUP.md).

For a licensed local Tableau Server, set `TABLEAU_SERVER_IMAGE` and `TABLEAU_SERVER_LICENSE_KEY`, supply `secrets/tableau_admin_password.txt`, and enable the Tableau overlay:

```bash
docker compose -f docker-compose.yml -f docker-compose.tableau-server.yml --profile tableau-server up -d tableau-server
```

Use `./migrate` on the host for the full workflow. Configure Strategy credentials and warehouse bindings in `.env` as described in the operating guide. Install the dependencies for the integrations you use.

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt
.venv/bin/python -m pip install -r service/requirements-ui.txt
.venv/bin/python -m playwright install chromium
# Optional screenshot comparisons:
.venv/bin/python -m pip install -r service/requirements-visual.txt
```

## Installed CLI

Install with `python -m pip install .` in a virtual environment, then run `stc-migrate --help`. The wheel includes the migration code and pinned Ossie schema. In an installed environment the current directory is the default workspace. Set `STC_MIGRATION_WORKSPACE` to select another directory. Supply the catalogs, source workbooks, validation exports and credentials required by your commands in that workspace. Live integrations use the optional `strategy`, `ui` and `visual` extras.

## Use the framework

```bash
./migrate                       # Interactive terminal (TUI)
./migrate --help                # CLI commands
./migrate doctor                # Local environment inspection
./migrate sync                  # Refresh inventory from configured source locations
./migrate status                # View migration estate status
./migrate glossary grain        # View glossary definitions
```

## Architecture and workspace

The application uses ports and adapters. A CLI command enters through `stc_migration/interfaces/`. A use case in `stc_migration/application/` coordinates the work and applies rules from `stc_migration/domain/`. Ports describe the external operations the use case needs. For a named migration run, `stc_migration/bootstrap.py` supplies adapters for reading Tableau, calling Strategy and recording results. [Where to put a change](CONTRIBUTING.md#choose-the-owner-of-a-change) · [Architecture diagram](docs/LOW_LEVEL_DESIGN.md#entry-points-and-dependencies)

`outputs/` is the workspace’s local record of migration activity. Start with `outputs/runs/<name>/run.json` for one run or use `./migrate status <name>`. Keep this directory when you need to resume a run, retain a review decision or show how a result was verified. Git tracks only its empty-directory placeholder. [Output layout and recovery](docs/LOW_LEVEL_DESIGN.md#persistence-and-recovery)

## Project guides

| Task | Guide |
| --- | --- |
| Plan, execute, inspect or recover a migration | [Operator guide](docs/OPERATIONS.md) |
| Trace a command through the application and its stored evidence | [Low-level design and migration journey](docs/LOW_LEVEL_DESIGN.md) |
| Connect Strategy Cloud to the warehouse | [Secure Data Service setup](docs/SDS_SETUP.md) |
| Develop, test and submit a change | [Development guide](CONTRIBUTING.md) |

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -v
# Additional read-only PostgreSQL contracts, after warehouse provisioning:
RUN_POSTGRES_CONTRACT=1 .venv/bin/python -m unittest discover -s tests -v
```

Offline tests verify deterministic source extraction, conversion guards, real-response fixtures, pipeline recovery, and CLI/TUI parity.

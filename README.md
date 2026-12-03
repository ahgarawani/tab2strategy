# STC Tableau-to-Strategy migration framework

A Python proof of concept for migrating genuine Tableau workbook definitions to Strategy semantic objects and dashboards, backed by an independent PostgreSQL warehouse. Unsupported conversions are recorded for review. There is no AI agent in the migration runtime.

The default route verifies an existing published Mosaic model and authors a single horizontal bar. Other qualified routes have their own source, binding and validation requirements. See [migration scope and evidence](docs/IMPLEMENTATION_STATUS.md).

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

The same Compose file defines the optional integrations. Start the registered SDS agent through the [SDS launcher](docs/SDS_SETUP.md). For a licensed local Tableau Server, set `TABLEAU_SERVER_IMAGE` and `TABLEAU_SERVER_LICENSE_KEY`, supply `secrets/tableau_admin_password.txt`, and run `docker compose --profile tableau-server up -d tableau-server`.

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

### Plan and execute migration

For a supported, genuine Tableau workbook and its exported reference results:

```bash
./migrate plan --source inputs/demo/my_mosaic_lab.twb --name my-lab \
  --tableau-export outputs/training/tableau_exports/requests.tsv
./migrate inspect my-lab ir --pager
./migrate inspect my-lab model-plan
./migrate run my-lab
./migrate status my-lab
```

Run journals, snapshots, review decisions, and reconciliation evidence remain under `outputs/`.

For a first migration, follow the [worked example](docs/FRAMEWORK_OPERATING_GUIDE.md). The [documentation index](docs/README.md) links to command reference, troubleshooting, training and historical records.

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -v
# Additional read-only PostgreSQL contracts, after warehouse provisioning:
RUN_POSTGRES_CONTRACT=1 .venv/bin/python -m unittest discover -s tests -v
```

Offline tests verify deterministic source extraction, conversion guards, real-response fixtures, pipeline recovery, and CLI/TUI parity. Historical results are documented in [TEST_EVIDENCE.md](TEST_EVIDENCE.md).

## Application architecture

The migration runtime uses ports and adapters. Start at `./migrate` or `python -m service`. The CLI wires the workspace in `service/bootstrap.py`.

| Layer | Responsibility |
| --- | --- |
| `service/domain/` | Workbook semantics, calculation rules, physical source matching, visual contracts, and numeric comparisons. |
| `service/application/` | Workbook assessment, stage sequencing, debugging, reconciliation, and run evidence. Ports describe the capabilities the workflows call. |
| `service/adapters/` | Tableau input, Strategy and browser operations, PostgreSQL queries, SQLite inventory, run storage, and subprocess execution. |
| `service/interfaces/` | CLI, terminal UI, and worker argument parsing. |

For example, `run` invokes the migration pipeline, which selects stages and records their results. The process adapter launches package workers. A Mosaic deployment worker checks the saved model binding before proceeding. Operators can still invoke its original `scripts/deploy_mosaic.py` path. See the [low-level design](docs/LOW_LEVEL_DESIGN.md) for the stage contracts, dependency boundaries and recovery behavior.

## Repository layout

| Path | Purpose |
| --- | --- |
| `service/` | Extraction, intermediate representations, target adapters and CLI/TUI |
| `scripts/` | Compatibility launchers for existing worker commands |
| `tools/` | Checkout utilities grouped under `qualification/`, `operations/` and `training/` |
| `config/` | Declarative catalogs, validation profiles |
| `warehouse/` | Independently deployable PostgreSQL schema and synthetic data SQL |
| `tests/` | Offline tests and documented sanitized vendor-response fixtures |
| `docs/` | Operating guides, integration research and historical assessments |
| `inputs/`, `outputs/`, `secrets/` | Local sources, execution evidence and vendor/runtime assets (Git ignored) |
| `project_init/`, `docs/study/` | Original courseware and private study materials (Git ignored) |

Credentials, datasets, and runtime evidence are local and excluded from Git. See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines. Historical context is archived in [README_POC_HISTORY.md](docs/archive/README_POC_HISTORY.md).

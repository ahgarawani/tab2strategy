# STC Tableau-to-Strategy migration framework

A Python proof of concept for migrating genuine Tableau workbook definitions to Strategy semantic objects and dashboards, backed by an independent PostgreSQL warehouse. Unsupported conversions are recorded for review. There is no AI agent in the migration runtime.

## Qualification boundaries

The qualified demonstration covers a narrow single-bar Mosaic-backed route and an explicit two-bar SQL route. It does **not** establish general workbook or pixel-perfect dashboard migration. Chart authoring currently uses deterministic, headless browser automation; it is release-sensitive. Generated Ossie YAML remains a candidate until imported and verified in Mosaic Studio. Offline test fixtures do not establish live vendor integration.

## Deployment warnings

- Planning (`./migrate plan`) is completely offline.
- **`./migrate run` writes directly to the configured real Strategy environment.** Always review the plan and references before deploying.
- Never overwrite existing credentials in `.env`.
- Private connectivity from Strategy Cloud requires an appropriately configured SDS or reachable warehouse; vendor licenses and SDS packages are not included.

## Key guides

- [Operating guide and hands-on exercise](docs/FRAMEWORK_OPERATING_GUIDE.md)
- [CLI and tabbed terminal interface](docs/CLI_GUIDE.md)
- [Pipeline debugger guide](docs/PIPELINE_DEBUGGER.md)
- [Implementation status and verification boundaries](docs/IMPLEMENTATION_STATUS.md)
- [SDS setup guide](docs/SDS_SETUP.md)
- [Documentation index](docs/README.md)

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

Use `./migrate` on the host for the full workflow. Configure Strategy credentials and warehouse bindings in `.env` as described in the operating guide. Install the dependencies for the integrations you use.

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt
.venv/bin/python -m pip install -r service/requirements-ui.txt
.venv/bin/python -m playwright install chromium
# Optional screenshot comparisons:
.venv/bin/python -m pip install -r service/requirements-visual.txt
```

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

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -v
# Additional read-only PostgreSQL contracts, after warehouse provisioning:
RUN_POSTGRES_CONTRACT=1 .venv/bin/python -m unittest discover -s tests -v
```

Offline tests verify deterministic source extraction, conversion guards, real-response fixtures, pipeline recovery, and CLI/TUI parity. Historical results are documented in [TEST_EVIDENCE.md](TEST_EVIDENCE.md).

## Application architecture

Model and dashboard reconciliation use ports and adapters. Both the pipeline and the standalone reconciliation commands run the same use cases.

| Responsibility | Where to look |
| --- | --- |
| Select stages, enforce prerequisites, resume runs | `service/pipeline.py` |
| Parse operator arguments and wire dependencies | `service/interfaces/reconciliation.py` |
| Coordinate reconciliation and record its outcome | `service/application/` |
| Query external systems and execute child processes | `service/adapters/` |
| Compare results by business key and tolerance | `service/domain/reconciliation.py` |

To change what counts as a mismatch, edit the domain rule. To support a new query mechanism, implement the operation the use case calls and wire it at the command entry point. The subprocess runner keeps stage logs, progress, and interruption handling available to the CLI and debugger.

## Repository layout

| Path | Purpose |
| --- | --- |
| `service/` | Extraction, intermediate representations, target adapters and CLI/TUI |
| `scripts/` | Integration, qualification, dataset and study preparation utilities |
| `config/` | Declarative catalogs, validation profiles and pinned Ossie schema |
| `warehouse/` | Independently deployable PostgreSQL schema and synthetic data SQL |
| `tests/` | Offline tests and documented sanitized vendor-response fixtures |
| `docs/` | Operating guides, integration research and historical assessments |
| `inputs/`, `outputs/`, `secrets/` | Local sources, execution evidence and vendor/runtime assets (Git ignored) |
| `project_init/`, `docs/study/` | Original courseware and private study materials (Git ignored) |

Credentials, datasets, and runtime evidence are local and excluded from Git. See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines. Historical context is archived in [README_POC_HISTORY.md](docs/archive/README_POC_HISTORY.md).

# STC Tableau-to-Strategy migration framework

A Python proof of concept for migrating genuine Tableau workbook definitions to
Strategy semantic objects and dashboards, backed by an independent PostgreSQL
warehouse. Unsupported conversions are recorded for review. There is no AI agent
in the migration runtime.

The qualified demonstration covers a narrow single-bar Mosaic-backed route and
an explicit two-bar SQL route. It does **not** establish general workbook or
pixel-perfect dashboard migration. Chart authoring currently uses deterministic,
headless browser automation; it is release-sensitive. Generated Ossie YAML remains
a candidate until imported and verified in Mosaic Studio.

## Start here

- [Operating guide and hands-on exercise](docs/FRAMEWORK_OPERATING_GUIDE.md)
- [CLI and tabbed terminal interface](docs/CLI_GUIDE.md)
- [Implementation status and verification boundaries](docs/IMPLEMENTATION_STATUS.md)
- [Documentation index](docs/README.md)

## Local setup

Use Linux or WSL, Python 3.12 (the tested local version), and Docker Compose v2
for PostgreSQL. Offline extraction and tests do not require vendor credentials.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r service/requirements.txt
# Create only if .env does not already exist; never overwrite existing credentials.
test -f .env || (umask 077; cp .env.example .env)
```

Set strong, distinct development passwords in `.env` before starting the warehouse.
The warehouse port is bound to localhost. A fresh warehouse initializes synthetic
schemas and data; provisioning creates the separate read-only integration roles.

```bash
docker compose up -d warehouse
docker compose --profile provision run --rm provision
docker compose run --rm migration
```

The Compose migration command is the original local smoke workflow. The complete
migration console runs on the host through `./migrate`. Genuine source workbooks,
Tableau result exports and vendor access must be supplied for live migration.
Optional integrations have separate dependency files:

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt
.venv/bin/python -m pip install -r service/requirements-ui.txt
.venv/bin/python -m playwright install chromium
# Optional screenshot comparisons:
.venv/bin/python -m pip install -r service/requirements-visual.txt
```

Configure Strategy credentials and warehouse/model bindings through `.env` and
the [operating guide](docs/FRAMEWORK_OPERATING_GUIDE.md). Private connectivity from
Strategy Cloud requires an appropriately configured SDS or reachable warehouse;
see [SDS setup](docs/SDS_SETUP.md). Vendor licenses and SDS packages are not included.

## Use the framework

```bash
./migrate                       # Interactive terminal: horizontal pages
./migrate --help                # CLI commands
./migrate doctor                # Local environment inspection
./migrate sync                  # Refresh inventory from configured source locations
./migrate status
./migrate glossary grain
```

The TUI follows the workflow from source inventory through migration runs,
review queues and saved evidence. Open a run to access stage stepping,
breakpoints and saved-history replay; see the
[debugger guide](docs/PIPELINE_DEBUGGER.md). Every CLI action and argument remains
available through advanced operation options. On a noninteractive terminal,
bare invocation prints help. For a supported, genuine Tableau workbook and its
exported reference results:

```bash
./migrate plan --source inputs/demo/my_mosaic_lab.twb --name my-lab \
  --tableau-export outputs/training/tableau_exports/requests.tsv
./migrate inspect my-lab ir --pager
./migrate inspect my-lab model-plan
./migrate run my-lab
./migrate status my-lab
```

Planning is offline. **Run writes to the configured real Strategy environment.**
Review the plan and follow the exercise before deploying. Run journals, snapshots,
review decisions and reconciliation evidence remain under `outputs/`.

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -v
# Additional read-only PostgreSQL contracts, after warehouse provisioning:
RUN_POSTGRES_CONTRACT=1 .venv/bin/python -m unittest discover -s tests -v
```

Tests include deterministic source extraction, conversion guards, real-response
contract fixtures, pipeline recovery, reconciliation and CLI/TUI parity. Offline
fixtures do not establish a live vendor integration. PostgreSQL and optional image
tests can skip when their explicit prerequisites are absent. Historical live
results are described in [test evidence](TEST_EVIDENCE.md); actual generated evidence
is local and is not distributed in Git.

## Repository layout and local assets

| Path | Purpose |
| --- | --- |
| `service/` | Extraction, intermediate representations, target adapters and CLI/TUI |
| `scripts/` | Integration, qualification, dataset and study preparation utilities |
| `config/` | Declarative catalogs, validation profiles and pinned Ossie schema |
| `warehouse/` | Independently deployable PostgreSQL schema and synthetic data SQL |
| `tests/` | Offline tests and documented sanitized vendor-response fixtures |
| `docs/` | Operating guides, integration research and historical assessments |
| `inputs/`, `outputs/`, `secrets/` | Ignored local sources, execution evidence and vendor/runtime assets |
| `project_init/`, `docs/study/` | Ignored original courseware and private study materials |

Git excludes credentials, virtual environments, datasets, vendor distributions and
runtime state. Those files remain on the workstation. A clone intentionally does
not contain the active trial's workbooks, warehouse volume, SDS installation or
run history. Recreate synthetic sources using the documented scripts and supply
licensed integrations separately. Do not add original STC data or licensed
courseware to source control. See [contributing](CONTRIBUTING.md) for repository checks.

The [previous README](docs/archive/README_POC_HISTORY.md) is retained as historical
context; its milestone counts and retired targets do not describe the active estate.

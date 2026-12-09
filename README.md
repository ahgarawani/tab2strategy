# tab2strategy: Tableau-to-Strategy migration

This tool moves Tableau dashboards to Strategy and proves the numbers still match.

It reads a Tableau workbook file (`.twb` or `.twbx`). From the workbook it works out which fields, calculations and charts can be rebuilt in Strategy. On the default route, it verifies an existing Mosaic model and builds a Strategy dashboard against it. Last, it compares what the saved Strategy objects return with the PostgreSQL warehouse and with an export taken from Tableau. Anything it cannot convert with certainty goes on a review list. It never guesses. There is no AI in the migration itself: the same inputs always give the same result.

The project is a proof of concept. It supports a deliberately small set of patterns well, and reports everything else clearly. See [what the tool supports so far](docs/supported.md).

Every setting lives in one file, `.env`. Change it on the Settings tab of the terminal screen (`./migrate`) or with `./dev env`; see [Change settings](docs/operations.md#change-settings).

## Safe and live commands

| Kind | Commands | Effect |
| --- | --- | --- |
| Offline | `assess`, `plan`, `inspect`, `status`, `runs`, `progress`, `supported`, `translate`, `translations`, `tableau-readings`, `import-extract` (preview), `settings`, `artifacts`, `glossary`, `./dev test` | Use local files. Planning writes run artifacts under `outputs/`; `translate --save` writes `rules/metric_translations.json`; `import-extract --apply` creates a database in the local warehouse. |
| Live, read-only | `doctor --live`, `validate` | Contact Strategy to read and query. Nothing is created. |
| Live, writes | `models --apply`, `import-extract --datasource`, `run`, `resume`, `run-workbook`, `run-zoned`, `debug … step`, `debug … continue`, `debug … rerun` | **Create or change objects in the configured Strategy environment.** Check the plan and the target first. |

`./migrate modes` prints this classification for every command.

## Quick start

Set up once with the bootstrap script for your machine. It installs what is missing, gets the code and runs `./init`:

| Machine | Run | Guide |
| --- | --- | --- |
| Windows | `powershell -ExecutionPolicy Bypass -File bootstrap\windows.ps1` | [Set up on Windows](docs/setup-windows.md) |
| macOS or Linux | `sh bootstrap/linux-macos.sh` | [Set up on macOS or Linux](docs/setup-macos-linux.md) |

Then, in the project folder (on Windows, in Ubuntu or with the `migrate` command the script adds):

```bash
./init                      # setup again at any time: installs, creates .env, starts the warehouse, tests
./migrate assess --source examples/requests/requests.twb
./migrate plan --source examples/requests/requests.twb --name requests-tutorial \
  --validation examples/requests/validation.json
./migrate inspect requests-tutorial ir
```

Run `./migrate` with no arguments for an interactive terminal screen, or `./migrate --help` for all commands. The [tutorial](docs/tutorial.md) explains each step.

## Documentation

| I want to… | Read |
| --- | --- |
| Understand what the tool does and its vocabulary | [Concepts](docs/concepts.md) |
| Know the rules every migration must follow | [Migration policy](docs/migration-policy.md) |
| Set up my Windows laptop | [Set up on Windows](docs/setup-windows.md) |
| Set up my Mac or Linux machine | [Set up on macOS or Linux](docs/setup-macos-linux.md) |
| Try a first migration with the example workbook | [Tutorial](docs/tutorial.md) |
| Plan, run, check or recover a real migration | [Operator guide](docs/operations.md) |
| Use Claude Code or Codex with this repository | [Working with an AI agent](docs/agents.md) |
| Set up my own Strategy project from scratch | [Set up your own Strategy instance](docs/own-instance.md) |
| Connect Strategy Cloud to the warehouse | [Secure Data Service setup](docs/sds-setup.md) |
| Fix an error message | [Troubleshooting](docs/troubleshooting.md) |
| Change the code, run tests and submit work | [Development guide](docs/development.md) |
| Add a validation profile | [How-to](docs/how-to/add-a-validation-profile.md) |
| See which measures, charts and dashboard features are supported | [Supported so far](docs/supported.md) |
| Support a new Tableau calculation | [How-to](docs/how-to/support-a-new-calculation.md) |
| Write or fix a test | [How-to](docs/how-to/write-a-test.md) |
| See how the code is organized | [Architecture](docs/architecture.md) |
| Follow one run through the code | [Code walkthrough](docs/code-walkthrough.md) |
| Understand why it was built this way | [Design decisions](docs/decisions.md) |
| Add a chart type | [How-to](docs/how-to/add-a-chart-type.md) |
| Add a stage or a `./migrate` command | [How-to](docs/how-to/add-a-stage-or-command.md) |
| Know what is missing and what comes next | [Gaps and next steps](docs/roadmap.md) |
| Contribute a change | [Contributing](CONTRIBUTING.md) |

## What is in this repository

| Path | Contents |
| --- | --- |
| `tab2strategy/` | The application. [Architecture](docs/architecture.md) explains its four layers. |
| `tests/` | Offline automated tests, plus `fixtures/` with sanitized Strategy responses ([provenance](tests/fixtures/STRATEGY_RESPONSE_PROVENANCE.md)). |
| `examples/` | Synthetic workbooks, a genuine Tableau export and a validation profile for the tutorial. [examples/README](examples/README.md) |
| `config/` | Inventory settings and the synthetic pilot catalog. [config/README](config/README.md) |
| `warehouse/` | PostgreSQL schema and demo data, loaded when the warehouse first starts. [warehouse/README](warehouse/README.md) |
| `tools/` | Operator scripts for SDS and Strategy checks. [tools/README](tools/README.md) |
| `docs/` | The guides listed above. |
| [AGENTS.md](AGENTS.md) | Short notes for AI coding assistants; points to the [migration policy](docs/migration-policy.md). |
| `init`, `migrate`, `dev` | Launchers: `./init` sets everything up, `./migrate` runs migrations, `./dev` runs developer tasks. |
| `docker-compose*.yml`, `Dockerfile` | The local warehouse and optional SDS and Tableau Server containers. |
| `inputs/`, `outputs/`, `secrets/` | Your local workbooks, run records, logs and vendor files. Git ignores their contents, so every clone starts empty and builds its own; a test fails if any of them is committed. |

Settings and passwords live in `.env`. `./init` creates it and `./dev env` changes it step by step. Git never stores `.env`.

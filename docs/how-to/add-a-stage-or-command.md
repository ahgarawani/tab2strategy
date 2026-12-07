# How to add a stage or a command

Two common extensions:

- **A stage**: a new step in a run, such as checking dashboard permissions after `dashboard-check`. Stages run as separate processes and are recorded in the run journal.
- **A command**: a new `./migrate` subcommand, such as a report. Commands run in the console process.

Read first: [Code walkthrough](../code-walkthrough.md), part 2.

## Add a stage

```mermaid
flowchart LR
    S["1. STAGES<br/>pipeline.py"] --> O["2. Stage order<br/>MigrationPipeline.plan"]
    O --> C["3. Command line<br/>stage_plans.stage_commands"]
    C --> E["4. Entry module<br/>interfaces/commands/name.py"]
    E --> W["5. Worker<br/>adapters/workers/name.py"]
```

### 1. Describe it

Add the stage to `STAGES` at the top of [`application/pipeline.py`](../../stc_migration/application/pipeline.py): a short key, the title `status` shows, and a one-line description. Say whether it writes to Strategy.

```python
"permission-check": (
    "Check permissions",
    "Read the saved dashboard's access list and compare it with the source; read-only.",
),
```

### 2. Put it in the order

In `MigrationPipeline.plan()` (same file), the route decides the list of stage keys, for example `["extract", "model", "model-check", "dashboard", "visual", "dashboard-check"]`. Add your key where it belongs. Existing runs keep the stages they were planned with.

### 3. Give it a command line

In [`adapters/execution/stage_plans.py`](../../stc_migration/adapters/execution/stage_plans.py), `stage_commands()` returns one command per stage key. Add yours with `worker_command("permission_check", "--dashboard", target)`. Pass paths inside the run folder; never secrets.

### 4. Add the entry module

Create `stc_migration/interfaces/commands/permission_check.py`. Keep it thin: read options with `argparse`, then call the worker. Copy [`deploy_mosaic.py`](../../stc_migration/interfaces/commands/deploy_mosaic.py) as a pattern.

### 5. Write the worker

Create `stc_migration/adapters/workers/permission_check.py` with the real work:

- Read settings with `worker_settings()` from [`adapters/strategy/settings.py`](../../stc_migration/adapters/strategy/settings.py).
- Write results as JSON into the run folder, for example `dashboard/permissions.json`.
- If the stage changes anything in Strategy, record each call before making it, as `Deployment` in [`deploy.py`](../../stc_migration/adapters/strategy/deploy.py) does ([decision 5](../decisions.md#5-journal-before-every-outside-change)).
- Exit with 0 on success and non-zero on failure. Print a clear reason: it lands in the stage log.

Put any rule that does not need Strategy, such as "which permissions must match", in `domain/` so it can be tested offline.

### 6. Test and document

- Test the rule in `domain/` offline, and the worker with recorded responses ([Write a test](write-a-test.md)).
- Add the stage to the stage table in [Concepts](../concepts.md#stages-and-their-keys).
- `./dev check`, then a real run in a development project.

## Add a command

### 1. Define it

In [`interfaces/control_cli.py`](../../stc_migration/interfaces/control_cli.py), `build_parser()`, add a subparser with a `help` text and its options:

```python
report = sub.add_parser("report", help="Summarize all runs as a table")
report.add_argument("--state", help="Only runs in this state")
```

### 2. Give it a place in the terminal screen

Every command must appear in the terminal UI, and a test checks it. In [`interfaces/interface_catalog.py`](../../stc_migration/interfaces/interface_catalog.py):

- `COMMAND_PAGES`: the page it belongs to, for example `"report": "Overview"`.
- `LABELS`: a readable label.
- `EFFECTS`: what it touches. Leave it out only for commands that read local files and nothing else.

### 3. Handle it

In `main()` in `control_cli.py`, add a branch such as `if args.command == "report": ...`. Use `console.say`, `console.table` and `console.emit` so `--json` and `--no-color` keep working. Return 0 on success.

Commands that contact Strategy should run a worker (see "Add a stage" above) rather than call the SDK in the console process, and must say so in `EFFECTS`.

### 4. Test and document

- Add a test that calls `main(["report"], root=...)` on a temporary folder. [`tests/test_terminal_menu.py`](../../tests/test_terminal_menu.py) already checks the menu entry.
- Add the command to the safe/live table in the [README](../../README.md#safe-and-live-commands) and, if operators use it, to the [operator guide](../operations.md).
- Run `./dev check`.

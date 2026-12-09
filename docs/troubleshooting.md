# Troubleshooting

Find the message you see, then follow the fix. Messages from the tool start with `Stopped:`. For a failed stage, `./migrate inspect <run> logs --stage <stage> --tail 80` shows the detail.

## Setup

### `running scripts is disabled on this system` (bootstrap\windows.ps1)

Windows blocks PowerShell scripts by default. Lift the policy for that one run: `powershell -ExecutionPolicy Bypass -File bootstrap\windows.ps1`.

### The bootstrap script stops after installing WSL or Docker Desktop

That is expected: both need a restart or a first start before the next step can work. Restart Windows if asked, open Ubuntu once from the Start menu to create your Linux user, open Docker Desktop and turn on WSL integration for your Ubuntu, then run the script again. It carries on where it stopped.

### `Python environment missing. Run ./init first.` or `No Python environment yet.`

`.venv/` doesn't exist yet. `./migrate` prints the first message and `./dev` the second. Run `./init`.

### `Could not create .venv` or `ensurepip is not available`

Python lacks the venv module. On Ubuntu run `sudo apt install -y python3-venv`; on macOS `brew install python@3.12`. Then run `./init` again.

### `./dev: Permission denied`, `/bin/sh^M: bad interpreter` or `$'\r': command not found`

The files were checked out with Windows line endings, or on the Windows drive. Clone the project again inside Ubuntu's file system, for example `~/projects`, not under `/mnt/c`. Use git from the Ubuntu terminal. See [setup step 4](setup-windows.md#4-get-the-code).

### Docker permission denied

You see `permission denied while trying to connect to the Docker daemon socket`, or `./init` reports `Docker is installed but not reachable`.

- With Docker Desktop: check **Settings → Resources → WSL integration** is on for your Ubuntu, then close and reopen the Ubuntu terminal.
- With Docker installed inside Ubuntu: run `sudo usermod -aG docker $USER`, then close and reopen the terminal.
- Make sure Docker Desktop is running: its whale icon shows in the Windows taskbar.

Then run `./init` again.

### `Copy .env.example to .env and set a strong PGADMIN_PASSWORD`

Docker found no `PGADMIN_PASSWORD` value: `.env` is missing or the line is empty. Run `./dev env`, which creates `.env` and generates the passwords.

### `Complete the warehouse settings first: ./dev env`

`./dev warehouse` refuses to start while a warehouse setting is missing or still a `REPLACE_WITH_…` placeholder. On first start, the warehouse stores the admin password inside its data volume, so starting with a placeholder would make it the real password. Run `./dev env`, which generates the missing passwords, then run `./dev warehouse` again.

### `Set a strong …_PASSWORD in .env before provisioning`

Provisioning found a reader password that is still a placeholder. Run `./dev env` to generate it, then run `./dev warehouse` again.

### A warehouse with the Docker project name … already exists

`./dev warehouse` found a warehouse started by another copy of the project on this machine, with other passwords. Starting this copy's warehouse would take it over and reset its passwords, so it stopped. Choose one:

- Use that warehouse: copy its warehouse settings into this copy's `.env` with `./dev env --review`, then run `./init --no-warehouse`.
- Give this copy its own warehouse: set `WAREHOUSE_DOCKER_PROJECT` to a new name and `PGHOST_PORT` to a free port with `./dev env --review`, then run `./dev warehouse`.

See [Two copies on one machine](setup-windows.md#two-copies-on-one-machine).

### Login failures after changing passwords in `.env`

The warehouse keeps the admin password it was **first** started with. Editing `PGADMIN_PASSWORD` later doesn't change it. Reader passwords are different: provisioning resets them every time. If the warehouse holds nothing you need, reset it:

```bash
docker compose down -v      # deletes the warehouse data volume
./dev warehouse             # recreates it with the passwords now in .env
```

### `Could not sign in to the warehouse` (from `./init`, step 5)

`./init` signs in as the tool's read-only user to read the example data.

- `password authentication failed`: the warehouse was first started with other passwords. See [Login failures after changing passwords](#login-failures-after-changing-passwords-in-env).
- `Connection refused`: the warehouse isn't running. Start Docker Desktop, then run `./init` again.

### The example table `migration_contract.nyc311_100` does not exist

The warehouse loads demo data only the first time it starts with an empty volume. If yours was created before the example was added, load it once, then provision again so the read-only users can see it:

```bash
docker compose exec -T warehouse psql -U poc_owner -d tab2strategy < warehouse/03_example_requests.sql
docker compose --profile provision run --rm provision
```

The seed is safe to rerun. It only fills an empty table.

### Port `54329` already in use

Another program uses the warehouse port. Set a free port in `.env` (`PGHOST_PORT=54330`) and start the warehouse again. Workbooks that connect to port `54329` must then be edited in Tableau.

## Planning

### `Dashboard metric has no verified aggregate rule`

The chart uses a calculation the tool doesn't convert. This is the tool refusing to guess. `./migrate inspect <run> exceptions` lists the calculation and the reason. Either simplify the source, or add a rule: see [Support a new calculation](how-to/support-a-new-calculation.md).

### `The Mosaic route currently supports one unfiltered native bar`

The default route takes a dashboard with exactly one unfiltered horizontal bar. Pick another dashboard with `--dashboard`, or check other routes with `./migrate assess --source <file>`.

### `Run '…' already exists. Use resume, or select a new --name …`

Every run name is used once. To plan again, pick a new `--name`, or delete the old folder in `outputs/runs/` if you don't need it. Use `resume` only to continue a live run that stopped part way.

### `This source plan was rejected …`

A rejected plan can't be reused. Fix the cause, then plan again with a **new** `--name`.

### `Run names use 1–64 letters, digits, underscores or hyphens.`

Choose a name like `requests-2`, without spaces or dots.

### `Choose --dashboard from: …`

The workbook has several dashboards. Add `--dashboard "<name>"` using one of the listed names.

### Errors about the Tableau export or validation profile

`Tableau export not found`, `Expected a two-column Tableau crosstab`, `Tableau crosstab header differs from profile`, `Provide genuine Tableau export references` and similar messages are explained in [Add a validation profile → Common errors](how-to/add-a-validation-profile.md#common-errors).

### `Configured Strategy inventory snapshot is missing or incomplete; refresh it first.`

`config/migration_inventory.json` has a `strategy_snapshot` line naming a file that doesn't exist in your workspace, or the saved snapshot is damaged. Refresh the inventory against Strategy, or remove the `strategy_snapshot` line to work offline. Without the line, `sync` reads `outputs/control/strategy-live-inventory.json` when a live refresh has saved one.

## Running against Strategy

### `Failed to resolve …cloud.strategy.com` or another `ConnectionError`

The machine can't reach Strategy. The message appears in `./migrate doctor --live`, in a stage log, or from a script in `tools/`. Check `STRATEGY_LIBRARY_URL` in `.env`, your network or VPN, and run `./migrate doctor --live`.

### `Chromium is missing for this user` or `Could not start Chromium`

Live chart authoring drives a browser, and each Linux account has its own browser cache, even when several share one `.venv`. Run `./migrate doctor --live` from the account that opens the TUI. If the Chromium check fails, install the browser under that account: `.venv/bin/python -m playwright install chromium`.

### A stage failed

1. `./migrate status <run>` names the failed stage.
2. `./migrate inspect <run> logs --stage <stage> --tail 80` shows its output.
3. Before resuming, check whether the stage already created anything. `./migrate inspect <run> model` and `./migrate inspect <run> dashboard` show saved IDs.
4. `./migrate resume <run>` continues without repeating completed creates.

The [operator guide](operations.md#diagnose-resume-or-revise) covers recovery in more depth.

### `source changed`

The workbook or a reference file changed after planning. The run refuses to deploy changed inputs. Plan again under a new name.

### A zoned run stopped after creating its dashboard

Resume its saved plan rather than planning again: in the TUI, **F2 → Execute native dashboard plan** with the run name from the stopped operation, or `./migrate run-zoned <run>`. It continues on the dashboard already created.

## Tests

### Tests are skipped

Skipped tests need optional parts. The number skipped varies with what is installed. The [development guide](development.md#tests) lists how to include them. Skips are normal for offline work.

### `ModuleNotFoundError: No module named 'tab2strategy'`

Python isn't running from the repository folder. Use `./migrate` and `./dev`, which set this up, or start Python from the repository folder. If `.venv` is missing, run `./init`. In VS Code, select the `.venv` interpreter: open the command palette, run **Python: Select Interpreter** and choose `.venv/bin/python`.

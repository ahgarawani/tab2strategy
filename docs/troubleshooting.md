# Troubleshooting

Find the message you see, then follow the fix. Messages from the tool start with `Stopped:`. For a failed stage, `./migrate inspect <run> logs --stage <stage> --tail 80` shows the detail.

## Setup

### `Python environment missing. Run ./dev setup first.`

`.venv/` doesn't exist yet. Run `./dev setup`.

### `Could not create .venv` or `ensurepip is not available`

Ubuntu lacks the venv module. Run `sudo apt install -y python3-venv`, then `./dev setup` again.

### `./dev: Permission denied`, `/bin/sh^M: bad interpreter` or `$'\r': command not found`

The files were checked out with Windows line endings, or on the Windows drive. Clone the project again inside Ubuntu's file system, for example `~/projects`, not under `/mnt/c`. Use git from the Ubuntu terminal. See [setup step 4](setup-windows.md#4-get-the-code).

### Docker permission denied

You see `permission denied while trying to connect to the Docker daemon socket`.

- With Docker Desktop: check **Settings → Resources → WSL integration** is on for your Ubuntu, then close and reopen the Ubuntu terminal.
- With Docker installed inside Ubuntu: run `sudo usermod -aG docker $USER`, then close and reopen the terminal.

### `Copy .env.example to .env and set a strong PGADMIN_PASSWORD`

`.env` is missing or still has placeholders. Run `./dev setup` to create it, then replace every `REPLACE_WITH_…` value.

### `Set a strong …_PASSWORD in .env before provisioning`

The same cause, during `./dev warehouse`: one of the reader passwords is still a placeholder.

### The example table `migration_contract.nyc311_100` does not exist

The warehouse loads demo data only the first time it starts with an empty volume. If yours was created before the example was added, load it once, then provision again so the read-only users can see it:

```bash
docker compose exec -T warehouse psql -U poc_owner -d stc_poc < warehouse/03_example_requests.sql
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

### `This source plan was rejected …`

A rejected plan can't be reused. Fix the cause, then plan again with a **new** `--name`.

### `Run names use 1–64 letters, digits, underscores or hyphens.`

Choose a name like `requests-2`, without spaces or dots.

### `Choose --dashboard from: …`

The workbook has several dashboards. Add `--dashboard "<name>"` using one of the listed names.

### Errors about the Tableau export or validation profile

`Tableau export not found`, `Expected a two-column Tableau crosstab`, `Tableau crosstab header differs from profile`, `Provide genuine Tableau export references` and similar messages are explained in [Add a validation profile → Common errors](how-to/add-a-validation-profile.md#common-errors).

### `Configured Strategy inventory snapshot is missing or incomplete; refresh it first.`

`config/migration_inventory.json` names a `strategy_snapshot` file that doesn't exist in your workspace. A live inventory refresh adds this line. Either refresh the inventory against Strategy, or remove the `strategy_snapshot` line to work offline.

## Running against Strategy

### `Failed to resolve …cloud.strategy.com` or `SDK discovery failed (ConnectionError)`

The machine can't reach Strategy. Check `STRATEGY_LIBRARY_URL` in `.env`, your network or VPN, and run `./migrate doctor --live`.

### A stage failed

1. `./migrate status <run>` names the failed stage.
2. `./migrate inspect <run> logs --stage <stage> --tail 80` shows its output.
3. Before resuming, check whether the stage already created anything. `./migrate inspect <run> model` and `./migrate inspect <run> dashboard` show saved IDs.
4. `./migrate resume <run>` continues without repeating completed creates.

The [operator guide](operations.md#diagnose-resume-or-revise) covers recovery in more depth.

### `source changed`

The workbook or a reference file changed after planning. The run refuses to deploy changed inputs. Plan again under a new name.

## Tests

### Tests are skipped

Skipped tests need optional parts. The [development guide](development.md#tests) lists how to include them. Skips are normal for offline work.

### `ModuleNotFoundError: No module named 'stc_migration'`

The project isn't installed into `.venv`. Run `./dev setup`. In VS Code, select the `.venv` interpreter: open the command palette, run **Python: Select Interpreter** and choose `.venv/bin/python`.

# Development guide

This guide is for teammates who will test, extend and maintain the tool. You don't need a software-engineering background: SQL, some Python and the [setup](setup-windows.md) are enough. Each section says where to look and what to run.

## How the code is organized

The application lives in `stc_migration/`, in four layers. Think of them as rings: inner rings never reach outward.

```
interfaces/    what you type: the ./migrate commands, the terminal screens, worker entry points
application/   the workflow: stage order, run states, recovery, reconciliation steps
domain/        the business rules: calculation grammar, conversion rules, comparisons (no I/O at all)
adapters/      the connectors: Tableau files, Strategy, PostgreSQL, the run folders on disk
```

In BI terms:

- **domain** is like a semantic-layer definition. It says what a correct conversion or comparison *is*, without touching any system.
- **application** is like a pipeline orchestrator. It decides what runs in what order and records outcomes.
- **adapters** are the connectors. Each subfolder is named after the system it talks to.
- **interfaces** is the front end.

`bootstrap.py` plugs the adapters into the workflow. `tests/test_architecture.py` enforces the rule that domain and application never import adapters, vendor libraries or database drivers. Keeping rules separate from connections is what lets most tests run offline in seconds.

[Architecture](architecture.md) has the full design, the routes and the files each run keeps.

## Where to change what

New to the code? Read the [code walkthrough](code-walkthrough.md) first: it follows one run through these files.

| You want to change… | Look in |
| --- | --- |
| Which Tableau calculations are converted, and how | [`domain/formulas.py`](../stc_migration/domain/formulas.py) (grammar), [`domain/workbook.py`](../stc_migration/domain/workbook.py) (`compile_workbook`). Then follow [Support a new calculation](how-to/support-a-new-calculation.md). |
| How the Mosaic model, attributes and metrics are planned or deployed | [`adapters/strategy/deploy.py`](../stc_migration/adapters/strategy/deploy.py) (`plan_model`, `Deployment`) |
| Which charts and dashboard metrics are accepted | [`domain/metric_rules.py`](../stc_migration/domain/metric_rules.py) (metrics), [`adapters/translation/dashboard_translation.py`](../stc_migration/adapters/translation/dashboard_translation.py), [`adapters/execution/stage_plans.py`](../stc_migration/adapters/execution/stage_plans.py) (`preview_dashboard`) |
| How workbook XML is read | [`adapters/tableau/workbook_xml.py`](../stc_migration/adapters/tableau/workbook_xml.py) |
| Stage order, run states, reference pinning | [`application/pipeline.py`](../stc_migration/application/pipeline.py) |
| How numbers are compared (keys, tolerances, NULLs) | [`domain/reconciliation.py`](../stc_migration/domain/reconciliation.py), [`application/reconciliation.py`](../stc_migration/application/reconciliation.py), [`application/reconcile_mosaic.py`](../stc_migration/application/reconcile_mosaic.py), [`application/reconcile_dashboard.py`](../stc_migration/application/reconcile_dashboard.py) |
| What a stage actually does in Strategy | `adapters/workers/<stage worker>.py` |
| Strategy sign-in, REST calls, queries | [`adapters/strategy/sdk.py`](../stc_migration/adapters/strategy/sdk.py), `model.py`, `query.py`, `dashboard.py` |
| Chart authoring in the Library editor | [`adapters/strategy/library_ui.py`](../stc_migration/adapters/strategy/library_ui.py) |
| Settings read from `.env` | [`adapters/environment/settings_file.py`](../stc_migration/adapters/environment/settings_file.py) lists every setting with its explanation. After adding one, regenerate the template: `./dev env --print-example > .env.example` (a test checks they match). |
| Command names, options and help text | [`interfaces/control_cli.py`](../stc_migration/interfaces/control_cli.py), [`interfaces/interface_catalog.py`](../stc_migration/interfaces/interface_catalog.py) |
| Terminal screens, glossary entries | [`interfaces/terminal_workspace.py`](../stc_migration/interfaces/terminal_workspace.py), [`interfaces/glossary.py`](../stc_migration/interfaces/glossary.py) |
| Warehouse tables and demo data | `warehouse/*.sql` (see [warehouse/README](../warehouse/README.md)) |
| A new chart type | [Add a chart type](how-to/add-a-chart-type.md) |
| A new stage or `./migrate` command | [Add a stage or a command](how-to/add-a-stage-or-command.md) |

To trace a command, start at its `add_parser` line in [`interfaces/control_cli.py`](../stc_migration/interfaces/control_cli.py) and follow the function it calls.

## Day-to-day workflow

### 1. Start from an up-to-date branch

```bash
git switch main
git pull
git switch -c my-change            # one branch per piece of work
```

### 2. Make the change and test as you go

```bash
./dev test tests/test_examples.py           # one test file
./dev test -k count                         # tests whose name contains "count"
./dev test                                  # everything
```

In VS Code, the **Testing** panel (flask icon) runs and debugs single tests. Set a breakpoint by clicking left of a line number, then choose **Debug Test**.

To see the change in the tool itself, plan the examples again:

```bash
./migrate plan --source examples/requests/requests.twb --name try-1 \
  --validation examples/requests/validation.json
```

Run names must be new each time, so use `try-2`, `try-3` and so on. Delete old ones from `outputs/runs/`.

### 3. Check before committing

```bash
./dev format      # tidy layout automatically (also happens on save in VS Code)
./dev check       # style check + full test suite; must pass
git status        # review what changed
git diff          # read your own diff
```

Never commit `.env`, anything under `secrets/`, `inputs/` or `outputs/`, or real STC data. Git ignores them by default; don't force them in.

### 4. Commit and share

```bash
git add <the files you changed>
git commit -m "Support COUNTD on text columns in the semantic rules"
git push -u origin my-change
```

Then open a pull request. In its description, say:

- what behaviour changed for an operator;
- which layer you changed;
- which commands and tests you ran;
- which live Strategy checks are still outstanding.

## Tests

`./dev test` runs the offline suite in seconds. It needs no warehouse, Strategy or Tableau. Some tests skip themselves when an optional part is missing:

| Skipped because… | To include them |
| --- | --- |
| Strategy SDK not installed (also reported as a missing "DataFrame dependency") | `./dev setup --live` |
| Image comparison library not installed | `./dev setup --live` |
| Local PostgreSQL contract not requested | start the warehouse, then `RUN_POSTGRES_CONTRACT=1 ./dev test` |

Test files by area:

| Area | Files |
| --- | --- |
| Shipped examples behave as the tutorial says | `test_examples.py` |
| Workbook extraction and conversion rules | `test_migration.py`, `test_extraction_fidelity.py`, `test_contracts.py` |
| Run lifecycle, CLI and recovery | `test_control_cli.py`, `test_pipeline_debug.py`, `test_workbook_run.py` |
| Reconciliation | `test_reconciliation_use_cases.py` |
| Strategy adapters, against saved real responses | `test_strategy_*.py`, `test_visual_validation.py` |
| Layer rules | `test_architecture.py` |

[Write a test](how-to/write-a-test.md) shows how to add one.

## Rules that protect the migration

These come from the [migration policy](migration-policy.md). Reviews check them.

- **Never guess.** If a rule does not match exactly, the item goes to review with a reason. A "probably right" conversion is a defect.
- **Preserve meaning.** Aggregation, NULL handling, filters and grain must stay the same. When you change a rule, add a test whose inputs give different answers under the old and new behaviour.
- **Bind to the exact source.** Metrics are created only in an existing Mosaic model whose datasource ID and complete set of `schema.table` names match. Missing or ambiguous matches go to review. Adding a table to a model is a separate, explicit operator action.
- **Prove against real Strategy.** Offline tests prove the rules. A new pattern is supported only after a live run saves it, reopens it and reconciles its values. Record that evidence in the pull request.
- **Keep execution deterministic.** AI may help *design* a new chart recipe. The tool must then replay it as fixed, versioned steps, with no AI at runtime.
- **Keep secrets out.** Test fixtures from Strategy must be sanitized. Note their origin, as in `tests/fixtures/STRATEGY_RESPONSE_PROVENANCE.md`.

## Useful commands

| Command | Use |
| --- | --- |
| `./dev help` | List developer commands |
| `./migrate --help`, `./migrate <command> --help` | Command reference |
| `./migrate --json status <run>` | Machine-readable output for scripts |
| `./migrate debug <run> checkpoint` / `replay --stage model` | Save the context and replay saved evidence offline. `step` and `continue` run real stages and can write to Strategy. |
| `./migrate inspect <run> logs --stage <stage> --tail 80` | Read a stage's log |
| `git log --oneline -20` | Recent history |
| `git blame <file>` | Who changed each line. `./dev setup` configures git to skip the one-off bulk formatting commit. |

## Further reading

- [Design decisions](decisions.md): why the tool is built this way.
- [Gaps and next steps](roadmap.md): what is missing and the recommended order of work.
- [Architecture](architecture.md): layers, routes and run files in detail.

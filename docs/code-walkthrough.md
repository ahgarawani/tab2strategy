# Code walkthrough: one run, step by step

This page follows the tutorial's example through the code, so you can see which functions do the work and in what order. Open the linked files next to it. It assumes you have read [Concepts](concepts.md) and skimmed [Architecture](architecture.md).

The example is:

```bash
./migrate plan --source examples/requests/requests.twb --name requests-tutorial \
  --validation examples/requests/validation.json
./migrate run requests-tutorial          # live: writes to Strategy
```

## The whole journey at a glance

```mermaid
sequenceDiagram
    actor You
    participant CLI as control_cli.py<br/>(interfaces)
    participant P as MigrationPipeline<br/>(application)
    participant X as Tableau reader +<br/>semantic compiler (adapters)
    participant R as Rules<br/>(domain)
    participant W as Stage worker<br/>(separate process)
    participant S as Strategy
    participant DB as Warehouse

    You->>CLI: ./migrate plan ...
    CLI->>P: plan(source, name, validation)
    P->>X: extract(workbook copy)
    X->>R: normalize(), compile_workbook()
    R-->>X: IR, mappings, report
    X-->>P: extraction/*.json
    P->>P: preview_dashboard(), attach_profile(), pin digests
    P-->>You: state "ready"

    You->>CLI: ./migrate run requests-tutorial
    CLI->>P: run(name)
    P->>P: verify_inputs() under the run lock
    loop each pending stage
        P->>P: journal "running"
        P->>W: run_process(python -m ...commands.<worker>)
        W->>S: REST / SDK / Library editor
        W->>DB: reference SQL (check stages)
        W-->>P: exit code + files in the run folder
        P->>P: journal "succeeded" or "failed"
    end
    P-->>You: state "succeeded"
```

## Part 1: `plan` (offline)

### 1. The command line

[`interfaces/control_cli.py`](../stc_migration/interfaces/control_cli.py), `main()`:

- `build_parser()` defines every `./migrate` command and option. The same definition drives the terminal screens ([`interface_catalog.py`](../stc_migration/interfaces/interface_catalog.py)).
- `main()` creates `Pipeline(root, console)` and, for `plan`, calls `pipeline.plan(...)`, then shows the result with `run_view()`.

`Pipeline` comes from [`bootstrap.py`](../stc_migration/bootstrap.py). It is `MigrationPipeline` with the real adapters plugged in: read this short file once, because it is the map of which adapter does which job.

### 2. Creating the run

[`application/pipeline.py`](../stc_migration/application/pipeline.py), `MigrationPipeline.plan()`:

1. Creates `outputs/runs/requests-tutorial/` under a lock (`store.locked`), so two commands cannot change the run at once.
2. Copies the workbook into `source/` and records its digest in `run.json`.
3. Calls `ports.extract(...)`, which is the semantic compiler (next step).

### 3. Reading the workbook (extraction)

[`adapters/translation/semantic_compiler.py`](../stc_migration/adapters/translation/semantic_compiler.py), `run()` chains three functions:

| Function | File | What it does |
| --- | --- | --- |
| `parse_workbook(path)` | [`adapters/tableau/workbook_xml.py`](../stc_migration/adapters/tableau/workbook_xml.py) | Safely reads the `.twb` XML (or the `.twb` inside a `.twbx`) into a plain dictionary: data sources, columns, calculations, worksheets, dashboards. Rejects unsafe XML and never keeps credentials. |
| `normalize(inventory)` | [`domain/workbook.py`](../stc_migration/domain/workbook.py) | Turns that dictionary into typed `Workbook`, `Source` and `Field` objects: the **intermediate representation (IR)**. Each field gets a stable ID from `stable_id()`. |
| `compile_workbook(workbook, target_source, ...)` | [`domain/workbook.py`](../stc_migration/domain/workbook.py) | Applies the conversion rules (grammar in [`domain/formulas.py`](../stc_migration/domain/formulas.py)). Each calculation becomes a candidate metric with a named rule, such as `direct_aggregate_v1`, or an exception with a reason. |

The results land in `extraction/`: `workbook_ir.json`, `object_mappings.json`, `migration_report.json`, `exceptions.json` and a candidate Ossie model. `./migrate inspect requests-tutorial ir` shows them.

### 4. Choosing the dashboard and previewing the route

Still in `plan()`:

- `ports.preview_dashboard(...)` is [`adapters/execution/stage_plans.py`](../stc_migration/adapters/execution/stage_plans.py), `preview_dashboard()`. For the `mosaic` route it calls `plan_visual_dashboard()` ([`dashboard_translation.py`](../stc_migration/adapters/translation/dashboard_translation.py)) for the chart, and `plan_model()` ([`adapters/strategy/deploy.py`](../stc_migration/adapters/strategy/deploy.py)) for the metrics. It refuses anything other than one unfiltered horizontal bar with a qualified metric. Target IDs are still zeros: this is a preview.
- The previews are written to `planning/model-plan.json` and `planning/visual-plan.json`.

### 5. Pinning the references

- `attach_profile()` reads `validation.json`, copies the reference SQL and the Tableau export into the run and records their digests. A profile without a Tableau export is refused ([why](decisions.md#2-prove-the-numbers-three-ways-with-a-genuine-tableau-export)).
- `verify_inputs()` checks every digest.
- `spec.json` freezes the route, dashboard, worksheet and pinned files. `run.json` lists the stages with `extract` already `succeeded` and the rest `pending`, and the state becomes `ready`.

If any step raises an error, the `except` branch at the end of `plan()` keeps the folder and records `needs_review` with the reason.

## Part 2: `run` (live)

### 6. The stage loop

`MigrationPipeline.run()` in [`pipeline.py`](../stc_migration/application/pipeline.py):

1. Takes the run lock and reloads `run.json`, because another command may have finished first.
2. Calls `verify_inputs()` again: a changed input stops the run.
3. Gets one command per stage from `commands()`, which is [`stage_commands()`](../stc_migration/adapters/execution/stage_plans.py). For the `mosaic` route:

| Stage key | Worker module (`stc_migration/interfaces/commands/…`) | Does the work in |
| --- | --- | --- |
| `model` | `deploy_mosaic` | [`adapters/workers/deploy_mosaic.py`](../stc_migration/adapters/workers/deploy_mosaic.py): find and verify the existing model |
| `model-check` | `reconcile_mosaic` | [`application/reconcile_mosaic.py`](../stc_migration/application/reconcile_mosaic.py): query the model, compare with SQL and the export |
| `dashboard` | `deploy_mosaic_visual` | [`adapters/workers/deploy_mosaic_visual.py`](../stc_migration/adapters/workers/deploy_mosaic_visual.py): create the dashboard on the model |
| `visual` | `author_visual_dashboard` | [`adapters/workers/author_visual_dashboard.py`](../stc_migration/adapters/workers/author_visual_dashboard.py) and [`strategy/library_ui.py`](../stc_migration/adapters/strategy/library_ui.py): build the chart in the Library editor |
| `dashboard-check` | `reconcile_dashboard` | [`application/reconcile_dashboard.py`](../stc_migration/application/reconcile_dashboard.py): read the saved chart back and compare |

4. For each pending stage it marks the stage `running`, calls `execute()`, which is [`run_process()`](../stc_migration/adapters/execution/process.py), and records `succeeded` or `failed` from the exit code. A failure stops the loop.

### 7. Inside a worker

Each module in `interfaces/commands/` is a thin entry point: it reads command-line options and calls a function in `adapters/workers/` or `application/`. A worker:

- reads settings from `.env` through [`adapters/strategy/settings.py`](../stc_migration/adapters/strategy/settings.py);
- signs in with [`adapters/strategy/sdk.py`](../stc_migration/adapters/strategy/sdk.py);
- records each outside call in its journal before making it ([`Deployment`](../stc_migration/adapters/strategy/deploy.py) in `deploy.py`; [why](decisions.md#5-journal-before-every-outside-change));
- writes its results into the run folder (`model/`, `dashboard/`) and exits with 0 on success.

### 8. Comparing the numbers

The check stages call the reconciliation use cases in `application/`. They get query functions from the adapters (Strategy and PostgreSQL), and the comparison rules from [`domain/reconciliation.py`](../stc_migration/domain/reconciliation.py): match rows on the group keys, compare each metric within its tolerance, and treat NULL keys as the profile says. The result is `dashboard/validation/reconciliation.json`, shown by `./migrate inspect requests-tutorial validation`.

## Where to go next

- Change a rule: [Support a new calculation](how-to/support-a-new-calculation.md).
- Add a chart type: [Add a chart type](how-to/add-a-chart-type.md).
- Add a stage or a command: [Add a stage or a command](how-to/add-a-stage-or-command.md).
- Why it is built this way: [Design decisions](decisions.md).

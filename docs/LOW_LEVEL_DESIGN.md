# Tableau-to-Strategy migration application

A migration run answers three questions about one Tableau dashboard. Which fields and calculations does it use? Which Strategy objects can represent them? What evidence shows that the saved target returns the expected values? The application keeps those answers separately so a teammate can inspect the source interpretation, target binding and reconciliation of the same run.

![Migration journey in four phases. Discover the workbook and extract its IR. Plan the binding and pin references. Execute model, reconciliation and dashboard stages. Verify the saved dashboard and review evidence.](images/migration-journey.png)

The graphic follows a supported Mosaic migration. Planning identifies a candidate binding. Execution verifies it against Strategy. The default route reuses a model. Only routes qualified for additive changes create metrics.

## Entry points and dependencies

```mermaid
flowchart LR
    CLI["CLI and terminal UI"] --> B["bootstrap.Pipeline"]
    B --> P["MigrationPipeline"]
    B --> A["Concrete adapters"]
    P --> D["Domain rules"]
    P --> I["MigrationPorts"]
    A -. implement .-> I
    A --> W["Worker command modules"]
    W --> S["Strategy SDK and Library UI"]
    W --> Q["PostgreSQL"]
    A --> F["Run files and inventory"]
```

The checkout launcher, installed `stc-migrate` command and `python -m service` enter the same console. For a named run, the interface constructs a pipeline with a workspace and console. The composition root supplies its external operations. Other console commands, including inventory and standalone workers, can call their adapters directly. [Console](../service/interfaces/control_cli.py) · [Composition root](../service/bootstrap.py)

| Component | Contract and concrete behavior |
| --- | --- |
| Domain | Workbook definitions, scoped field identities, dependency resolution, physical model matching and visual rules operate on values. A field ID hashes the workbook key, kind, source ID and source name. Equal captions in two datasources can identify different fields. [Workbook](../service/domain/workbook.py) · [Model matching](../service/domain/model_bindings.py) |
| Application | `MigrationPipeline` owns plan validation, stage order and run transitions. `MigrationPorts` supplies extraction, planning, credentials, storage and execution. `RunStore` provides JSON reads and writes, hashing, locking and time. `StageExecutor` accepts a command, log path, progress callback, working directory and redactor, and returns an exit code. [Pipeline](../service/application/pipeline.py) · [Port definitions](../service/application/ports.py) |
| Adapters | The Tableau adapter reads workbook XML. Stage planning selects package worker commands. The process adapter starts each child in the chosen workspace and streams redacted output to the stage log. SDK, browser and database adapters own external calls. [Tableau reader](../service/adapters/tableau_xml.py) · [Stage plans](../service/adapters/stage_plans.py) · [Process execution](../service/adapters/process.py) |
| Reconciliation | The model and dashboard use cases accept query functions or a dashboard gateway. The gateway returns query results and a journal that can save evidence and checkpoint target state. The dashboard use case checkpoints results before conditional publication. [Model checks](../service/application/reconcile_mosaic.py) · [Dashboard checks](../service/application/reconcile_dashboard.py) |

## From workbook to executable plan

1. **Select and snapshot.** Planning creates a named folder under a nonblocking lock, copies the TWB or TWBX, and records its digest. Extraction writes the workbook intermediate representation (IR). When several dashboards exist, the operator selects one.
2. **Compile the route.** The planner resolves the selected chart to its worksheet, fields and metrics. For the default Mosaic route it accepts one unfiltered horizontal bar with a qualified metric. It writes semantic and visual previews with target IDs unresolved. A rejected plan keeps its extraction and a review reason.
3. **Pin the references.** A supplied validation profile associates warehouse SQL, group keys, metric aliases, tolerances and Tableau exports. The simple supported route can derive a profile from an export. The run stores snapshots and digests. A plan awaiting references enters `needs_reference`. A plan with accepted references enters `ready`.
4. **Verify the binding.** Workbook-wide assessment follows worksheet datasource references to physical tables and matches the configured Strategy datasource ID and the complete set of schema-qualified tables. A mixed profile must identify an eligible base model. Missing or unverifiable source identity requires review. Schema onboarding is a separate operator action. [Workbook routing](../service/application/workbook_run.py) · [Stage construction](../service/adapters/stage_plans.py)

## Route and stage selection

| Route | Execution after extraction | Selection rule |
| --- | --- | --- |
| Mosaic | `model → model-check → dashboard → visual → dashboard-check` | Verify and reuse the existing model binding. Reconcile grouped results and author the qualified native bar. |
| Mixed | Same stage keys as Mosaic | A whole-dashboard validation profile identifies the base model, existing metric IDs and approved additive changes. The mixed adapter supplies the preview and validation inputs. [Mixed workflow](../service/adapters/mixed_workflow.py) |
| SQL | `dashboard → visual → dashboard-check` | Explicit route selection compiles the dashboard plan against SQL. Model deployment and model reconciliation are omitted. |
| Workbook | Assess each dashboard and create named child runs for eligible profiles | One workbook journal links per-dashboard outcomes, including unresolved inputs and reviews. [Workbook workflow](../service/application/workbook_run.py) |
| Zoned | Dedicated plan and run under `outputs/zoned_runs/` | Compile supported dashboard zones and template requirements, create the verified dashboard, then invoke the route-specific authoring and validation workers. [Zoned workflow](../service/application/zoned_workflow.py) |

During visual authoring the worker records the adapter revision, input plan hash, target IDs, ordered operations and verification references in a versioned recipe. Reopening the saved object checks what persisted. Query reconciliation checks the values against the references. Acceptance of layout, interaction and security coverage requires its own evidence. AI-assisted qualification takes place outside migration execution. [Recipe writer](../service/adapters/workers/author_visual_dashboard.py) · [Qualification scope](OPERATIONS.md#execute-and-reconcile)

## Persistence and recovery

The application and its supporting tools write into `outputs/` under the operator workspace. Directories appear as their workflows run.

| Workspace path | Contents and use |
| --- | --- |
| `outputs/runs/<name>/` | One named dashboard migration. Inspect its stage journal, pinned inputs and target evidence using the artifact table below. |
| `outputs/workbook_runs/<name>/result.json` | Workbook-wide result linking dashboard outcomes and eligible child runs. |
| `outputs/zoned_runs/<name>/` | Plans, execution state and logs for the zoned-dashboard workflow. |
| `outputs/control/state.sqlite` | Estate inventory, findings, operator decisions and events. |
| `outputs/cleanup/retirement_results.json` | Ledger used to detect previously retired target IDs when loading or resuming a run. |

Qualification experiments and local exercises may add their own folders here. Preserve the workspace when transferring responsibility for an active migration. Deleting local records can remove the information needed for recovery while the saved Strategy objects continue to exist.

| Artifact | Question it answers |
| --- | --- |
| `source/`, `spec.json` | Which workbook revision, dashboard, route and validation inputs were selected? |
| `extraction/workbook_ir.json`, `planning/` | Which definitions were extracted and which target operations did the offline preview propose? |
| `run.json`, `logs/<stage>.log` | Which stage ran, what did it return, and where did it stop? |
| `model/deployment.json`, `dashboard/dashboard.json` | Which target IDs and adapter checkpoints belong to this run? |
| `dashboard/visual-recipe.json`, `dashboard/validation/reconciliation.json` | How was the visual authored and what did the saved dashboard return? |

Execution reacquires the run lock, reloads state, verifies the original workbook and pinned snapshots, and checks the retirement ledger before starting a worker. Stage transitions use temporary-file replacement for the JSON journal. A nonzero exit records the diagnostic and stops subsequent stages. A keyboard interrupt marks the active stage interrupted. An external save can succeed before a local checkpoint is written, so recovery uses target IDs, worker journals and saved-object evidence to decide where to resume. The debugger can stop at a stage boundary and inspect or replay it. [Run store](../service/adapters/run_store.py) · [Debugger](OPERATIONS.md#diagnose-resume-or-revise)

Estate inventory lives in a separate SQLite database at `outputs/control/state.sqlite`. Its objects and findings support discovery, while decisions and events retain operator actions. For an individual execution, use the named run’s journal and reconciliation evidence. [Inventory adapter](../service/adapters/migration_control.py)

## Package and checkout boundaries

The wheel contains the `service` package, worker entry modules and pinned Ossie schema with its provenance. An operator workspace owns inputs, configuration and run artifacts. An installed CLI uses the current directory by default. `STC_MIGRATION_WORKSPACE` selects an explicit workspace and is propagated to stage workers. The checkout launcher uses the repository workspace by default. [Package definition](../pyproject.toml) · [Workspace selection](../service/workspace.py)

| Checkout location | Owner and purpose |
| --- | --- |
| `scripts/` | Existing callers of the 16 historical worker filenames. Each launcher delegates to a package command. |
| `tools/qualification/` | Engineers generating benchmark estates, exercising vendor behavior, checking source/target evidence and producing qualification reports. |
| `tools/operations/` | Operators provisioning SDS, inspecting connectivity, exporting dashboards or cleaning up a demo estate. |
| `tools/training/` | Demo maintainers preparing native workbook samples from a local seed. |

To add a visual pattern, start with the source semantics and a representative workbook, define the supported route and review conditions, then qualify the saved target with bindings and reference values. Keep vendor-specific operations in an adapter and preserve the versioned execution recipe. The architecture test checks import direction and guards the runtime boundary around checkout tools. [Architecture tests](../tests/test_architecture.py) · [Operating guide](OPERATIONS.md)

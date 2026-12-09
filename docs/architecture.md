# Architecture

This page is the design reference: how the code is layered, which route runs which stages, and what each run stores. For a gentler start, read [Concepts](concepts.md) and the [development guide](development.md). The reasons behind the design are in [Design decisions](decisions.md), and the [code walkthrough](code-walkthrough.md) follows one run through the functions.

Software terms used below:

| Term | Meaning here |
| --- | --- |
| Port | A description of an outside operation the workflow needs, such as "query the warehouse". It lives in `application/ports.py`. |
| Adapter | The code that actually performs a port's operation against one system, under `adapters/`. |
| Composition root | The one place that picks which adapters to plug in: `bootstrap.py`. |
| Use case | A workflow in `application/`, such as planning a run or reconciling a model. |
| Worker | A stage running as its own Python process, so a crash or hang cannot corrupt the run's records. |
| Journal | The run's record of what each stage did (`run.json` and per-stage files). |
| Checkpoint | A journal entry written right after an outside change, such as a saved object ID, so recovery knows it happened. |
| Lock | A marker that stops two commands from changing the same run at once. |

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

The launcher `./migrate` and `python -m stc_migration` enter the same console. For a named run, the interface constructs a pipeline with a workspace and console. The composition root supplies its external operations. Other console commands, including inventory and standalone workers, can call their adapters directly. [Console](../stc_migration/interfaces/control_cli.py) · [Composition root](../stc_migration/bootstrap.py)

| Component | Contract and concrete behavior |
| --- | --- |
| Domain | Workbook definitions, scoped field identities, dependency resolution, physical model matching and visual rules operate on values. A field ID hashes the workbook key, kind, source ID and source name. Equal captions in two datasources can identify different fields. [Workbook](../stc_migration/domain/workbook.py) · [Model matching](../stc_migration/domain/model_bindings.py) |
| Application | `MigrationPipeline` owns plan validation, stage order and run transitions. `MigrationPorts` supplies extraction, planning, credentials, storage and execution. `RunStore` provides JSON reads and writes, hashing, locking and time. `StageExecutor` accepts a command, log path, progress callback, working directory and redactor, and returns an exit code. [Pipeline](../stc_migration/application/pipeline.py) · [Port definitions](../stc_migration/application/ports.py) |
| Adapters | The Tableau adapter reads workbook XML. Stage planning selects package worker commands. The process adapter starts each child in the chosen workspace and streams redacted output to the stage log. SDK, browser and database adapters own external calls. [Tableau reader](../stc_migration/adapters/tableau/workbook_xml.py) · [Stage plans](../stc_migration/adapters/execution/stage_plans.py) · [Process execution](../stc_migration/adapters/execution/process.py) |
| Reconciliation | The model and dashboard use cases accept query functions or a dashboard gateway. The gateway returns query results and a journal that can save evidence and checkpoint target state. The dashboard use case checkpoints results before conditional publication. [Model checks](../stc_migration/application/reconcile_mosaic.py) · [Dashboard checks](../stc_migration/application/reconcile_dashboard.py) |

## From workbook to executable plan

1. **Select and snapshot.** Planning creates a named folder under a nonblocking lock, copies the TWB or TWBX, and records its digest. Extraction writes the workbook intermediate representation (IR). When several dashboards exist, the operator selects one.
2. **Compile the route.** The planner resolves the selected chart to its worksheet, fields and metrics. For the default Mosaic route it accepts one unfiltered horizontal bar with a qualified metric. It writes semantic and visual previews with target IDs unresolved. A rejected plan keeps its extraction and a review reason.
3. **Pin the references.** A supplied validation profile associates warehouse SQL, group keys, metric aliases, tolerances and Tableau exports. The simple supported route can derive a profile from an export. The run stores snapshots and digests. A plan awaiting references enters `needs_reference`. A plan with accepted references enters `ready`.
4. **Verify the binding.** Workbook-wide assessment follows worksheet datasource references to physical tables and matches the configured Strategy datasource ID and the complete set of schema-qualified tables. A mixed profile must identify an eligible base model. Missing or unverifiable source identity requires review. Schema onboarding is a separate operator action. [Workbook routing](../stc_migration/application/workbook_run.py) · [Stage construction](../stc_migration/adapters/execution/stage_plans.py)

### The workbook IR

`extraction/workbook_ir.json` is the tool's record of the workbook, produced by `normalize()` in [`domain/workbook.py`](../stc_migration/domain/workbook.py):

```mermaid
classDiagram
    class Workbook {
        ir_version
        source_sha256
        source_key
        source_risks
    }
    class Source {
        id
        name
        table
        joins
        custom_sql
    }
    class Field {
        id
        datasource_id
        caption
        role
        datatype
        formula
        dependency_ids
        unresolved_references
    }
    class Worksheet["worksheets (dict)"]
    class Dashboard["dashboards (dict)"]
    class Parameter["parameters (dict)"]
    Workbook "1" --> "*" Source : sources
    Workbook "1" --> "*" Field : fields
    Field "*" ..> "1" Source : datasource_id
    Field "*" ..> "*" Field : dependency_ids
    Workbook "1" --> "*" Worksheet
    Workbook "1" --> "*" Dashboard
    Workbook "1" --> "*" Parameter
```

`Workbook`, `Source` and `Field` are typed classes. A field belongs to one source through `datasource_id`, and a calculation lists the fields it uses in `dependency_ids`. Worksheets, dashboards and parameters are still plain dictionaries. [Gaps and next steps](roadmap.md#the-intermediate-representation-ir) lists what the IR needs before coverage can grow.

## Route and stage selection

| Route | Execution after extraction | Selection rule |
| --- | --- | --- |
| Mosaic | `model → model-check → dashboard → visual → dashboard-check` | Verify and reuse the existing model binding. Reconcile grouped results and author the qualified native bar. |
| Mixed | Same stage keys as Mosaic | A whole-dashboard validation profile identifies the base model, existing metric IDs and approved additive changes. The mixed adapter supplies the preview and validation inputs. [Mixed workflow](../stc_migration/adapters/execution/mixed_workflow.py) |
| SQL | `dashboard → visual → dashboard-check` | Explicit route selection compiles the dashboard plan against SQL. Model deployment and model reconciliation are omitted. |
| Workbook | Assess each dashboard and create named child runs for eligible profiles | One workbook journal links per-dashboard outcomes, including unresolved inputs and reviews. [Workbook workflow](../stc_migration/application/workbook_run.py) |
| Zoned | Dedicated plan and run under `outputs/zoned_runs/` | Compile supported dashboard zones and template requirements, create the verified dashboard, then invoke the route-specific authoring and validation workers. [Zoned workflow](../stc_migration/application/zoned_workflow.py) |

During visual authoring the worker records the adapter revision, input plan hash, target IDs, ordered operations and verification references in a versioned recipe. Reopening the saved object checks what persisted. Query reconciliation checks the values against the references. Acceptance of layout, interaction and security coverage requires its own evidence. AI-assisted qualification takes place outside migration execution. [Recipe writer](../stc_migration/adapters/workers/author_visual_dashboard.py) · [Qualification scope](operations.md#execute-and-reconcile)

## Persistence and recovery

The application and its supporting tools write into `outputs/` under the operator workspace. Directories appear as their workflows run.

| Workspace path | Contents and use |
| --- | --- |
| `outputs/runs/<name>/` | One named dashboard migration. Inspect its stage journal, pinned inputs and target evidence using the artifact table below. |
| `outputs/workbook_runs/<name>/result.json` | Workbook-wide result linking dashboard outcomes and eligible child runs. |
| `outputs/zoned_runs/<name>/` | Plans, execution state and logs for the zoned-dashboard workflow. |
| `outputs/mosaic/<workbook>/<table>/` | Each Mosaic model's plan, deployment journal and reconciliation (`./migrate models`). |
| `outputs/uploads/<workbook>/<table>/` | Each uploaded extract table's plan, dataset ID (`upload.json`) and reconciliation (`./migrate models --serve-mode upload`). |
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

```mermaid
sequenceDiagram
    participant P as MigrationPipeline.run
    participant J as run.json (journal)
    participant X as run_process
    participant W as Worker process
    participant S as Strategy
    P->>P: take lock, reload state, verify pinned digests
    P->>J: stage = running
    P->>X: command for the stage
    X->>W: start python -m ...commands.worker
    W->>W: journal step as pending
    W->>S: REST call / editor action
    S-->>W: result
    W->>W: journal step as done (or outcome_unknown)
    W-->>X: exit code, log lines (redacted)
    X-->>P: exit code
    P->>J: stage = succeeded or failed
```

Execution reacquires the run lock, reloads state, verifies the original workbook and pinned snapshots, and checks the retirement ledger before starting a worker. Stage transitions use temporary-file replacement for the JSON journal. A nonzero exit records the diagnostic and stops subsequent stages. A keyboard interrupt marks the active stage interrupted. An external save can succeed before a local checkpoint is written, so recovery uses target IDs, worker journals and saved-object evidence to decide where to resume. The debugger can stop at a stage boundary and inspect or replay it. [Run store](../stc_migration/adapters/evidence/run_store.py) · [Debugger](operations.md#diagnose-resume-or-revise)

Estate inventory lives in a separate SQLite database at `outputs/control/state.sqlite`. Its objects and findings support discovery, while decisions and events retain operator actions. For an individual execution, use the named run’s journal and reconciliation evidence. [Inventory adapter](../stc_migration/adapters/evidence/inventory.py)

## Code layout

```
stc_migration/
  domain/          rules on plain values; no I/O
  application/     use cases and ports.py
  adapters/        implementations of the ports, grouped by the system they talk to
    tableau/         read TWB/TWBX workbook XML
    translation/     turn extracted definitions into model, dashboard and Ossie plans
    strategy/        SDK and REST access, model and dashboard deployment, queries, Library UI automation
    warehouse/       PostgreSQL reference queries
    evidence/        run journals, estate inventory, screenshot comparison
    environment/     the local .env file: the list of settings, reading and safe writing
    execution/       stage commands per route and the worker process runner
    workers/         the stage workers that run as separate processes
  interfaces/      ./migrate console, terminal UI, Docker provisioning CLI
    commands/        one entry module per stage worker (python -m stc_migration.interfaces.commands.<name>)
  bootstrap.py     composition root: wires adapters into the pipeline
  workspace.py     selects the operator workspace
  resources/ossie/ pinned Ossie schema with licence and provenance
```

```mermaid
flowchart TB
    subgraph I["interfaces: ./migrate, terminal screens, worker entry points"]
        subgraph AD["adapters: Tableau files, Strategy, PostgreSQL, run folders"]
            subgraph AP["application: workflow, stage order, reconciliation"]
                D["domain: rules on plain values, no I/O"]
            end
        end
    end
```

Each ring may use the rings inside it, never the ones outside. `bootstrap.py` is the one place that hands the application its adapters.

`tests/test_architecture.py` enforces the dependency direction:

- `domain` imports only `domain`.
- `application` imports `application` and `domain`.
- `adapters` may import `application`, `domain` and `workspace`.
- `domain` and `application` never import vendor SDKs, database drivers, `subprocess` or `sqlite3`.
- Nothing in the package imports from `tools/`.

## Project folders

The tool runs from this folder; it is not installed as a pip package. Dependencies are listed in `requirements.txt` (offline work), `requirements-dev.txt` (tests and linting) and `requirements-live.txt` (Strategy SDK, browser automation, screenshot comparison). The folder is also the workspace: `inputs/`, `outputs/`, `config/` and `.env` live here. Stage workers receive the same folder through `STC_MIGRATION_WORKSPACE`. [Workspace selection](../stc_migration/workspace.py)

| Checkout location | Owner and purpose |
| --- | --- |
| `examples/` | Synthetic workbooks, a genuine Tableau export and a validation profile, kept working by `tests/test_examples.py`. |
| `tools/` | Operator scripts: provisioning and checking SDS, warehouse and Strategy connectivity, exporting dashboards, retiring demo objects. [tools/README](../tools/README.md) |
| `warehouse/` | SQL loaded by the warehouse container on first start. [warehouse/README](../warehouse/README.md) |
| `config/` | Inventory settings and the synthetic pilot catalog. [config/README](../config/README.md) |

To add a visual pattern:

1. Start with the source semantics and a representative workbook.
2. Define the supported route and its review conditions.
3. Qualify the saved target with bindings and reference values.

Keep vendor-specific operations in an adapter and preserve the versioned execution recipe. [Architecture tests](../tests/test_architecture.py) · [Operator guide](operations.md)

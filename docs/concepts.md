# Concepts

This page explains what the tool does, in BI terms, and the words you will see in its output. Read it before the [tutorial](tutorial.md).

## The problem it solves

Rebuilding a Tableau dashboard in Strategy by hand is slow. Worse, the numbers can quietly drift. A calculation can be copied with a subtle change, NULLs can be handled differently, or a join can multiply rows. This tool does three things:

1. **Reads** the Tableau workbook file and records exactly what it contains.
2. **Rebuilds** the supported parts in Strategy, using fixed rules.
3. **Proves** the result by comparing the numbers three ways. Anything it cannot convert or prove goes to a review list for a person to decide.

```mermaid
flowchart TB
    subgraph OFF["Offline: plan"]
        direction LR
        TW["Tableau workbook"] --> E["Extract definitions"]
        E --> PL["Preview rules"]
        PL --> PIN["Pin references"]
        REF["SQL and Tableau export"] --> PIN
        PL -.-> RV["Review unsupported cases"]
    end
    subgraph LIVE["Live: run"]
        direction LR
        M["Verify model"] --> MC["Check model values"]
        MC --> DB["Create dashboard"]
        DB --> V["Author chart"]
        V --> DC["Check saved chart"]
    end
    OFF --> LIVE
```

Everything up to *pin references* is offline. From *model* on, stages talk to Strategy.

## How Tableau objects map to Strategy

| In Tableau | In this tool | In Strategy |
| --- | --- | --- |
| Workbook (`.twb`, or `.twbx` package) | The source of a migration run | (input only) |
| Data source connected to one `schema.table` | The physical source the run binds to | Datasource and a table in a Mosaic model |
| Dimension field, such as Agency | Field with role `dimension` | Attribute |
| Calculated field, such as `COUNT([unique_key])` | Calculation, converted by a named rule | Metric |
| Worksheet with one chart | Visual plan | Visualization on a dashboard |
| Dashboard | The unit that one run migrates | Dashboard (in the Library) |
| Exported crosstab of a worksheet | Tableau reference | (used only to check values) |

A **Mosaic model** is Strategy's reusable semantic layer: tables, attributes and metrics that many dashboards can share. The **Library** is Strategy's web portal where dashboards are opened and edited.

## The main ideas

**Run.** One named attempt to migrate one dashboard, such as `requests-tutorial`. Everything about it lives in `outputs/runs/<name>/`: the copied workbook, what was extracted, the plans, logs, the IDs of created Strategy objects and the comparison results. A run is a durable record, so you can stop, inspect and resume it later.

**IR (intermediate representation).** A JSON description of the workbook: its sources, fields, calculations, worksheets and dashboards. Each field gets a stable ID, so two fields with the same caption in different data sources are never confused. See it with `./migrate inspect <run> ir`.

**Rule.** A named, versioned conversion such as `direct_aggregate_v1`. A calculation is converted only when a rule matches it exactly. Otherwise it is marked `manual_review` with the reason.

**Route.** How a dashboard will be migrated. The default `mosaic` route reuses an existing published Mosaic model and builds one chart. Other routes (`sql`, `mixed`, `workbook`, `zoned`) have stricter requirements. See [routes](architecture.md#route-and-stage-selection).

**Stage.** One step of execution. Each stage runs as a separate process and records its result before the next starts. See [Stages and their keys](#stages-and-their-keys).

**Pinning.** When a run is planned, the workbook and every reference file are copied into the run folder and fingerprinted (SHA-256). If an original file changes later, the run refuses to deploy until you plan again. A run always works on exactly what was reviewed.

**Journal.** The run's own record of each stage's status, timings and created object IDs: `run.json` plus per-stage files. Recovery reads it to know what already happened.

**Validation profile.** A small JSON file that says how to check the numbers: which table and grouping column, which SQL gives the reference values, which Tableau export to compare and what tolerance is allowed. See [Add a validation profile](how-to/add-a-validation-profile.md).

**Reconciliation.** The three-way comparison, matched by grouping key (for example, by agency):

```
 Strategy result  ⇄  warehouse SQL (independent reference)  ⇄  genuine Tableau export
```

All three must agree within the tolerance. Missing or extra groups count as failures too. A matching row count alone proves nothing.

The zoned route is the exception for now: a Tableau export needs Tableau Desktop, so a zoned run can end as `target_verified_source_or_parity_pending` after matching the warehouse SQL and checking its interactions in Strategy. That is not full acceptance ([decision 2](decisions.md#2-prove-the-numbers-three-ways-with-a-genuine-tableau-export)).

**Review.** Any item the tool will not decide for you: an unsupported calculation, an ambiguous table binding, a missing reference. Reviews are recorded with their reason. A person's decision is recorded separately and never deploys anything by itself.

**Evidence.** The files a run keeps to show what happened. They are the audit trail. Keep `outputs/` when you hand a migration to someone else.

## The migration steps

Every dashboard goes through the same seven steps, whatever route a run takes. The terminal screen and `./migrate progress` show them as a checklist. The names are fixed so that every dashboard reads the same way.

| Step | What it means |
| --- | --- |
| 1 Read the Tableau dashboard | Read the workbook and list the dashboard's charts, metrics and filters. |
| 2 Prepare the data in Mosaic | Find the Mosaic model and the metrics the charts need. |
| 3 Create the Strategy dashboard | Create the empty Strategy dashboard. |
| 4 Draw the charts | Draw each chart in its Tableau position. |
| 5 Add titles, filters and formats | Add text, the chart filter, number formats and colours. |
| 6 Check the numbers | Compare every chart with the warehouse database. |
| 7 Check the saved dashboard | Reopen the saved dashboard and check its chart types and layout. |

Each step shows one mark: ✓ done, ▶ running, ✗ stopped or needs a person, ! needs a one-time check, · not yet, – not part of this route. The route's [stages](#stages-and-their-keys) map onto these steps; several stages can make up one step.

Before any run, the tool also checks each metric and chart offline:

- **✓ Automatic.** The metric is already in a reconciled Mosaic model, or a rule rebuilds it; a recipe draws the chart.
- **! One-time check.** A rule exists, but a developer checks it once in Strategy first (for example, an average of hours between two dates).
- **✗ Needs a person.** No rule or recipe yet. Create the metric in Mosaic by hand, or add a chart recipe. Dashboard objects no recipe recreates, such as filter cards, legends and layout containers, are marked the same way.

A dashboard has one of five statuses: **Done**, **In progress**, **Ready to run**, **Needs attention** and **Not started**. A dashboard that is not done and has an item marked ✗ counts as **Needs attention**: it cannot migrate on its own until a person deals with that item. A dashboard that is done stays done: if a later run or plan for it does not finish, the checklist notes that instead. A comparison with Tableau itself is not a step yet. It will be added when a Tableau Server is connected ([roadmap](roadmap.md#independent-tableau-reference-capture)).

## Stages and their keys

`./migrate status` shows stage names. Options such as `--until`, `--stage` and `debug replay --stage` take the stage **key**.

| Key | Name in `status` | What happens | Writes to Strategy? |
| --- | --- | --- | --- |
| `extract` | Extract workbook | Read the workbook into the IR. Done during `plan`. | No |
| `model` | Verify Mosaic model | Find the existing Mosaic model bound to the same datasource and table, and check it. | No, on the default route |
| `model-check` | Reconcile Mosaic | Query the model and compare with the warehouse SQL and the Tableau export. | No |
| `dashboard` | Create target dashboard | Create the report and dashboard objects. | **Yes** |
| `visual` | Author native chart(s) | Build the chart in the Library editor, save it and reopen it. | **Yes** |
| `dashboard-check` | Reconcile saved charts | Read the saved chart's values back and compare them. Can add the dashboard to your Library. | Publishing only |

The `sql` route skips `model` and `model-check`.

## Run states

`./migrate status <run>` shows the display name. Files such as `run.json`, and some guides, use the code.

| State (code) | Meaning | Typical next step |
| --- | --- | --- |
| Needs Tableau reference (`needs_reference`) | The plan is valid but has no Tableau export to compare against. | `./migrate configure <run> --tableau-export FILE` |
| Plan needs review (`needs_review`) | Something could not be converted. The plan is rejected. | `./migrate inspect <run> exceptions`, fix the source, plan again under a new name |
| Ready to deploy (`ready`) | Plan and references are in place. Nothing has been created yet. | Check the plan, then `./migrate run <run>` (live) |
| Running (`running`) | A stage is executing. | Wait, or inspect from another terminal |
| Stopped at requested stage (`awaiting_next_stage`) | You used `--until`. | `./migrate resume <run>` (live) |
| Stopped on a failure (`failed`) | A stage failed. Its log says why. | `./migrate inspect <run> logs --stage <key>` |
| Interrupted (`interrupted`) | Execution was stopped part way. | Inspect before resuming |
| Configured stages passed (`succeeded`) | Every stage succeeded. | Review the evidence and acceptance checks |

```mermaid
stateDiagram-v2
    [*] --> planning: ./migrate plan
    planning --> needs_review: something cannot be converted
    planning --> needs_reference: no Tableau export yet
    planning --> ready
    needs_reference --> ready: ./migrate configure
    ready --> running: ./migrate run
    running --> awaiting_next_stage: --until reached
    running --> failed
    running --> interrupted
    running --> succeeded
    awaiting_next_stage --> running: ./migrate resume
    failed --> running: fix, then resume
    interrupted --> running: resume
    succeeded --> [*]
```

## What is supported today

Supported means converted automatically *and* checked against real Strategy behaviour. The full list, item by item, is [What the tool supports so far](supported.md). The TUI's **Supported** tab and `./migrate supported` show the same list, with how often your own checked models and dashboards use each item. The list is generated from the code, and tests fail if the two disagree. In short:

- **Source:** one direct PostgreSQL `schema.table` per dashboard, with no joins and no custom SQL.
- **Mosaic metrics:** `COUNT`, `COUNTD`, `SUM` and `AVG` of a column; one total divided by, or minus, another; a total divided by a fixed number; and how many rows, or what share, have one text value. Two rules for hours between two times are preview only.
- **Charts** (the dashboard-layout route): single number, table, horizontal and vertical bar, line and area by month, and pie. Each chart needs one mark type, no sorting, and a measure that is a metric in the Mosaic model.
- **Dashboards:** fixed-size layouts with every chart in its place, clicking a chart to filter the others, and a selection saved in the workbook. Parameter controls are preview only.
- **Everything else becomes review items.** That includes level-of-detail expressions, table calculations, other filters, sorts, other mark types, permissions and row-level security.

The older single-chart `mosaic` route is narrower: one unfiltered horizontal bar of a `COUNT`. Its semantic rules (`direct_aggregate_v1`, `conditional_count_ratio_v1`) and the dashboard metric rules in `domain/metric_rules.py` are described in [Support a new calculation](how-to/support-a-new-calculation.md).

## More terms

`./migrate glossary` explains more terms in the terminal, for example `./migrate glossary grain`. A few you will meet often:

- **Grain:** what one row of a result represents, such as one row per agency. Joins and grouping change the grain and can multiply values.
- **SDS (Secure Data Service):** Strategy's agent that lets Strategy Cloud query a warehouse on a private network, here the local PostgreSQL. See [SDS setup](sds-setup.md).
- **Ossie candidate:** an unverified semantic-model description in the open Ossie format, written to `extraction/candidate_ossie.yaml`. It is a readable summary for inspection; nothing deploys it.
- **Serve mode:** how a workbook's data reaches Strategy. `in_memory` (cached) loads the warehouse table into a Mosaic model. `connect_live` makes the Mosaic model query the warehouse on every request. `upload` sends a .twbx's extract rows straight to Strategy as a dataset, with no warehouse. `./migrate models --serve-mode in-memory|live|upload` chooses it per workbook; in-memory is the default ([In memory, live or uploaded](own-instance.md#in-memory-live-or-uploaded)).
- **Datasource ID:** Strategy's identifier for its connection to the warehouse, set as `STRATEGY_WAREHOUSE_DATASOURCE_ID` in `.env`. Models are matched by this ID, never by name.
- **Workspace:** the folder that holds `inputs/`, `config/` and `outputs/`. With `./migrate` it is the project folder.

Next: try the [tutorial](tutorial.md), or read the [design decisions](decisions.md) behind these ideas.

# Concepts

This page explains what the tool does, in BI terms, and the words you will see in its output. Read it before the [tutorial](tutorial.md).

## The problem it solves

Rebuilding a Tableau dashboard in Strategy by hand is slow. Worse, the numbers can quietly drift. A calculation can be copied with a subtle change, NULLs can be handled differently, or a join can multiply rows. This tool does three things:

1. **Reads** the Tableau workbook file and records exactly what it contains.
2. **Rebuilds** the supported parts in Strategy, using fixed rules.
3. **Proves** the result by comparing the numbers three ways. Anything it cannot convert or prove goes to a review list for a person to decide.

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

**Stage.** One step of execution. The `mosaic` route runs: `model → model-check → dashboard → visual → dashboard-check`. Each stage runs as a separate process and records its result before the next starts.

**Validation profile.** A small JSON file that says how to check the numbers: which table and grouping column, which SQL gives the reference values, which Tableau export to compare and what tolerance is allowed. See [Add a validation profile](how-to/add-a-validation-profile.md).

**Reconciliation.** The three-way comparison, matched by grouping key (for example, by agency):

```
 Strategy result  ⇄  warehouse SQL (independent reference)  ⇄  genuine Tableau export
```

All three must agree within the tolerance. Missing or extra groups count as failures too. A matching row count alone proves nothing.

**Review.** Any item the tool will not decide for you: an unsupported calculation, an ambiguous table binding, a missing reference. Reviews are recorded with their reason. A person's decision is recorded separately and never deploys anything by itself.

**Evidence.** The files a run keeps to show what happened. They are the audit trail. Keep `outputs/` when you hand a migration to someone else.

## Run states

`./migrate status <run>` shows one of these:

| State | Meaning | Typical next step |
| --- | --- | --- |
| Needs Tableau reference | The plan is valid but has no Tableau export to compare against. | `./migrate configure <run> --tableau-export FILE` |
| Plan needs review | Something could not be converted. The plan is rejected. | `./migrate inspect <run> exceptions`, fix the source, plan again under a new name |
| Ready to deploy | Plan and references are in place. Nothing has been created yet. | Check the plan, then `./migrate run <run>` |
| Running | A stage is executing. | Wait, or inspect from another terminal |
| Stopped at requested stage | You used `--until`. | `./migrate resume <run>` |
| Stopped on a failure | A stage failed. Its log says why. | `./migrate inspect <run> logs --stage <stage>` |
| Interrupted | Execution was stopped part way. | Inspect before resuming |
| Configured stages passed | Every stage succeeded. | Review the evidence and acceptance checks |

## What is supported today

Supported means converted automatically *and* checked against real Strategy behaviour.

- **Source:** one direct PostgreSQL `schema.table`, with no joins and no custom SQL.
- **Calculations converted by the semantic rules:**
  - `COUNT`, `SUM`, `AVG`, `MIN` and `MAX` of one physical column. `COUNT` works on any column; the others need a numeric column.
  - A conditional count ratio: `SUM(IF [col] = "value" THEN 1 ELSE 0 END) / COUNT([key])`.
- **Default `mosaic` route:**
  - The dashboard has exactly one chart: an unfiltered horizontal bar, with a category on Rows and a supported aggregate on Columns.
  - Its metric is a `COUNT` of a text column.
  - A published Mosaic model that holds the same table on the configured Strategy datasource must already exist.
- **Everything else becomes review items.** That includes filters, level-of-detail expressions, table calculations, parameters, actions, layout, permissions and row-level security. Some of these exist in other routes with their own prerequisites.

To extend this list, see [Support a new calculation](how-to/support-a-new-calculation.md).

## More terms

`./migrate glossary` explains more terms in the terminal, for example `./migrate glossary grain`. A few you will meet often:

- **Grain:** what one row of a result represents, such as one row per agency. Joins and grouping change the grain and can multiply values.
- **SDS (Secure Data Service):** Strategy's agent that lets Strategy Cloud query a warehouse on a private network, here the local PostgreSQL. See [SDS setup](sds-setup.md).
- **Ossie candidate:** an unverified semantic-model description exported in the open Ossie format. It is used for inspection only.
- **Workspace:** the folder that holds `inputs/`, `config/` and `outputs/`. With `./migrate` it is the project folder.

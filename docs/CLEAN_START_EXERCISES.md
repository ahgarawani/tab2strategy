# Clean-start migration exercises

The clean baseline is `inputs/demo/mosaic_requests.twb`, containing one
worksheet, **Requests by Agency**, and one dashboard, **Mosaic Requests**. Its
Strategy counterpart is **Mosaic Requests 8e21cda4**. Its cached Mosaic model and
backing report remain because the retained Strategy dashboard depends on them.

**Requests by Agency is a worksheet; Mosaic Requests is its containing dashboard.**
They look alike because the dashboard contains just that one chart. The dashboard
is not a second worksheet or metric. Keep the worksheet: it supplies the view.

Historical artifacts and run journals were cleared. The rebuilt inventory records
current platform presence without restoring old validation claims. Source inventory
may therefore report no matching retained target evidence even though the separate
Strategy platform entry shows the baseline dashboard present.

A clean starting state is one baseline dashboard per platform. The exercises
subsequently create additional dashboards, deliberately. If you want exactly one
at every point, finish each exercise and remove only its newly created target
before moving on; deleting a run folder does not delete its vendor objects.

## Data and connection

Use the existing PostgreSQL connection in the baseline workbook:
`stc_poc`, table `migration_contract.nyc311_100`, with the existing Tableau reader
credentials. Do not substitute `public_data.nyc311`, which is a different dataset.
Keep credentials in the existing sign-in/configuration; never paste them into
exports or commands.

This is a diagnostic teaching table, not production data. A read-only warehouse
check on 2026-11-17 found 105 rows, 103 non-NULL `unique_key` values, and 105
non-NULL `complaint_type` values. It deliberately contains duplicate and NULL
COUNT inputs and unusual category names. Recheck values if the warehouse changes.
`COUNT` counts non-NULL values and preserves duplicates; `COUNTD` is a different
metric. Neither deleting dashboards nor clearing local artifacts resets this table.

Save workbook copies under `inputs/demo/`. For each exercise, open the baseline
and use **File > Save As** with the exercise filename before editing. Each new
workbook must contain exactly one dashboard with one worksheet. In the copies,
remove the baseline dashboard and worksheet after creating the replacement.
Do not edit the baseline or an exercise workbook after its pipeline plan exists.

## Open the TUI and use its forms

After saving the Tableau workbook and its real reference export, launch the TUI
from the repository directory:

```bash
./migrate
```

Use Left/Right or Tab to select **Migration runs**. N opens **Plan a workbook
offline**. In a form, Up/Down selects a field; Enter opens its text editor, then
Enter accepts the entered text. Left/Right changes a choice or toggles Yes/No.
**F5 submits** the form; Enter alone does not submit the operation. Esc cancels.
Paths are relative to the repository directory; enter them without shell quotes.

The form scrolls as you move down. Fields with `*` are required. Planning forms
remember previous values, so replace the source, name, dashboard, worksheet and
export for each exercise. Leave **Validation** unset when using **Tableau export**.
Use a new run name for a new attempt/source revision; existing names are durable.

F3 opens the latest operation's output and result; Esc returns. Wait for each
operation to finish before starting the next one. You can browse while it runs.
**?** shows current keyboard controls. Q exits when idle. These exercises require
only the launch command above; planning and execution happen inside the TUI.
Exercise 1 stays manual in Tableau and Strategy.

## 1. Create a different metric in Tableau, then recreate it manually in Strategy

Goal: **Double Requests by Agency**, shown as a vertical column chart.
This is intentionally a manual calculation; do not feed it into the COUNT-only
Mosaic pipeline.

In Tableau:

1. Save a copy as `inputs/demo/manual_double_requests.twb`.
2. Choose **Analysis > Create Calculated Field**. Name it **Double Requests** and
   enter `COUNT([unique_key]) * 2`.
3. Create a worksheet named **Double Requests by Agency**. Put **Agency** on
   Columns and **Double Requests** on Rows. Set Marks to **Bar**. This makes
   vertical columns. Use no filters, totals, extra dimensions or table calculations.
4. Create one dashboard named **Manual Double Requests**, add only that sheet,
   and remove the original dashboard and sheet from this copy. Save.
5. Select the worksheet and choose **Worksheet > Copy > Crosstab**. Paste into
   a plain-text editor and save UTF-8 tab-separated text as
   `inputs/references/manual_double_requests.tsv`. Include the header, preserve
   tabs, and omit grand totals. The total across the categories should be 206
   for the unchanged teaching table.

In Strategy Library:

1. Open the retained **Mosaic Requests** dashboard and enter Edit. Use **Save As**
   to create **Manual Double Requests** so the baseline remains intact. Reuse its
   dataset backed by the existing cached Mosaic model.
2. In Datasets, right-click the existing **Requests** metric and choose
   **Calculation**, multiply it by the constant **2**, and name the derived
   metric **Double Requests**. If your release opens the metric editor instead,
   build the same expression by selecting the existing Requests metric and `* 2`.
   Do not sum category counts a second time or switch to distinct count.
3. Replace Requests in the chart with Double Requests. Retain the Agency
   category and choose a vertical bar/column presentation. Rename the chart.
4. Save, leave the editor, and reopen the saved dashboard. Compare every Agency
   and its value against the real Tableau crosstab, not just the grand total.
5. This metric is dashboard-local in Strategy. It has not become a new shared
   Mosaic-model metric merely because the chart can display it.

Official references: [Tableau calculated fields](https://help.tableau.com/current/pro/desktop/en-us/calculations_calculatedfields_formulas.htm),
[Strategy arithmetic derived metrics](https://www2.strategy.com/producthelp/Current/MCG-Library/en-us/Content/Creating_a_Derived_Metric_by_Combining_Two_Metrics.htm).

## 2. Create a new Tableau metric and migrate it through the pipeline

Goal: **Categorized Requests by Agency**, a single horizontal bar.

In Tableau:

1. Save a baseline copy as `inputs/demo/pipeline_categorized_requests.twb`.
2. Create **Categorized Requests** with exactly `COUNT([complaint_type])`.
3. Create **Categorized Requests by Agency**. Put **Agency** on Rows and
   **Categorized Requests** on Columns; set Marks to **Bar**. Do not sort or add
   filters, labels, color encodings, extra measures, parameters or subtotals.
4. Create **Pipeline Categorized Requests**, containing only this sheet. Remove
   the original dashboard and worksheet from this copy, then save.
5. From the worksheet, copy its crosstab and save it as UTF-8 tab-separated text
   in `inputs/references/pipeline_categorized_requests.tsv`. Use two columns and
   a header. Counts sum to 105 for the unchanged table; do not enter those values
   by hand. In particular, `__COUNT_NULL__` has 2 categorized requests, while the
   baseline Requests count for that Agency is 0.

Plan and run from the TUI:

1. Open **Migration runs** and press **N**. Fill the planning form with these
   values (overwrite any values left from an earlier exercise):

   | Form field | Value |
   | --- | --- |
   | Source * | `inputs/demo/pipeline_categorized_requests.twb` |
   | Name * | `categorized-requests` |
   | Dashboard | `Pipeline Categorized Requests` |
   | Worksheet | `Categorized Requests by Agency` |
   | Route | `mosaic` |
   | Validation | Unset |
   | Tableau export | `inputs/references/pipeline_categorized_requests.tsv` |
   | Target name | `Pipeline Categorized Requests` |
   | Preserve colors | No |
   | No publish | No |

2. Press **F5** and wait for planning to finish. This extracts/checks the source
   offline; it creates no vendor targets. Press **F3** to inspect the result,
   then Esc. The run should appear in the list with state **Ready**. If it does
   not, press R to refresh and use F3 to inspect the planning failure.
3. To inspect the plan before execution, switch to **Files & evidence**, press
   **O**, select `categorized-requests`, then select
   `planning/visual-plan.json`. Enter opens its full details; Esc closes them.
   Check the selected worksheet, metric and horizontal-bar visual.
4. Return to **Migration runs**, select `categorized-requests`, and press **G**.
   Read the execution confirmation and press **Enter** to execute (Esc cancels).
   **G is used in the run list**; Enter on the run instead opens its stage view.
5. Watch the running indicator and live output. **F3** opens the full output.
   Execution verifies the existing published model and its saved physical binding, reconciles its values,
   creates a model-backed report/dashboard, authors/saves/reopens the native bar,
   and reconciles saved chart values. These are real Strategy operations.
6. When the operation finishes, select the run and press Enter to open its
   stages. Check that every configured stage passed. Esc returns to the list.
   If a stage failed, inspect F3 and its Details; after correcting the cause,
   return to the run list and press G again to resume using the saved journals.
   Do not delete journals to retry a create. If the source itself needs changing,
   save a new source revision and plan a new run name instead.
7. In **Files & evidence**, choose this run with O and inspect
   `dashboard/validation/reconciliation.json`. Check the SQL and supplied Tableau
   reference comparisons, not just the overall pass label. Open the resulting
   Strategy dashboard and compare every category against Tableau. Its Library
   URL appears in the run's Details/operation result after publication.

Configured stages passing does not establish complete visual, interaction or
security equivalence. **V**, from the run list, requests fresh numerical
validation of existing targets with a confirmation; it is not the initial run.

## 3. Create another Tableau visual and migrate with stage debugging

Goal: **Requests by Status**, a horizontal bar with a different grouping.

In Tableau:

1. Save a baseline copy as `inputs/demo/debug_requests_by_status.twb`.
2. Use the existing **Requests** calculation, `COUNT([unique_key])`.
3. Create **Requests by Status**: **Status** on Rows, Requests on Columns, Marks
   **Bar**. Use no filters, sorts or extra encodings.
4. Create **Debug Requests by Status**, containing only that sheet. Remove the
   original dashboard and worksheet from the copy, and save.
5. Save the actual worksheet crosstab to
   `inputs/references/debug_requests_by_status.tsv`. On the unchanged table the
   categories are Closed = 88, Pending = 12, Unspecified = 3. These are observed
   warehouse expectations to cross-check, not an export to manufacture.

Plan from the TUI:

1. Open **Migration runs**, press **N**, and enter these values:

   | Form field | Value |
   | --- | --- |
   | Source * | `inputs/demo/debug_requests_by_status.twb` |
   | Name * | `requests-by-status-debug` |
   | Dashboard | `Debug Requests by Status` |
   | Worksheet | `Requests by Status` |
   | Route | `mosaic` |
   | Validation | Unset |
   | Tableau export | `inputs/references/debug_requests_by_status.tsv` |
   | Target name | `Debug Requests by Status` |
   | Preserve colors | No |
   | No publish | No |

2. Press **F5**, wait for completion, inspect F3, then return with Esc. Select
   `requests-by-status-debug` in the run list and press **Enter** to open its
   stage view. **Do not press G for this exercise**: the run-list action executes
   normal pending stages without the debugger's saved-boundary observer. There
   is no separate global "debug mode" switch; use this run's stage controls.
3. Press **H**, select **Capture current context (no vendor calls)**, and press
   Enter. Wait for the local checkpoint operation to finish. This records the
   starting files without deploying a target.
4. Select **Reconcile Mosaic** (`model-check`) with Up/Down and press **B**.
   A filled dot in its Breakpoint column confirms the breakpoint. Select
   **Create target dashboard** (`dashboard`) and press B too. B toggles, so press
   it once per stage unless you intend to remove that breakpoint.
5. Press **C in the stage view**. It verifies the existing model, then pauses
   **before Reconcile Mosaic**. Wait until the running indicator clears and
   check that the run is paused with model-check next. F3 shows the operation
   result. C in the run list has a different meaning: configure references.
6. Press **H**, select the model stage's saved **after** boundary, and select
   `model/deployment.json`. Inspect real target IDs and recorded state; Esc
   returns. You can also use **I** to select Requests and trace its saved
   definitions. History/object trace browsing does not execute stages.
7. Press **C** again. It crosses the current model-check breakpoint once, runs
   live numerical reconciliation, and pauses **before Create target dashboard**.
   Use H to open the model-check **after** boundary and its
   `model/validation/status/reconciliation.json`; inspect its SQL/Tableau
   comparisons. If the stage failed, stop here and inspect its output.
8. Press **S**, then wait for completion. This creates the report/dashboard.
   Press H to inspect the dashboard stage's saved **after** boundary and
   `dashboard/dashboard.json`.
9. Press **S** again and wait. This authors, saves and reopens the chart.
10. Press **S** again and wait. This checks actual saved chart values against
    SQL and the Tableau export, then publishes to your Library when configured.
    Use F3 and H to inspect the final result and the dashboard-check **after**
    boundary's `dashboard/validation/reconciliation.json`.
11. Confirm all stages passed, press Esc to return to the run list, and open the
    saved Strategy dashboard to compare its three category values with Tableau.

**S executes the next pending stage**, regardless of which row is highlighted.
Selecting a row changes Details and the target of B; it does not make that row
execute when you press S. Each S/C debugger execution saves before/after boundaries.
If a stage fails, inspect F3, correct the cause, then use S/C to retry the pending
work with its retained journals. Avoid U (explicit rerun) for this first exercise.

Debugging pauses between stages, not inside arbitrary Python code. S and C
perform real operations; opening Details, saved history, or object traces does not.
D opens raw data, and Esc backs out of a document or returns to the run list.

## Export details and supported scope

Use **Worksheet > Copy > Crosstab**, not Excel's binary workbook format renamed
as `.tsv`. The automatic reference profile expects the original two-column text
header and numeric values. Keep blank/null behavior visible; do not remove rows
because their labels look like test data. Store reference exports outside
`outputs/` so clearing generated artifacts does not erase your source references.
See [Tableau export instructions](https://help.tableau.com/current/pro/desktop/en-us/save_export_data.htm).

The automated Mosaic exercises support one direct COUNT of a physical text field,
one text grouping, and one unfiltered horizontal bar. SUM, AVG, COUNTD, pies,
multi-chart dashboards and calculated measures such as Double Requests are not
qualified by these exercises. A rejected plan is a visible limitation; do not
switch routes or rewrite the reference to force a pass.

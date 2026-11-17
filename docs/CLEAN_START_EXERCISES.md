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

Run from the repository directory:

```bash
./migrate plan \
  --source inputs/demo/pipeline_categorized_requests.twb \
  --name categorized-requests \
  --dashboard 'Pipeline Categorized Requests' \
  --worksheet 'Categorized Requests by Agency' \
  --tableau-export inputs/references/pipeline_categorized_requests.tsv

./migrate inspect categorized-requests visual-plan --pager
./migrate run categorized-requests
./migrate status categorized-requests
./migrate inspect categorized-requests validation --pager
```

Planning is offline. `run` deploys/publishes a cached model, compares live model
values with SQL and the supplied export, creates a model-backed report/dashboard,
authors/saves/reopens its horizontal bar, and checks saved chart values. It can
create real Strategy objects. Stop and inspect the recorded error if a stage
fails; use `./migrate resume categorized-requests` after correcting the cause.
Do not delete journals to retry a create.

In the TUI, use **Migration runs**, N to enter the same planning fields and F5 to
submit. Select the created run and use G to run it. F3 shows operation output.
Open the resulting Strategy URL and compare all categories against Tableau.
Configured stages passing does not establish complete visual, interaction or
security equivalence.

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

```bash
./migrate plan \
  --source inputs/demo/debug_requests_by_status.twb \
  --name requests-by-status-debug \
  --dashboard 'Debug Requests by Status' \
  --worksheet 'Requests by Status' \
  --tableau-export inputs/references/debug_requests_by_status.tsv

# Save an offline starting checkpoint and configure stage breakpoints.
./migrate debug requests-by-status-debug checkpoint
./migrate debug requests-by-status-debug breakpoints --breakpoints model-check,dashboard
./migrate debug requests-by-status-debug continue
```

Continue first executes the model stage, then pauses before model-check. Inspect
its retained model and captured boundary:

```bash
./migrate inspect requests-by-status-debug model --pager
./migrate debug requests-by-status-debug replay --stage model
./migrate debug requests-by-status-debug continue
```

That continuation crosses the model-check breakpoint, runs reconciliation and
pauses before dashboard creation. Inspect validation, then execute one stage at a
time:

```bash
./migrate inspect requests-by-status-debug validation --pager
./migrate debug requests-by-status-debug step  # create report/dashboard
./migrate debug requests-by-status-debug step  # author/save/reopen chart
./migrate debug requests-by-status-debug step  # compare persisted chart values
./migrate status requests-by-status-debug
```

In the TUI, select this run in **Migration runs** and press Enter. The run's stage
view contains S (step), C (continue), B (toggle breakpoint), H (history), I (object
trace), and Esc (back to runs). Select a stage before B. H reads an existing saved
boundary or captures a local checkpoint. D opens raw data; Details is a readable
view of the selected stage. Debugging pauses between stages, not inside arbitrary
Python code. S and C perform real operations; opening status/history does not.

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

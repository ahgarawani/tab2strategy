# Tableau to Strategy generalization stress run

19 November 2026. The stress corpus uses synthetic PostgreSQL data and workbook variants derived from a native Tableau seed. The edits change metric definitions, dimensions, shelves, marks and filters. The run exercises the current rules against known cases. An independently authored workbook is the next test of coverage.

The later [mixed-dashboard qualification](MIXED_DASHBOARD_QUALIFICATION.md) extends the live test to pie and grid panels and to changes on an existing Mosaic model.

## Results by route

The main corpus contains **7 workbooks, 40 dashboards and 57 worksheets**. The integrated Mosaic planner accepted **2 of 40** pending genuine Tableau references and stopped **38** for review. The report-local planner accepted **17 of 40** and stopped **23**. Of the 17 compiled SQL projections, **15** matched an independent aggregation over raw PostgreSQL rows with nonempty keys. One produced an empty set and one had a null or blank grouping key. Those two data contracts need separate acceptance decisions.

**Live Strategy results.** All 15 distinct nonempty report-local cases with usable keys produced saved dashboards whose 30 charts matched the warehouse reference. An additional all-null COUNT workbook copy produced a second verified dashboard for that same case. The report-local total is 16 dashboards and 31 charts. The empty result and blank key cases stopped before report creation. Two separate Mosaic-backed dashboards completed all configured stages. The aggregate live results and source hashes are in `outputs/generalization/live_summary.json`.

Four initial worksheet comparisons passed against genuine Tableau and saved Strategy chart data. They are baseline Requests, alternate COUNT field, minimum billed and the all-null COUNT subset. The other chart checks covered Strategy and the warehouse. The additional Desktop trials for distinct count, aggregate scaling, line and dot marks retained load or export failures. Those outcomes leave the source behavior unqualified even though the planner correctly held each case for review.

| Test | What was exercised | Evidence boundary |
|---|---|---|
| Requests baseline | Real Tableau export, source IR, cached Mosaic deployment, report binding, native horizontal bar, fresh query and reconciliation | Same nine agencies and 103 counted request IDs across Tableau, Strategy and PostgreSQL |
| Alternate count field | A seed variant keeps the chart and grouping and changes the input from `unique_key` to `complaint_type` | The published model and native horizontal bar agree exactly with Tableau and PostgreSQL across nine agencies. This variant counts 105 complaint records. The null-key test group has 2 complaint records and 0 request IDs. |
| Count by Borough | A different text grouping produced a genuine crosstab with a blank business key. Mosaic built and queried. Reconciliation stopped on the blank key. | The run retained the failure. A repeat now stops before deployment on the explicit null versus empty-key review message. |
| All-null ID subset | Fixed Agency equality predicate, native horizontal bar, exact count comparison | Strategy chart and Tableau both return one group with value 0. This dashboard uses report-local SQL. |
| Minimum Billed | Physical decimal MIN by channel, native vertical bar and matching keys | Strategy chart and Tableau agree exactly at Digital 72, Partner 71 and Retail 70. This dashboard uses report-local SQL. |
| IT Four Chart Mix | Duplicate and rebind four native bars, alternate orientation, physical COUNT, MIN and guarded minute-duration AVG | Saved Strategy chart data matches the independent PostgreSQL reference. All four worksheet comparisons need a successful source-side Desktop export. |
| Weighted Collection Rate | Tableau ran the formula with channel-level values. The rule compiler stopped on the aggregate ratio. | Numerator and denominator require a qualified rule and explicit zero-denominator and scope contracts before target execution. |
| Distinct count, aggregate scaling, FIXED, running and window calculations | Stress plans hold unsupported formulas or calculation context | The review record names the first blocking rule. Multiple independent blockers can exist for one dashboard. |
| Unsupported marks and worksheet context | Pie, text, line, area, dot, shape, multi-select member sets, mixed filter scope, date shelves and mixed grain | Planning rejects unqualified marks and contexts. Individual Desktop export and rendering attempts are recorded separately. |

The catalog is [generalization_estate.json](../../config/generalization_estate.json). `outputs/generalization/estate_v2/route_assessment.json` records a source hash, reason, rule IDs, UI instructions and independent SQL result for each case. `outputs/generalization/desktop/desktop_qualification.json` records real Desktop attempts, with screenshot and crosstab hashes in the per-source attestations. Some seed-derived files load after reconnecting, some trigger repair or connection dialogs, and empty views can produce no crosstab. A source revision and successful native export are required before claiming a Tableau comparison.

## Modeling rules and their scope

| Rule observed | Deployment decision | What would extend it |
|---|---|---|
| Cached Mosaic COUNT on a direct physical text field | Allow a scoped model candidate for one unfiltered horizontal bar, then reconcile exact group results. Preserve non-null duplicate counting and zero for an all-null metric group. | Use a different tested input field and a second grouping with an agreed key policy. Reusing the semantic object across teams also requires owner approval. |
| Report-local physical COUNT or numeric SUM, AVG, MIN and MAX | Compile only a qualified direct-table expression at the selected shared grain. Preserve null aggregates. Use exact COUNT and a declared numeric tolerance. | Prove precision with representative types and values on the target engine. A report-local success provides no direct evidence for the same rule in cached Mosaic. |
| Guarded duration AVG | Preserve the source timestamp ordering guard, minute-boundary subtraction and eligible-row AVG denominator. | Confirm timezone and DST policy before expanding beyond timestamps without timezone. |
| Shared fixed equality predicate | Apply the same physical text predicate to the dataset for all charts in the plan. | Treat an interactive selector, multiple members and different chart scopes as separate contracts. Test select, clear and empty behavior. |
| Blank key or empty result | Hold for a data and validation decision. A blank display value may represent SQL NULL or a genuine empty label. | Obtain an explicit source and target key mapping, test collisions and qualify the empty-chart presentation. The automatic Mosaic crosstab path now rejects blank or repeated keys before a target deployment. |
| Same caption with different formula or source | Keep the definitions separate and send the reuse question to the owner. | Record entity and grain, source lineage, business meaning, filter scope, units and security policy along with expected comparison scenarios. |
| Distinct, arithmetic, ratio, LOD or ordered context | Preserve the exact source expression and consuming worksheet in review. | Define duplicates, nulls, zero, filter order, joins, partition or sort as applicable. Add a specific executable rule and independent validation. |

These observations refine the [modeling review draft](../team/MODELING_REVIEW_DRAFT.md). The SQL and model planners enforce today's narrow contracts. The business-owner decisions and broader access and reuse policies remain proposals.

## Replayable Playwright operations

This tenant returned a missing default dashboard template. Both routes saved readable reports, and the ordinary dashboard-creation request failed even with the previously working report. The Library creation dialog also failed. The explicit template draft API identified the missing metadata object. See [Strategy dashboard-instance documentation](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-dossiers/create-instance/).

The recovery created an isolated template named **Generalization Empty Dashboard Seed** in My Dashboards. The tenant default and original Requests dashboard were preserved. This workspace now points to the verified private template in its local environment configuration. The setup used the following sequence.

1. Copy an owned dashboard to My Dashboards and use the new ID. Open the copy in Library and enter Edit. Verify the copy's title before editing.
2. Hover over the top right of its chart and open the visualization menu. Click **Delete**. The editor leaves one empty Grid.
3. In **Datasets**, right-click the original dataset and click **Delete**. Wait for **Add Data** and the empty visualization. Save. Query the saved definition and check it has no datasets and exactly one grid.
4. Set the copy's template flag through the public object API. Pass its ID through `STRATEGY_DASHBOARD_TEMPLATE_ID` when invoking the stress runner or migration CLI. The executor validates the seed, creates a draft with the saved report ID, and checks the draft has exactly that dataset before saving the dashboard.
5. The headless Playwright runner logs in to the saved dashboard, opens Edit, and verifies one empty Grid. It double-clicks the exact dataset field in `.item.unit:visible` for the attribute and each metric. It waits for each field to appear in the grid. The ordered list is saved in `ui_bootstrap_instructions.json`.
6. For a horizontal or vertical bar, the adapter opens **Change Visualization**, picks the **Bar** tab, then selects the matching **Horizontal Bar Chart** or **Vertical Bar Chart** control. It removes unrelated metric chips, names the visual from the source worksheet, duplicates a previous chart for each additional measure, replaces that measure, and confirms the expected orientation. Instructions are saved per chart in `dashboard_plan.json`.
7. Save and reopen in consumption mode. Verify title, orientation and bound measure. Query actual chart data through the public API in a fresh session and check the report, attribute and measure IDs and every group. Save screenshots, chart mappings, reconciliation results and UI logs.

These operations replay through [strategy_ui.py](../../service/adapters/strategy_ui.py) and [author_visual_dashboard.py](../../scripts/author_visual_dashboard.py). Strategy automatically tiles the charts. Numeric tests cover the initial state. Appearance, dashboard interactions and user-dependent access need their own tests.

## Reproduce

Run from the repository root. Source and target evidence are generated under ignored `outputs/`.

```bash
.venv/bin/python tools/qualification/build_stress_estate.py \
  --catalog config/generalization_estate.json --output outputs/stress_replay
.venv/bin/python tools/qualification/assess_stress_routes.py outputs/stress_replay
.venv/bin/python tools/qualification/run_stress_estate.py --estate outputs/stress_replay
```

Use `--split-dashboards` when building a separate directory for Desktop checks. Open and export a case with `tools/qualification/qualify_tableau_estate.py --estate DIR --workbook ID`. The source qualification script operates the local Tableau Desktop window and clipboard. Repeat `--workbook` to schedule a serial subset. Inspect the attestation and screenshot for the specific worksheet before using its export. Run the stress dashboard with `--commit --workbook ID` to create personal Strategy objects. For a singleton with matching Desktop and verified target evidence, run `tools/qualification/reconcile_stress_tableau.py TARGET_DIRECTORY`. The comparison retains the source and target CSV hashes. Use a separate output directory after changing source generation rules.

# Mixed dashboard and existing Mosaic model qualification

The Requests Service Quality workbook combines a horizontal bar, pie, text table, and vertical bar. Tableau Desktop opened the workbook, rendered all four panels, and exported each worksheet. Strategy saved a native dashboard with a horizontal bar, pie, grid, and vertical bar. All four visuals consume one subset report bound to the existing published Mosaic model.

## Existing model and metric changes

The original model ID was `BE8D433D30104085B4A3667C929809D0` before and after both changesets. Requests kept metric ID `F19BD75379484E92AD117DDEB15A6F22`. Its original dashboard was revalidated after the changes.

| Metric | Rule | Qualification |
|---|---|---|
| Requests | Count non-null IDs, counting duplicate records | The existing metric and definition were reused. |
| Unique Requests | Distinct count of non-null IDs | PostgreSQL, Tableau, and Strategy agree. NYPD has 19 request records and 17 distinct IDs. |
| Closure Rate | Average of a per-row 1 for Closed and 0 otherwise | Every source row contributes to the denominator. This is a rate over records, including records with null IDs. |
| Repeat Request Records | Count minus distinct count on the same physical field | Two repeated non-null IDs in NYPD and zero for the other agencies. This metric replaced the failed conditional SUM candidate on the same metric ID. |

All four metrics reconciled against independent PostgreSQL results at **nine Agency groups and three Status groups**. The model uses one physical table and existing attributes. Join and hierarchy migration remain unqualified.

The first changeset tried `SUM(IF [status] = 'Closed' THEN 1 ELSE 0 END)`. Strategy accepted the formula and returned correct Agency results, then returned **1 instead of 90** for the Closed group at Status grain. The framework held the dashboard. The second changeset updated that exact managed metric by ID, from Closed Records to the explicitly selected Repeat Request Records definition. The operator chose this revision for the demo, and the prior source, failure, and update journals are retained. The compiler now routes the conditional SUM pattern to review. An accepted expression and a passing total at one grain supply incomplete evidence about a reusable metric. [Strategy managed-metric API](https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/manage-data-model-metrics/create-update-and-delete-a-metric/)

## Visual reconstruction

Each chart returned nine matching agencies. The three count comparisons were exact. Closure Rate differed from the Tableau export by at most **0.0002631579** because Tableau exported three decimal places. The check allowed half of one displayed decimal step, **0.0005**. The separate comparison with PostgreSQL used **0.000001**.

The dashboard reopened with the correct panel sequence, all panels in one row, and relative x positions and widths within **0.57 percentage points** of the Tableau layout. The pictures show differences in scale, palette, pie-label placement, axis titles, and grid precision. The proof covers panel type, semantic binding, numerical results, and relative geometry at the measured viewport. Interactive controls, device layouts, and exact appearance need other cases.

Local evidence is under `outputs/mixed_dashboard`.

- `tableau_verified/presentation.png` and `export_manifest.json` hold the genuine Tableau view and hashed references.
- `target/dashboard.png`, `dashboard_plan.json`, and `validation/reconciliation.json` hold the saved Strategy view, bindings, instructions, and comparison.
- `model/validation/status/checks.json` holds the failed conditional SUM comparison.
- `model_v2/deployment.json` records the preserved model and metric IDs, managed-metric PUT, commit, and publication. `model_v2/validation` holds both grouping checks.

## Playwright instructions

The visual plan records the source mark, shelf or encoding, source rectangle, exact measure and category, target role, and ordered metric removals. The shared report is read back to verify its Mosaic source and semantic IDs. The browser uses these steps for the mixed recipe.

1. Start from the saved template-backed dashboard containing a single empty Grid. Populate it from the verified dataset with the grouping attribute and all required metrics.
2. Duplicate the populated Grid until the plan's number of tiles exists. Allow the editor's data loading to settle. Identify each tile by its horizontal position and give it its final worksheet name **before converting any tile**.
3. Select each tile by exact name. In the Grid editor, use the metric chip context menu to remove every measure except the one in the plan. Leave the fourth-column binding independent of the pie and the grid.
4. Open **Change Visualization** for each chart that needs conversion. Choose **Horizontal Bar Chart**, **Pie Chart**, or **Vertical Bar Chart** from the gallery. The text table stays a Grid. Wait for the expected visible role on the named tile.
5. Save, reopen in consumption mode, check each named tile's visible role and relative layout, then query chart data in a fresh Strategy session. The pie's underlying measure ID and group values are checked through that query.

The initial browser attempts exposed that copying can temporarily repeat titles and that a visualization conversion can regenerate DOM element IDs across the page. Naming all tiles before conversion gives the adapter a stable selector. The implementation is in [strategy_ui.py](../../service/adapters/strategy_ui.py).

## Reproduce the final recipe

Use an existing, reconciled in-memory model created by the migration framework with the same approved physical source. The builder derives the new workbook from the native seed in `inputs/demo`. A fresh execution adds the three qualified metrics. To replay the demonstrated revision after the conditional SUM attempt, use the exact prior extension folder and explicit replacement shown below.

```bash
.venv/bin/python tools/qualification/build_stress_estate.py \
  --catalog config/mixed_requests.json --output outputs/mixed_dashboard/source_v2

.venv/bin/python scripts/extend_mosaic.py \
  --source outputs/mixed_dashboard/source_v2/sources/mixed_requests.twb \
  --existing outputs/runs/meeting-requests/model \
  --previous-extension outputs/mixed_dashboard/model \
  --replace 'Closed Records' 'Repeat Request Records' \
  --output outputs/mixed_dashboard/model_v2 --commit

.venv/bin/python scripts/qualify_mixed_dashboard.py model-check \
  --model outputs/mixed_dashboard/model_v2 --dashboard outputs/mixed_dashboard/target \
  --references config/mixed_requests_references.sql

.venv/bin/python scripts/qualify_mixed_dashboard.py build \
  --source outputs/mixed_dashboard/source_v2/sources/mixed_requests.twb \
  --model outputs/mixed_dashboard/model_v2 --dashboard outputs/mixed_dashboard/target \
  --references config/mixed_requests_references.sql

.venv/bin/python scripts/author_visual_dashboard.py --dashboard outputs/mixed_dashboard/target

.venv/bin/python scripts/qualify_mixed_dashboard.py chart-check \
  --model outputs/mixed_dashboard/model_v2 --dashboard outputs/mixed_dashboard/target \
  --references config/mixed_requests_references.sql \
  --tableau-manifest outputs/mixed_dashboard/tableau_verified/export_manifest.json --publish
```

Omit `--commit` for an offline model delta preview. With an original baseline and a fresh work directory, omit the previous-extension and replacement flags to add the final metrics directly. For the source evidence, open the exact workbook in Tableau Desktop, export each named worksheet crosstab, and record its SHA-256 and tolerance in the export manifest. Capture the dashboard in Presentation Mode to see all four tiles. [Tableau keyboard shortcuts](https://help.tableau.com/current/pro/desktop/en-us/shortcut.htm)

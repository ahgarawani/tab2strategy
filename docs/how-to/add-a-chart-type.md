# How to add a chart type

The dashboard-layout (zoned) route already has seven chart recipes, listed in [What the tool supports so far](../supported.md). There, a chart is recognized in `chart_shape` and named in `CHART_NAMES` (both in `adapters/translation/zoned_dashboard.py`), and built from its `GALLERY` entry in `adapters/strategy/zoned_library_ui.py`. A new recipe must also be added to `ITEMS` in `interfaces/supported.py`; a test fails until it is, and until `docs/supported.md` is regenerated with `./migrate supported --markdown > docs/supported.md`.

The older single-chart route migrates one chart type: a **horizontal bar**. The rest of this guide covers that route. It shows every place a chart type is decided, so you can add another one, such as a vertical bar. It is a larger change than adding a calculation, because the chart is built by driving the Strategy Library editor and must be checked against a real Strategy environment. Plan for a few days, with access to a development Strategy project.

Read first: [Code walkthrough](../code-walkthrough.md) (steps 4 and 6) and [decision 9](../decisions.md#9-author-charts-by-driving-the-library-editor-in-a-browser) on why charts are built in the editor.

## Where a chart type is decided

```mermaid
flowchart LR
    T["Tableau worksheet<br/>mark type + shelves"] --> A["1. Accept the source<br/>dashboard_translation.py<br/>mosaic_visual.py"]
    A --> B["2. Name the target visual<br/>domain/visual_ir.py GALLERY"]
    B --> C["3. Allow it on the route<br/>stage_plans.py preview_dashboard"]
    C --> D["4. Build it in the editor<br/>author_visual_dashboard.py<br/>library_ui.py"]
    D --> E["5. Check the saved chart<br/>reconcile_dashboard.py"]
```

| Step | File | Today's rule |
| --- | --- | --- |
| 1. Accept the source worksheet | [`adapters/translation/dashboard_translation.py`](../../stc_migration/adapters/translation/dashboard_translation.py) (`plan_visual_dashboard`) and [`adapters/strategy/mosaic_visual.py`](../../stc_migration/adapters/strategy/mosaic_visual.py) | Only mark types `Bar` or `Automatic`; no sorts, extra encodings or filters. The plan sets `"visualization": "horizontal_bar"`. |
| 2. Name the target visual | [`domain/visual_ir.py`](../../stc_migration/domain/visual_ir.py), `GALLERY` | Maps a visual key to the Library gallery tab and button: `"horizontal_bar": ("Bar", "Horizontal Bar Chart", ...)`. `vertical_bar`, `pie` and `grid` already have entries but are not qualified. |
| 3. Allow it on the route | [`adapters/execution/stage_plans.py`](../../stc_migration/adapters/execution/stage_plans.py), `preview_dashboard` | Refuses anything but `horizontal_bar`. |
| 4. Build it in the editor | [`adapters/workers/author_visual_dashboard.py`](../../stc_migration/adapters/workers/author_visual_dashboard.py), helpers in [`adapters/strategy/library_ui.py`](../../stc_migration/adapters/strategy/library_ui.py) | Recorded steps such as `step("horizontal_bar")`: open "Change Visualization", choose the **Bar** tab, click **Horizontal Bar Chart**, then check the chart's `aria-roledescription`. |
| 5. Check the saved chart | [`application/reconcile_dashboard.py`](../../stc_migration/application/reconcile_dashboard.py) | Reopens the saved dashboard, reads the chart's values and compares them with the references. |

## Steps

### 1. Start from a real workbook

Build a small workbook in Tableau Desktop on the local warehouse, for example a vertical bar of `COUNT([unique_key])` by agency on `migration_contract.nyc311_100`. Save it under `examples/` only if it is synthetic. Export its crosstab for the [validation profile](add-a-validation-profile.md).

### 2. Recognize it in the source

In `plan_visual_dashboard` and `mosaic_visual.py`, decide from the IR worksheet (mark types, which fields are on Rows and Columns) when the source is your new chart, and set `"visualization"` to its key. Anything you do not fully understand must still raise an error: the tool never guesses ([decision 1](../decisions.md#1-fixed-rules-no-ai-no-guessing)).

Add an offline test with your workbook that checks the plan's `visualization`, and one that checks an unsupported variation is refused. See [Write a test](write-a-test.md).

### 3. Name it and allow it

Check its `GALLERY` entry in `domain/visual_ir.py`: the tab and button names must match the Library editor exactly. Then relax the `horizontal_bar` check in `preview_dashboard` to accept your key.

### 4. Teach the editor automation

In `author_visual_dashboard.py`, the steps after `step("horizontal_bar")` choose the chart in the gallery. Make that choice use the `GALLERY` entry for the planned visual, and check the role description the editor gives the new chart.

Develop this against a **development** Strategy project: it creates real objects. Playwright's trace and the stage log (`./migrate inspect <run> logs --stage visual`) show each step. Record the editor version you tested in the change description.

### 5. Qualify it

The [migration policy](../migration-policy.md) requires evidence before a pattern counts as supported:

1. Run your example end to end: `./migrate plan …`, then `./migrate run …`.
2. Confirm `dashboard-check` passes, and open the saved dashboard in the Library to look at it.
3. Keep the run's `dashboard/visual-recipe.json` and `dashboard/validation/` with the change.
4. Add the chart to "What is supported today" in [Concepts](../concepts.md#what-is-supported-today), and update [Gaps and next steps](../roadmap.md).

### 6. Check and submit

Run `./dev check`, then follow the [development guide](../development.md#4-commit-and-share).

## Common problems

- **The editor changed.** Gallery names or menus differ in another Strategy version. Keep names in `GALLERY` and the selectors in `library_ui.py`, not scattered through the worker.
- **A chart type needs other data.** Pie charts and grids may need different metrics or attributes on the template. Change the plan in step 2, not the editor automation.
- **Mark colours, sorts and filters** are separate features. Add them as their own rules after the chart type works.

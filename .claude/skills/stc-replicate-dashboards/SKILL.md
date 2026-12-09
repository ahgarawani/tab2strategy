---
name: stc-replicate-dashboards
description: Rebuild a Tableau workbook's dashboards in Strategy's visualization layer like-for-like, letting the deterministic zoned route do every chart it has a recipe for, building the rest by driving the Strategy Library editor, checking every number, and capturing each new chart pattern as a recipe (code and tests) so the pipeline can do it alone next time. Use after the workbook's Mosaic models are in place.
---

# Replicate dashboards in Strategy

The zoned route rebuilds dashboards deterministically from recipes (`./migrate supported`, area *Chart* and *Dashboard*). This skill covers the rest: it builds what no recipe covers yet, and turns what it learned into new recipes.

**This writes to Strategy.** Ask before each write, naming host and project (`./migrate doctor --live`). Never press Enter on a plan preview in the TUI without the user's go-ahead.

## 0. Skip what is already built

Read `./migrate progress` and `outputs/agent_runs/<workbook>-*/created.json`. A dashboard the pipeline finished, or one already agent-built and checked, is not built again; one partly built is continued from its recorded objects. Rerun a zoned run under its existing name to resume it from its journal.

## 1. Let the pipeline do what it can

```bash
./migrate assess --source "inputs/WORKBOOK.twbx"          # each dashboard's route and blockers
./migrate plan-zoned --source … --dashboard "NAME" --name PLAN   # offline preview of one dashboard
./migrate plan-zoned … --partial                          # the charts recipes cover; the rest listed
./migrate run-zoned PLAN                                  # writes: build and check that plan
./migrate run-workbook --source … --zoned --name RUN      # writes: every eligible dashboard
```

When a dashboard mixes covered and uncovered sheets, plan it with `--partial`: the pipeline builds and checks every chart a recipe covers, and the plan's `omitted` list names each sheet or object left out and why. Build those in step 3 on the same dashboard, so the result is one dashboard.

Dashboards that finish are **deterministic** results. For each one that goes to review, note the exact reason: it tells you which chart, metric or control is missing. A missing metric is a model problem (`stc-translate-calculations`, `stc-model-schema-in-mosaic`), not a chart problem: fix that first and rerun.

## 2. Study the Tableau original

For each remaining dashboard, read it from the workbook (`./migrate inspect`, `./migrate show ID`, or the `.twb` XML): its zones and sizes, each worksheet's mark type, rows, columns, colour, size, label, tooltip, sort, filters and actions; parameters and their controls; titles and text. Get Tableau's numbers for each worksheet (`stc-capture-tableau-readings`). If the user can, ask for a screenshot of the dashboard in Tableau Desktop: like-for-like is judged against it.

## 3. Build in Strategy

Start from a copy of the blank template (`STRATEGY_DASHBOARD_TEMPLATE_ID`), save it in the user's *My Objects*, and name it after the Tableau dashboard with a suffix the user agrees to (such as `(agent)`), so it is never mistaken for a pipeline result.

Build it in the Strategy Library editor in a browser: one tab, reuse it, close it when done. Learn the editor from the existing automation before improvising: `stc_migration/adapters/strategy/zoned_library_ui.py` (`GALLERY` and the steps for each recipe) and `docs/how-to/add-a-chart-type.md`. Match layout, chart types, fields, sorting, colours, titles, filters and actions as closely as Strategy allows; write down every difference you cannot remove.

Record each Strategy object you create (ID, type, name) in `outputs/agent_runs/<workbook>/created.json`.

## 4. Check it

- **Numbers:** every visualization's values against the Tableau readings, and against warehouse SQL for the same grouping. Both must match. Without Tableau readings, say "matches the warehouse; Tableau parity pending".
- **Interactions:** each filter, selection and action, in Strategy, changes what Tableau's would.
- **Look:** a screenshot of the Strategy dashboard beside the Tableau one; `./migrate parity` compares equal-size screenshots.

## 5. Capture recipes

For each chart or dashboard pattern you built that no recipe covers, make it deterministic: on a new branch, follow `docs/how-to/add-a-chart-type.md` — recognise it in `chart_shape`, name it in `CHART_NAMES`, add its `GALLERY` steps (what you just did in the editor), list it in `ITEMS` (`interfaces/supported.py`), regenerate `docs/supported.md`, and add tests. Run `./dev check`. Ask before committing; never push to the default branch. Qualify it by running the pipeline on the same dashboard: if it now finishes on its own, the recipe works.

A recipe captured from a dashboard checked only against the warehouse is marked as such in its commit and in the report; it stays a candidate until Tableau readings confirm it.

## Report

Per dashboard: **deterministic** (pipeline), **agent-built** (with its object IDs and known differences), or **not migrated** (why). Per new recipe: the branch, its tests, and which dashboards the pipeline will now do alone.

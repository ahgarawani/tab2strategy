---
name: stc-migrate-workbook
description: Migrate a whole Tableau workbook (.twb or .twbx) to Strategy, relying on the deterministic pipeline wherever it can and calling the other stc- skills only for the gaps, then write a report that separates what the pipeline did, what needed agent help, and what was not migrated, and which parts future runs will do without an agent. Use when someone asks to migrate, try out or convert a workbook end to end.
---

# Migrate a whole workbook

The pipeline is deterministic and is the default for everything. Agent help is a **temporary exception** (`docs/decisions.md`, decision 1): it fills gaps, and everything it learns is captured as translations, recipes or model specs so the next run needs it less.

Read `AGENTS.md` first. Ask before every write to Strategy, naming host and project.

## Plan

1. `./migrate doctor --live` (stop if it is not OK; `stc-setup-instance` helps).
2. Place the workbook in `inputs/` and `./migrate sync`.
3. `./migrate assess --source "inputs/WORKBOOK"` for the dashboards and their blockers. Show the user the plan: which steps are deterministic, which need agent help, which writes happen where. Agree on it before any write.

## Run, in this order

| Step | Deterministic | Agent help for the gaps |
| --- | --- | --- |
| Data | `import-extract` for a .twbx with extracts | `stc-import-workbook-data` (joins, odd types) |
| Tableau's numbers | `tableau-readings` from Tableau Desktop's log | `stc-capture-tableau-readings` (reading values; gentle computer use) |
| Models | `models --apply` (single tables, supported rules, saved translations) | `stc-model-schema-in-mosaic`, `stc-translate-calculations` |
| Dashboards | `run-workbook --zoned` (recipes) | `stc-replicate-dashboards` |
| Failures | `debug`, `inspect` | `stc-diagnose-run` |

After each agent step, rerun the deterministic command: the point of a translation, recipe or spec is that the pipeline now does more on its own. Keep a list as you go of every Strategy object created, by whom (pipeline or agent).

## Report

Write `outputs/agent_runs/<workbook>-<YYYYMMDD>/report.md` and `report.json` using [the template](references/report-template.md), then show the user the summary. It must state plainly:

1. **Done by the deterministic pipeline**: tables, models, metrics, dashboards, with run names.
2. **Done with agent help**: each item, what the agent did, how it was checked (Tableau readings, warehouse only), and the Strategy object IDs.
3. **Not migrated**: each item and why (no route yet, parameter, table calculation, user declined a write, …).
4. **Not validated against Tableau**: everything checked only against the warehouse, and every provisional translation.
5. **What the pipeline gains for next time**: each translation saved (`rules/metric_translations.json`), recipe added (branch), and model spec written (`outputs/mosaic_specs/`), with what will no longer need an agent; and the gaps that still will, mapped to `docs/roadmap.md`.

Be exact and do not round up: "3 of 7 dashboards fully migrated; 2 agent-built with listed differences; 2 not migrated" is the right tone.

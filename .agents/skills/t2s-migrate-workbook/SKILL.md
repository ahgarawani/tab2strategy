---
name: t2s-migrate-workbook
description: Migrate a whole Tableau workbook (.twb or .twbx) to Strategy, relying on the deterministic pipeline wherever it can and calling the other t2s- skills only for the gaps, then write a report that separates what the pipeline did, what needed agent help, and what was not migrated, and which parts future runs will do without an agent. Use when someone asks to migrate, try out or convert a workbook end to end.
---

# Migrate a whole workbook

The pipeline is deterministic and is the default for everything. Agent help is a **temporary exception** (`docs/decisions.md`, decision 1): it fills gaps, and everything it learns is captured as translations, recipes or model specs so the next run needs it less.

Read `AGENTS.md` first. Ask before every write to Strategy, naming host and project.

## First: find what is already done, and skip it

A migration is often resumed. Before planning, collect what exists, and do not redo it:

| Already done | Where it shows | The command's own behaviour |
| --- | --- | --- |
| Data imported | `outputs/warehouse/databases.json` (`loaded`, `source_sha256`), `import-extract` preview | `--apply` skips the same workbook; reloads only if the database is gone; stops if the workbook changed |
| Strategy datasource | `databases.json` (`datasource_id`) | `--datasource` skips it |
| Tableau's readings | `outputs/tableau_readings/<workbook>/readings.json` | `tableau-readings` skips logs it has read (`--refresh` to replay) |
| Translations | `./migrate translations` | models use them; `translate` lists what is left |
| Models | `./migrate models --source …` (states: done, partly created, attributes only) | `--apply` continues partly created models and skips done ones. For a big table (over a few hundred thousand rows) ask whether to use `--serve-mode live`: an in-memory load runs at about 200 rows a second, twice. For a .twbx with extract data, `--serve-mode upload` sends the extract straight to Strategy in minutes (records in `outputs/uploads/`), but as a dataset without the calculated metrics, which the dashboard routes cannot use yet |
| Dashboards | `./migrate progress`, `./migrate runs` | runs resume from their journals |
| Agent-built objects | `outputs/agent_runs/<workbook>-*/report.json` and `created.json`, `outputs/mosaic_specs/*/created.json` | — check before building anything again |

Start the report from the previous `report.json` when there is one, and say which steps were already done and skipped. Redo a step only when its input changed (the workbook's SHA-256, a newer log, a new translation) or the user asks.

## Plan

1. `./migrate doctor --live` (stop if it is not OK; `t2s-setup-instance` helps).
2. Place the workbook in `inputs/` and `./migrate sync`.
3. `./migrate assess --source "inputs/WORKBOOK"` for the dashboards and their blockers. Show the user the plan: which steps are deterministic, which need agent help, which writes happen where. Agree on it before any write.

## Run, in this order

| Step | Deterministic | Agent help for the gaps |
| --- | --- | --- |
| Data | `import-extract` for a .twbx with extracts | `t2s-import-workbook-data` (joins, odd types) |
| Tableau's numbers | `tableau-readings` from Tableau Desktop's log | `t2s-capture-tableau-readings` (reading values; gentle computer use) |
| Models | `models --apply` (single tables, supported rules, saved translations; attributes only when no metric converts yet) | `t2s-model-schema-in-mosaic`, `t2s-translate-calculations` |
| Dashboards | `run-workbook --zoned` (recipes) | `t2s-replicate-dashboards` |
| Failures | `debug`, `inspect` | `t2s-diagnose-run` |

After each agent step, rerun the deterministic command: the point of a translation, recipe or spec is that the pipeline now does more on its own. Keep a list as you go of every Strategy object created, by whom (pipeline or agent).

## Report

Write `outputs/agent_runs/<workbook>-<YYYYMMDD>/report.md` and `report.json` using [the template](references/report-template.md), then show the user the summary. It must state plainly:

1. **Done by the deterministic pipeline**: tables, models, metrics, dashboards, with run names.
2. **Done with agent help**: each item, what the agent did, how it was checked (Tableau readings, warehouse only), and the Strategy object IDs.
3. **Not migrated**: each item and why (no route yet, parameter, table calculation, user declined a write, …).
4. **Not validated against Tableau**: everything checked only against the warehouse, and every provisional translation.
5. **What the pipeline gains for next time**: each translation saved (`rules/metric_translations.json`), recipe added (branch), and model spec written (`outputs/mosaic_specs/`), with what will no longer need an agent; and the gaps that still will, mapped to `docs/roadmap.md`.

Be exact and do not round up: "3 of 7 dashboards fully migrated; 2 agent-built with listed differences; 2 not migrated" is the right tone.

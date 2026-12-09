---
name: t2s-capture-tableau-readings
description: Get the numbers Tableau itself shows for a workbook, without a Tableau Server, so translations, models and dashboards can be checked against Tableau rather than only against the warehouse. Replays the SQL Tableau Desktop logged; falls back to reading values in Tableau Desktop, by the user or carefully with computer use. Use before saving a calculation translation or accepting a replicated dashboard.
---

# Capture Tableau's readings

Checking Strategy against the warehouse only proves Strategy computes what our SQL says. Only Tableau's own numbers show that the SQL means what Tableau meant. There is no Tableau Server licence, so this skill gets them from Tableau Desktop.

Readings matter for permanence: **a translation or rule made without Tableau readings is provisional** (`--evidence none`). It may finish the current migration but never becomes a permanent rule.

## First: what is already captured

```bash
./migrate tableau-readings --source "inputs/NAME.twbx" --save
```

If these logs were already read, the command says so and skips the replay; use `outputs/tableau_readings/<workbook>/readings.json` as it is. Add `--refresh` only when the data changed. A workbook and its `(PostgreSQL)` copy share one readings file.

## Route 1: Tableau's query log (preferred)

Tableau Desktop logs every query it sends, with the workbook's name and the rows that came back. That SQL is Tableau's own compilation of the calculations. `./migrate tableau-readings` runs it again and checks each result has the row count Tableau logged:

- queries on an **extract** run on the workbook's own extract with Tableau's engine (the Hyper API): no import needed, nothing translated;
- queries on **PostgreSQL** run read-only on the same database.

This was confirmed on real Tableau Desktop 2026.3 logs: every logged query of the ENERGY accelerator replayed with Tableau's row count.

1. Without `--log`, the command reads `outputs/tableau_logs/` first (copies, for example from another machine), then Tableau Desktop's own `Documents/My Tableau Repository/Logs`: in the home folder on macOS and Linux, and from WSL in the Windows users' Documents folders, OneDrive included. It names the folder it read. If Tableau Desktop runs on another machine, ask the user to copy its Logs folder into `outputs/tableau_logs/`, rather than searching their disk. Never commit logs: they contain user and server names.
2. If the workbook is not in the logs yet, ask the user to open it in Tableau Desktop, the original `.twbx` is enough, and show **each dashboard and worksheet once**, including each parameter or filter state that matters. It takes a minute and needs no automation. Run the command again: new logs are read, already-read logs are skipped.
3. Replay and keep: the command above. `✓` means the replay returned the row count Tableau logged. `✗` means it did not: the data changed, or the query is not what Tableau displayed; do not use it. `?` means the log had no row count. "(uses today's date)" marks queries whose values change every day.
4. Use the readings: each query has `fields` (the workbook fields its columns hold, by caption), `sql` (how Tableau computed them) and `rows` (the values Tableau showed). Translations made from them use `--evidence tableau-log`.

Limits: table calculations (`RUNNING_*`, `WINDOW_*`, `INDEX`, `RANK`, percent of total), reference lines and anything Tableau computes after the query are not in the SQL. For those, use route 2. Queries are not linked to worksheets: match them by their fields.

## Route 2: read values in Tableau Desktop

When a value is not in the log, read it on screen: a single-number sheet, or a tooltip, or Worksheet > Export > Crosstab. Prefer that the **user** reads it and tells you. Translations made this way use `--evidence tableau-desktop`.

### With computer use: be gentle

Only if the user agrees, and only if they are not working in those windows. Before starting, warn them plainly:

> I am going to use Tableau Desktop on your screen for a few minutes. I will use the Tableau window that is already open if there is one, open at most one workbook, and close only what I opened. Please do not type while I work. Tableau Desktop uses a lot of memory; tell me to stop at any time.

Rules while working:
- **Reuse before opening.** Look for an open Tableau Desktop window first and use it. Never start a second Tableau instance.
- **One workbook at a time.** Open the workbook in the existing window (File > Open). Do not open each dashboard in a new window; switch tabs at the bottom instead.
- **No extra windows.** Avoid actions that spawn windows (data source pages, new workbooks, Tableau Public, browsers). If a dialog opens, close it before going on.
- **Close what you opened, when done:** the workbook you opened (without saving), and Tableau itself only if you started it. Leave everything else as it was.
- **Stop early** if a login prompt, licence dialog, crash or slow-down appears; tell the user.
- Read values from labels or tooltips; zoom screenshots rather than guessing digits. Write down the exact text Tableau shows, with its precision.

### When neither route is possible

Skip gracefully: say why (no Tableau Desktop, the user declined, the window could not be used), continue with warehouse-only checks, and mark everything that depends on it **provisional** (`--evidence none`). List it in the migration report under "not validated against Tableau".

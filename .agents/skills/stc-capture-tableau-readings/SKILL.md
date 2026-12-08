---
name: stc-capture-tableau-readings
description: Get the numbers Tableau itself shows for a workbook, without a Tableau Server, so translations, models and dashboards can be checked against Tableau rather than only against the warehouse. Replays the SQL Tableau Desktop logged; falls back to reading values in Tableau Desktop, by the user or carefully with computer use. Use before saving a calculation translation or accepting a replicated dashboard.
---

# Capture Tableau's readings

Checking Strategy against the warehouse only proves Strategy computes what our SQL says. Only Tableau's own numbers show that the SQL means what Tableau meant. There is no Tableau Server licence, so this skill gets them from Tableau Desktop.

Readings matter for permanence: **a translation or rule made without Tableau readings is provisional** (`--evidence none`). It may finish the current migration but never becomes a permanent rule.

## Route 1: Tableau's query log (preferred)

When Tableau Desktop draws a sheet from PostgreSQL, it writes the SQL it sends to its log. That SQL is Tableau's own compilation of the calculations. `./migrate tableau-readings` runs it again, read-only, on the same database, and checks each result has the row count Tableau logged.

1. The workbook must read PostgreSQL. For a `.twbx` with an extract, import it first (`stc-import-workbook-data`) and use the `(PostgreSQL)` copy.
2. Someone opens that copy in Tableau Desktop and shows **each dashboard and worksheet once**, including each parameter or filter state that matters. Prefer asking the user to do this; it takes a minute and needs no automation. The connection is `localhost`, port `PGHOST_PORT`, user `poc_tableau_ro`, password `TABLEAU_READER_PASSWORD` from `.env`.
3. Find the log: `Documents/My Tableau Repository/Logs/log.txt` on the machine running Tableau Desktop (from WSL, under `/mnt/c/Users/<user>/Documents/…`). Ask the user for the path rather than searching their disk.
4. Replay and keep:
   ```bash
   ./migrate tableau-readings --source "inputs/NAME (PostgreSQL).twbx" --log "/path/to/log.txt" --save
   ```
   `✓` means the replay returned the row count Tableau logged. `✗` means it did not: the data changed, or the query is not what Tableau displayed; do not use it. `?` means the log had no row count.
5. Use the readings from `outputs/tableau_readings/<workbook>/readings.json`: each query's SQL shows how Tableau computed a field (its column aliases name the field, such as `sum:days_to_complete:ok` or `usr:Calculation_123:ok`), and its rows are the values Tableau showed. Translations made from them use `--evidence tableau-log`.

Limits: table calculations (`RUNNING_*`, `WINDOW_*`, `INDEX`, `RANK`, percent of total), reference lines and anything Tableau computes after the query are not in the SQL. For those, use route 2. The log format is Tableau's and undocumented; if the command finds no queries in a log that should have them, report it and keep the log for the developers (never commit it: it can contain user and server names).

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

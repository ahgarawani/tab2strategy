# Operator guide: run and verify a migration

Use this guide for a named dashboard migration with your own workbook. The [tutorial](tutorial.md) walks through the same commands with the example. Planning and inspecting work offline. Running a deployment contacts Strategy and can create or change objects there.

## Prepare the source and references

For a first real run, use the supported `mosaic` pattern ([what is supported today](concepts.md#what-is-supported-today)).

1. Choose one PostgreSQL table that is already in a published Mosaic model on the configured Strategy datasource.
2. In Tableau, build a worksheet with a category on Rows, a `COUNT` of a text column on Columns (such as `COUNT([unique_key])`) and **Bar** as the mark.
3. Put only that worksheet on the dashboard.

The default route expects an unfiltered horizontal bar.

Save the workbook under `inputs/`. Export the worksheet from Tableau with **Worksheet → Copy → Crosstab**, keeping its header and values, and save it under `inputs/` as a tab-separated UTF-8 file.

The automatic reference profile (`--tableau-export`) covers a single direct `COUNT`. Every other case needs a reviewed [validation profile](how-to/add-a-validation-profile.md) with reference SQL, exports, metric aliases and tolerances.

## Plan offline

```bash
./migrate assess --source inputs/requests.twb
./migrate plan --source inputs/requests.twb --name requests \
  --tableau-export inputs/requests.tsv
./migrate inspect requests ir
./migrate inspect requests model-plan
./migrate inspect requests visual-plan
./migrate status requests
```

Review the physical source table, field identities, aggregation and selected dashboard. Use `--dashboard` to pick among several dashboards. A preview leaves target IDs unresolved.

- A run in `needs_reference` can take an export later: `./migrate configure requests --tableau-export inputs/requests.tsv`, or `--validation PROFILE.json`.
- For `needs_review`, inspect the exceptions, then correct the source or resolve the unsupported case. Use a new run name for revised inputs.
- `./migrate plan-zoned --partial` plans only the charts that recipes cover, and lists every other sheet or object in the plan's `omitted` list with the reason. Use it for a dashboard with maps, images, buttons or table calculations; build the omitted parts by hand or with the `t2s-replicate-dashboards` skill.
- `./migrate plan-zoned` exits with 0 when its plan is ready to run, 3 when it needs review and 2 on an error. A plan that needs review is saved as `outputs/zoned_runs/<name>/review.json` and doesn't use up the run name.

## Execute and reconcile

Configure the warehouse and Strategy connection in `.env` with `./dev env` (the [environment template](../.env.example) lists every setting). Confirm the Strategy project and the warehouse datasource ID. For Strategy Cloud, check that the SDS agent can reach the warehouse ([SDS setup](sds-setup.md)). Before running, make sure you have the genuine Tableau reference and you know which Strategy target will be written.

```bash
./migrate doctor --live
./migrate run requests --until model-check
./migrate inspect requests model
./migrate resume requests
./migrate inspect requests visual-recipe
./migrate inspect requests validation
```

The first execution verifies the existing model and reconciles its results. `resume` creates the target dashboard, authors the visual and checks the reopened object. Planning with `--no-publish` stops the verified dashboard being added to your Library; the target is still created during execution.

| Decision | Inspect |
| --- | --- |
| Is this the right model? | Match the configured Strategy datasource ID, physical schema and table. Then inspect the saved model ID. Schema onboarding is a separate operator action. |
| Are the values equivalent? | Compare the saved target query, the independent warehouse reference and the genuine Tableau export at the same grain, filters and tolerances. Check NULL groups and missing categories. |
| Was the visual saved correctly? | Inspect the saved dashboard and report IDs, the reopened chart bindings, the versioned visual recipe and the reconciliation report. |
| Can the result be accepted? | Record which checks passed. Layout, selectors, prompts, drilldown, user permissions and row-level security each need their own evidence when in scope. |

### Qualify zoned interactions with SQL

Use independent SQL to calculate the expected result for each state of the saved Strategy dashboard. Check the opening state in a fresh session. Then exercise the actual control, read its active value, confirm each intended visual changed as expected, and check that unrelated visuals stayed stable. Clear the selection and verify the restored results.

When Tableau saves one text member consistently across the targets of a chart action, the preview lists it as the opening selection. Check it: select another member, then clear the selection. The controlling chart should keep its unfiltered context while every target responds. For a dashboard with a parameter control, test every parameter value. Also change the parameter while a member is selected, then clear the member and verify the parameter keeps its selected value.

Record expected and actual group keys and values per visual, along with the selected controls. Keep Tableau parity pending until the same cases can be compared against a genuine Tableau reference. [Deferred reference capture](roadmap.md#independent-tableau-reference-capture)

## Import a packaged workbook's data

A `.twbx` built on a Tableau extract carries its data as `.hyper` files, which the pipeline cannot read. `./migrate import-extract` copies that data into a PostgreSQL database of its own, in the local warehouse, so that Tableau Desktop, the pipeline and Strategy Cloud read the same rows. Each workbook gets its own database, as if it were a separate data source. Both kinds of extract are read: an extract that is the workbook's connection, and the classic kind, an extract of another source (an Excel file, a database) stored beside it, which the copy replaces by one PostgreSQL table.

```bash
./migrate import-extract --source "inputs/Sales.twbx"              # preview: tables, columns, rows
./migrate import-extract --source "inputs/Sales.twbx" --apply      # create the database, write the copy
./migrate import-extract --source "inputs/Sales.twbx" --datasource # its Strategy datasource (writes)
```

- The preview lists the database (`wb_sales`), each table (`extract_data.<table>`) with its row count, and every column with its new name. Column names become plain (`Request ID` becomes `request_id`): the Mosaic rules need plain names.
- `--apply` creates the database, copies every row, gives the three read-only users access, and compares the row count and the number of values in every column with the extract (✓ per table). It writes `inputs/Sales (PostgreSQL).twbx`: the same workbook, reading the database instead of the extract, with every field renamed to its new column and its original name kept as the caption, so Tableau Desktop shows the same names. Running `--apply` again for the same workbook skips it (and only rewrites the copy if it is missing); if the database was deleted, it loads it again; if the workbook changed, it stops. `--replace` drops and reloads a database the tool created.
- `--datasource` creates the database's own Strategy datasource, `T2S_<database>_SDS`, through the SDS agent you already run ([SDS setup](sds-setup.md)), or skips it if it exists. It writes to Strategy.

From then on, work with the `(PostgreSQL)` copy. Every command on it uses its database and datasource automatically: the tool keeps the list in `outputs/warehouse/databases.json` and switches `PGDATABASE` and `STRATEGY_WAREHOUSE_DATASOURCE_ID` for that command only. In the TUI, select the `.twbx` on the **Workbooks** tab and press **I**.

To open the copy in Tableau Desktop, connect to `localhost`, port `PGHOST_PORT`, as `poc_tableau_ro` with `TABLEAU_READER_PASSWORD` from `.env`. Numbers can differ slightly from the extract where Tableau's extract engine and PostgreSQL disagree, for example text comparisons, which are often case-insensitive in extracts and case-sensitive in PostgreSQL.

## Capture Tableau's numbers

`./migrate tableau-readings` gets the numbers Tableau showed from Tableau Desktop's own log, without a Tableau Server. Open the workbook in Tableau Desktop and show each sheet once. Tableau logs every query it sends, with the workbook's name and the number of rows that came back, in `Documents/My Tableau Repository/Logs`. The command reads that folder where it is: on macOS and Linux in your Documents, and from WSL in the Windows Documents folders, OneDrive included. Copies in `outputs/tableau_logs/` come first, which is how logs from another machine are read; `--log` names any other log file or folder:

```bash
./migrate tableau-readings --source "inputs/Sales.twbx" --save
```

The queries are Tableau's own compilation of the calculations. The command runs them again and marks ✓ each one whose replay returned the row count Tableau logged:

- queries on an **extract** run on the workbook's own extract, with Tableau's engine (the Hyper API), so a packaged workbook needs no import and nothing is translated;
- queries on **PostgreSQL** run read-only on the same database, as `poc_tableau_ro`.

Each reading names the workbook fields its columns hold. `--save` keeps them in `outputs/tableau_readings/<workbook>/readings.json`, with Tableau's SQL and the values; a workbook and its `(PostgreSQL)` copy share it. Run again with the same logs and the command reports they were already read and skips the replay; `--refresh` replays anyway. Use the values as `--example` in a translation, with `--evidence tableau-log`.

Table calculations (running totals, percent of total) are computed by Tableau after the query and are not in the log; read those in Tableau Desktop. Queries marked "uses today's date" give different values each day. Never commit logs: they hold user and server names.

## Translate a calculation yourself

When `./migrate models` lists a calculation with **!** (*not converted*), no built-in rule covers it. You can record your own translation of that exact calculation. The tool then converts it wherever the same calculation appears, in any workbook, and checks its numbers like any other metric.

A translation has three parts, written with `{column}` for each warehouse column the calculation reads:

- **The Strategy formula**, as Mosaic should compute it.
- **A PostgreSQL expression** that computes the same number. It must be one expression over the table, not a query: no `SELECT`, semicolons, comments or quoted names.
- **Values read from Tableau**, at least one, so that the tool knows the SQL gives what Tableau shows, not just what you meant. `:60.5` is the value for the whole table, as a single-number sheet shows it. `priority=P1:59.4` is the value for one group. The SQL must give each value at the precision you typed it.

Start with the calculation's name. The tool lists the columns you may use:

```bash
./migrate translate --source WORKBOOK --metric "Mean resolution (hrs)"
```

Check your translation against the warehouse. This reads the warehouse and writes nothing:

```bash
./migrate translate --source WORKBOOK --metric "Mean resolution (hrs)" \
  --strategy "STRATEGY FORMULA" --sql "SQL EXPRESSION" --example ":60.5" --example "priority=P1:59.4"
```

When every example shows ✓, add `--reviewed-by "Your name" --reason "Why it is right" --save`. Say where the values came from with `--evidence`: `tableau-desktop` (the default: read in Tableau Desktop) or `tableau-log` (from [Tableau's log](#capture-tableaus-numbers)). With `--evidence none` and no examples, the translation is saved as **provisional**: models use it, but it is not a permanent rule until values from Tableau confirm it (remove it and save it again with examples). The translation goes into `rules/metric_translations.json`; commit that file to share it with the team. `./migrate models --apply` then creates the metric, and its numbers are compared with the warehouse group by group before the model counts as checked. `./migrate translations` lists the saved translations and `--remove ID` deletes one. In the TUI, press **F2** and choose *Translate a calculation yourself*.

Limits today:

- A translation matches only the same calculation text. A copy with other columns needs its own; reusable rules with placeholders are [the next step](roadmap.md#reusable-calculation-rules).
- Calculations that use a Tableau parameter, or read another calculation, cannot be translated yet.
- The examples are the only link to Tableau. Read them from Tableau itself, not from the warehouse: if the SQL and the Strategy formula share a mistake, only Tableau's values reveal it.

## Diagnose, resume or revise

| Situation | Action |
| --- | --- |
| A worker failed or execution was interrupted | `./migrate status requests`, then `./migrate inspect requests logs --stage visual --tail 80`, substituting the failing stage. Check saved target IDs and vendor outcomes before `resume`. |
| Inspect a stage boundary | `./migrate debug requests checkpoint` saves the current context, and `debug requests replay --stage model` reads a saved snapshot. Both are offline. `debug requests step` and `continue` **run the next stages for real**, so they can write to Strategy like `run`. |
| Repeat a comparison | `./migrate validate requests` queries the existing targets again. Rerunning one stage in the debugger invalidates later acceptance. Retries that write to the target need explicit `--allow-writes`. |
| Source changed or target retired | Create a new named plan for the revised inputs. To investigate from pinned snapshots, use `./migrate debug requests fork --name requests-investigation`. |
| Resolve an inventory finding | Run `./migrate sync`, `reviews` and `review-template ID --output outputs/decision.json`. Review the decision, then apply it with `review-apply --file outputs/decision.json`. |

Run files live in `outputs/runs/<name>/`. `./migrate artifacts requests` lists them, and `./migrate --json status requests` gives machine-readable status.

The mixed, SQL, workbook and zoned workflows have different prerequisites and stage sequences. Read the [route table](architecture.md#route-and-stage-selection) and the command's `--help` before choosing one. For error messages, see [Troubleshooting](troubleshooting.md).

## Change settings

All settings live in one file, `.env`, created by `./init` or `./dev env`. There is no second settings file. A variable exported in the shell still takes precedence for that session; the Settings tab and `./migrate doctor` say when one does.

- In the terminal screen (`./migrate`), open the **Settings** tab, select a setting and press **Enter**. The value is checked before it is saved, and the previous file is kept as `.env.backup`. Passwords are never shown, and are typed as dots. The warehouse settings are read-only there, because the warehouse was created with them.
- From the command line, `./migrate settings` lists every setting with passwords hidden. `./migrate settings STRATEGY_PROJECT_ID <value>` checks and saves one value, with the same rules and backup as the Settings tab. For a password, pipe it in with `--stdin` so it stays out of your shell history: `read -s P && printf %s "$P" | ./migrate settings STRATEGY_PASSWORD --stdin`. `--clear` empties a setting.
- `./dev env` walks through every setting with questions, and `./dev env --review` includes the warehouse settings.

To migrate into a different Strategy project, change the project ID, warehouse datasource ID and blank dashboard template ID on the Settings tab. Get the IDs from the project owner. A running operation keeps the values it started with, so the Settings tab refuses changes while one runs.

For the zoned route, the selected project must already contain the published Mosaic model with the exact table binding. Create the models with `./migrate models --source WORKBOOK`: it previews the models, metrics and comparison columns, and `--apply` creates, publishes and checks them, recording them under `outputs/mosaic/` ([Set up your own Strategy instance](own-instance.md#5-create-the-mosaic-models)). For models someone else created, copy their records (each model's `plan.json`, `deployment.json` and retained metric definitions) into `outputs/mosaic/` instead. The blank template must be in the same project and contain one Grid and zero datasets.

## Using the terminal screen

`./migrate` with no arguments opens a terminal screen with the same operations as the commands. Each form shows the equivalent command (F6), so you can repeat it in a script.

The tabs are **Overview**, **Workbooks**, **Runs**, **Reviews**, **Files**, **Supported**, **Settings**, **Checks** and **Help**. The Overview counts dashboards by status: Done, In progress, Ready to run, Needs attention and Not started. Press **Enter** on a status to list those dashboards. When a setting or part of the setup is missing, a line under the tabs says so: red when runs that write to Strategy would fail, yellow when only some work is limited (for example, the warehouse is not running). **F8** opens the **Checks** tab, which lists each problem, what it affects and how to fix it. `./migrate doctor` prints the same list, and commands that write to Strategy print the problems that would stop them before they start. The **Supported** tab lists the Mosaic metric rules and the chart and dashboard recipes the tool has so far, whether each has been checked in Strategy, and how many of your checked metrics or dashboards use it; `./migrate supported` prints the same, and [docs/supported.md](supported.md) has the full list. The **Help** tab starts with short guides and the words you will meet; topics for developers are folded into its last row.

Select a dashboard on the Workbooks tab, and the details pane shows the [seven migration steps](concepts.md#the-migration-steps) as a checklist: which are done, which one holds it up and why, and what to do next. Below the steps it lists the dashboard's metrics and charts, and says which the tool can rebuild on its own and which need a person. `./migrate progress "<dashboard>"` prints the same checklist, and `./migrate progress` lists every dashboard's status. Both read local files only.

| Key | Action |
| --- | --- |
| Tab / arrow keys | Move between pages and items |
| Enter | Open the selected item; in a form, edit the field |
| D | Raw data of the selected item |
| / | Filter the list (submit empty text to clear) |
| N | New plan |
| R | Refresh the current tab. On Workbooks, sync local workbooks and evidence |
| T | On Workbooks, show only one status |
| W | On a dashboard row in Workbooks, preview a zoned plan. On a workbook row, open the form to run eligible dashboards using native zoned plans |
| I | On a `.twbx` row in Workbooks, open the form to import its extract data (`./migrate import-extract`) |
| M | On a workbook row in Workbooks, open the form to preview, then create, its Mosaic models (`./migrate models`). *How Strategy gets the data* chooses in-memory, live or upload ([which to choose](own-instance.md#in-memory-live-or-uploaded)) |
| G | Run or resume the selected run. **Writes to Strategy**; a confirmation screen comes first |
| F2 | All operations, including debugging and tools |
| F3 | Output of the last operation |
| F5 / F6 | Submit a form / show its command line |
| F8 | Checks tab |
| ? / F1 | Keyboard help / Help tab |
| Esc | Back. On a main tab it asks before leaving |
| Q | Leave, when nothing is running |

To plan a zoned dashboard, open **Workbooks**, press **Enter** on the workbook, select its dashboard row and press **W**. Review the proposed binding and visuals. **Enter** on the preview writes to Strategy. **Esc** keeps the plan for later. If the model additions or dashboard controls still need qualification, the TUI lists the proposed changes in a read-only preview. Other missing rules or bindings appear as planning errors.

To migrate one worksheet, open its workbook and dashboard in **Workbooks**. Select the worksheet and press **W**. After you confirm the preview, the zoned route creates a private Strategy dashboard with one visual. Worksheet-level filter and sort requirements still apply. Dashboard actions are outside the standalone worksheet scope. Saved values are checked against PostgreSQL. Compare them with a genuine Tableau export before claiming parity.

To migrate a workbook, select its workbook row and press **W**. The form suggests a run name. Press **F5** or **Ctrl+G**. The confirmation shows the Strategy host, the project and the workbook's dashboards; press **Enter**, then type the run name to start. The TUI enables `run-workbook --zoned`. It runs eligible dashboards and reports the review reason for each unsupported page. Check **F3** for the outcome. Reuse the same run name to resume retained child plans. A saved dashboard whose native checks passed still needs independent Tableau parity evidence.

Known rough edges are listed in [Gaps and next steps](roadmap.md#the-terminal-screen-tui).

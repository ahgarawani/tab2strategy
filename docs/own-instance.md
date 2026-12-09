# Set up your own Strategy instance

This guide takes you from an empty Strategy project to migrated dashboards that you own end to end: your own warehouse, your own Strategy connection, your own Mosaic models. It is the way to learn the tool without touching anyone else's work. If you are joining a team's shared project instead, see [Join a team that is already set up](setup-windows.md#join-a-team-that-is-already-set-up).

Steps 2 to 6 create objects in **your** Strategy project. Check `STRATEGY_PROJECT_ID` before each one: `./migrate doctor --live` names the project it will use.

## What you need

| Piece | What it is | How you get it |
| --- | --- | --- |
| Strategy project and account | Where your models and dashboards go | From your Strategy administrator, or a Strategy Cloud trial |
| Warehouse | PostgreSQL with the demo and Telecom data | `./init` starts it ([Set up on Windows](setup-windows.md)) |
| SDS agent and datasource | How Strategy Cloud reads your warehouse | [SDS setup](sds-setup.md), then `tools/provision_strategy_sds.py` |
| Blank dashboard template | The dashboard every migrated page starts from | Created by hand in Library (step 4) |
| Mosaic models | One per warehouse table, holding the workbook's metrics | `./migrate models` (step 5) |

## 1. Set up this copy and sign in

```bash
./init
./dev env --only strategy   # Library address, project ID, user name and password
./init --live               # Strategy library and chart browser, then a read-only sign-in check
```

`./migrate doctor --live` must end with **OK** for *Live Strategy discovery*. If it says the account cannot see the project, it lists the projects it can see: copy the right ID into the Settings tab.

## 2. Connect Strategy to your warehouse

Follow [SDS setup](sds-setup.md) to start the SDS agent and register it in your Strategy environment. Put its ID and name on the Settings tab (`STRATEGY_SDS_AGENT_ID`, `STRATEGY_SDS_AGENT_NAME`). Then create the datasource:

```bash
.venv/bin/python tools/provision_strategy_sds.py
```

It creates (or reuses) the Strategy datasource that reaches your warehouse through SDS, and writes its ID into `.env` as `STRATEGY_WAREHOUSE_DATASOURCE_ID`. One SDS agent runs per machine; `tools/start_sds.sh` refuses to start a second one.

## 3. Add your workbooks

Copy the `.twb` or `.twbx` files into `inputs/`, then press **R** on the Workbooks tab, or run `./migrate sync`. Models can be created only for workbooks that read PostgreSQL tables directly. For a workbook built on an extract, [import its data](operations.md#import-a-packaged-workbooks-data) first and use the `(PostgreSQL)` copy it writes.

## 4. Create the blank dashboard template

In Strategy Library, in your project, create a new dashboard with **one empty Grid visualization and no datasets**, and save it. Copy its ID (from the address bar when it is open) into `STRATEGY_DASHBOARD_TEMPLATE_ID` on the Settings tab. Every migrated dashboard starts as a copy of it.

## 5. Create the Mosaic models

Preview first. This reads the workbook, `.env` and your warehouse, and contacts nothing else:

```bash
./migrate models --source "inputs/Telecom Operations Review.twb"
```

In the TUI, select the workbook on the **Workbooks** tab and press **M**. For each warehouse table the workbook reads, the preview lists:

- the columns that become attributes;
- each calculation that becomes a metric (✓), and each one that cannot be converted yet (!). See [What the tool supports so far](supported.md). You can [translate](operations.md#translate-a-calculation-yourself) a calculation marked ! yourself;
- the two columns the numbers will be compared by. These are the columns the dashboards group by, skipping any with empty values. Choose others with `--table SCHEMA.TABLE --group COLUMN --group COLUMN`.

Then create them:

```bash
./migrate models --source "inputs/Telecom Operations Review.twb" --apply
```

For each table it creates a Mosaic model with the attributes, publishes it, adds the metrics, publishes again, and compares every metric's numbers with your warehouse, group by group. The records go to `outputs/mosaic/<workbook>_onboarding/` (the model) and `outputs/mosaic/<workbook>/` (the metrics and their check); logs are in `outputs/mosaic/<workbook>/logs/`. If a table stops, fix the cause and run the same command again: it continues from the records. A table that already has a model on your datasource is refused rather than duplicated.

### In memory, live or uploaded

Each workbook's data can be served one of three ways. Choose with `--serve-mode` when you first apply:

| | `in-memory` (the default) | `live` | `upload` (a .twbx with extract data) |
| --- | --- | --- | --- |
| What Strategy gets | A Mosaic model with the workbook's metrics | The same Mosaic model | A dataset of the extract's columns, without the workbook's calculated fields |
| How | Strategy loads the whole table from your warehouse, and loads it again when metrics are added | Strategy sends SQL to your warehouse for every dashboard query | The tool reads the extract inside the .twbx and sends its rows straight to Strategy over HTTPS: no warehouse, no SDS agent |
| Ready | After the load: about 200 rows a second through SDS, so 1.5 million rows take about 2 hours, twice | In minutes | In minutes: 1.5 million rows took about 6 |
| Dashboards | Fast, and they work while the warehouse is off | Each click is a round trip to the warehouse, which must be reachable; many charts at once can run out of SDS connections | Fast, and they work while this machine is off |
| Checked against | The warehouse | The warehouse | The extract: totals grouped by its category columns |
| Use for | Dashboards people use day to day | Big tables, and checking a migration quickly | Extract workbooks, especially big ones; the data as Tableau had it, without a warehouse |

```bash
./migrate models --source "inputs/Big Workbook.twbx" --serve-mode live --apply
```

The mode is recorded in each table's plan, and later runs keep it. To change the mode of a model that was already started, create a new one under another `--folder`. Either way, every metric is compared with the warehouse before the model counts as checked. The metric rules were first checked on in-memory models; a live model is checked by that same comparison.

In the terminal screen, press **M** on a workbook and change *How Strategy gets the data*. On the command line, an upload is previewed and applied the same way:

```bash
./migrate models --source "inputs/Store Supply Chain - Keyrus.twbx" --serve-mode upload
./migrate models --source "inputs/Store Supply Chain - Keyrus.twbx" --serve-mode upload --apply
```

Its records are under `outputs/uploads/<workbook>/<table>/`: the plan, `upload.json` (the dataset ID) and `reconciliation.json`. A rerun only checks a dataset whose rows went, and sends the rows again into one whose upload stopped. Numbers become metrics, except latitude and longitude, which stay attributes; `--group COLUMN` chooses the text columns totals are compared by. An uploaded dataset is not a Mosaic model, so the dashboard routes, which need one, do not use it yet: Strategy's public API cannot yet build a Mosaic model from an uploaded file ([roadmap](roadmap.md#uploaded-data-in-mosaic)).

The **Supported** tab's *In your work* column then counts your metrics, and the warning about missing Mosaic models goes away.

## 6. Migrate dashboards

On the **Workbooks** tab, open the workbook, select a dashboard and press **W** for a preview, then **Enter** to create it. Or select the workbook and press **W** to run every eligible dashboard. See [Using the terminal screen](operations.md#using-the-terminal-screen).

## Starting again

Your Strategy objects stay until you remove them. To retire what you created, list the exact object IDs in a reviewed plan and run `tools/cleanup_demo_estate.py --plan FILE` ([tools](../tools/README.md)). Delete the matching folders under `outputs/` afterwards, so the tool does not look for objects that no longer exist.

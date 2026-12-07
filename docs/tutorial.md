# Tutorial: your first migration

This walks through one migration with the example workbook in `examples/requests/`. Parts 1 and 2 are offline and safe. Part 3 creates real objects in Strategy and needs access and approval.

You need a working setup ([Set up on Windows](setup-windows.md)). Run every command from the project folder in the Ubuntu terminal. Read [Concepts](concepts.md) first if words like *run*, *IR* or *validation profile* are new.

## The example

`examples/requests/requests.twb` is a small synthetic Tableau workbook. It has one dashboard, **Mosaic Requests**, holding one horizontal bar chart: **Requests by Agency**. The chart counts service requests per agency with this calculation:

```
Requests = COUNT([unique_key])
```

The data is the table `migration_contract.nyc311_100` in the local warehouse: 100 public NYC 311 service requests plus five deliberate trap rows.

- Two rows repeat an existing `unique_key`. `COUNT` must keep them.
- Two rows have a NULL `unique_key`. `COUNT` must skip them, so agency `__COUNT_NULL__` shows 0.
- One row sits in an extra agency, `__COUNT_OTHER__`.

A migration that confuses `COUNT` with `COUNT(DISTINCT …)`, or counts rows instead of keys, gets different numbers. The comparison then catches it.

`examples/requests/requests_by_agency.tsv` is a genuine export of that chart from Tableau Desktop. Tableau left the measure column's header **empty**, so the header row is `Agency` followed by an empty cell. The validation profile must match that exactly (see [step 3 of the how-to](how-to/add-a-validation-profile.md#steps)).

```
Agency            (empty header)
__COUNT_NULL__    0
__COUNT_OTHER__   1
DFTA              1
DOB               6
DOT               29
DSNY              42
EDC               3
HPD               2
NYPD              19
```

## Part 1: plan offline

### Assess the workbook

```bash
./migrate assess --source examples/requests/requests.twb
```

`assess` lists every dashboard and says which routes could migrate it. For **Mosaic Requests**, the `mosaic` route says *Needs Tableau reference*: the rules matched, and only the reference values are missing. The `sql` route rejects it because that route expects two charts. That is normal: each route has its own requirements.

The rest of the output is a summary, not an error:

- **Planning blockers by dashboard count** totals the reasons routes were rejected across all dashboards. Here that is only the `sql` route's two-chart rule.
- **Mixed route evaluation requires a mixed validation profile** means the `mixed` route was not assessed, because it needs a profile you would supply.

### Create a plan

```bash
./migrate plan --source examples/requests/requests.twb --name requests-tutorial \
  --validation examples/requests/validation.json
```

This creates the run `requests-tutorial`. It copies the workbook, extracts its contents, compiles the plans and pins the references. Pinning records a fingerprint of each file, so later edits to them are detected. The result is **Ready to deploy**, followed by the list of stages still to run. Nothing has been created in Strategy.

> The output ends with `Next: ./migrate run requests-tutorial`. **Don't run that now.** It is a live command that creates objects in Strategy. Part 3 covers it.

Run names are unique. Running the same `plan` command again fails with *Run 'requests-tutorial' already exists*. To start over, choose a new `--name`, or delete the folder `outputs/runs/requests-tutorial/`. The message also suggests `resume`, but that continues a *live* run and is not what you want here.

Open `examples/requests/validation.json` to see what will be compared:

- `source_table` and `group_column` say what is grouped: `migration_contract.nyc311_100` by `agency`.
- `reference_sql_file` gives the independent warehouse query.
- `metric_columns` links the Strategy metric caption `Requests` to the SQL column `requests`.
- `tableau_exports` names the Tableau export and its exact header.
- `absolute_tolerances` sets the allowed difference, here `0`.

The [how-to](how-to/add-a-validation-profile.md) describes every field.

### Inspect what the tool understood

```bash
./migrate inspect requests-tutorial ir           # the extracted workbook
./migrate inspect requests-tutorial model-plan   # attributes and metrics for Mosaic
./migrate inspect requests-tutorial visual-plan  # the chart to build
./migrate status requests-tutorial               # stages and their state
./migrate artifacts requests-tutorial            # every file the run keeps
```

Things to check in the IR:

- `sources[0].table` is `migration_contract.nyc311_100`, the physical table.
- The `Requests` field has `"formula": "COUNT([unique_key])"` and a dependency on the `unique_key` field.
- Every field has a stable `id` such as `field:c686…`. Later files refer to fields by this ID, not by caption.

In the model plan, `unique_key`, `agency` and the other columns become attributes named `src_<column>`, and `Requests` becomes a metric. The plan's own `datasource_id` and `folder_id` are all zeros. Strategy IDs are filled in only during a live run.

`./migrate inspect requests-tutorial exceptions` also lists the worksheet as *Visual authoring adapter not implemented* and the dashboard as *Persistent dashboard creation interface not verified*. Those entries come from the offline semantic compiler, which never builds visuals. The route's later stages do the chart and dashboard work, so these entries are expected for every run.

### Try the exercises

`examples/exercises/` has two more workbooks over the same table.

```bash
./migrate plan --source examples/exercises/double_requests.twb --name double-requests
./migrate inspect double-requests exceptions
```

The plan stops with *Dashboard metric has no verified aggregate rule*. Its chart uses `COUNT([unique_key]) * 2`, and no rule converts arithmetic on an aggregate. The `exceptions` file lists the calculation as `manual_review` with the reason. This is the tool refusing to guess. To support such a formula, see [Support a new calculation](how-to/support-a-new-calculation.md).

```bash
./migrate plan --source examples/exercises/categorized_requests.twb --name categorized
./migrate status categorized
```

This one is supported, so it reaches **Needs Tableau reference**. No genuine export exists for it yet. If you have Tableau Desktop, make one:

1. Start the warehouse (`./dev warehouse`) and open `categorized_requests.twb` in Tableau Desktop.
2. On the chart's worksheet, choose **Worksheet → Copy → Crosstab**.
3. Paste into a text editor and save as a tab-separated UTF-8 file, for example `inputs/categorized.tsv`.
4. Attach it:

   ```bash
   ./migrate configure categorized --tableau-export inputs/categorized.tsv
   ```

`--tableau-export` builds a validation profile automatically. It only works for a single direct `COUNT` like this one. Everything else needs `--validation` with a profile you write.

## Part 2: check the reference yourself

With the warehouse running, run the reference query by hand and compare it with the export above:

```bash
docker compose exec -T warehouse psql -U poc_owner -d stc_poc < examples/requests/reference.sql
```

You should get the same nine agencies and counts. During a live run, the tool does the same query through the read-only `poc_migration_ro` user. It then adds a third column: what Strategy returns.

## Part 3: run it against Strategy

> **This creates objects in the configured Strategy environment.** Do it only with access to a development project, a configured `.env` and agreement from the project owner. Check `STRATEGY_PROJECT_ID` and `STRATEGY_WAREHOUSE_DATASOURCE_ID` first.

You also need a published Mosaic model on that datasource that contains `migration_contract.nyc311_100`. The default route reuses an existing model; it never creates one.

Ask the project owner whether such a model exists in your development project. Adding a table to a model is a deliberate operator step. It is done in Strategy's Mosaic Studio, or with the onboarding worker `python -m stc_migration.interfaces.commands.onboard_mosaic_table --source WORKBOOK --table SCHEMA.TABLE --output FOLDER`, which creates objects in Strategy. It is not part of the tutorial.

```bash
./dev setup --live
./migrate doctor --live
./migrate run requests-tutorial --until model-check
./migrate inspect requests-tutorial model
./migrate resume requests-tutorial
./migrate inspect requests-tutorial validation
```

- `--until model-check` stops after the model has been found and its numbers reconciled. Nothing visible has been created yet. `--until` takes a stage key; the [stage table](concepts.md#stages-and-their-keys) maps keys to the names `status` shows.
- `resume` creates the dashboard, authors the bar chart in the Library editor, reopens the saved chart and reconciles its values.
- `inspect … validation` shows the three-way comparison per agency.

If a stage fails, `./migrate status requests-tutorial` names it. `./migrate inspect requests-tutorial logs --stage <stage> --tail 80` shows why. The [operator guide](operations.md#diagnose-resume-or-revise) covers recovery.

## Clean up

Offline runs are just folders. Delete `outputs/runs/requests-tutorial/` and the other tutorial runs when you no longer need them. Objects created in Strategy by Part 3 stay there until they are retired. The project owner retires them with `tools/cleanup_demo_estate.py` from a reviewed plan that lists exact object IDs.

## Next

- [Operator guide](operations.md): the full command workflow for real migrations.
- [Development guide](development.md): change the code and run the tests.

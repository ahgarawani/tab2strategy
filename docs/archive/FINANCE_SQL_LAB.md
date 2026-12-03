# Archived Finance SQL exercise

Historical report-local SQL route. This is not the current required-Mosaic exercise.

## 5. Hands-on lab: your Tableau dashboard to Strategy

### 5.1 Goal, time and prerequisites

Allow roughly 60–90 minutes for a first attempt, excluding installation or service
troubleshooting. Build **Finance Lab**, containing:

- **Revenue by Channel**: `SUM([billed_amount])`.
- **Invoices by Channel**: `COUNT([invoice_id])`.

Both will be horizontal bars with the same Channel grouping. This intentionally
small contract teaches the entire dashboard path before introducing unsupported
features.

You need the existing Tableau trial, authenticated Strategy trial, ignored `.env`,
running PostgreSQL warehouse and working SDS datasource. Do not replace the current
`.env` with `.env.example`: that would erase working configuration. Credentials are
read from `.env`; the guide never needs you to paste them into a shell command.

**All terminal commands below run in Ubuntu/WSL, from the project root.** Tableau
steps run in Windows Desktop. `inputs` and `outputs` are directories inside the
same project visible from Windows. Use Explorer to save into that actual folder.
Commands use `.venv/bin/python`, so activating the environment is optional.

Check the local warehouse and configured target:

```bash
docker compose ps warehouse
.venv/bin/python scripts/strategy_preflight.py
```

If the warehouse is stopped, start the existing service:

```bash
docker compose up -d warehouse
```

Do not re-provision or reset the database for this exercise. Check the existing
SDS container in Docker Desktop if cloud queries cannot reach PostgreSQL. A
successful login/preflight alone does not prove that SDS can query the warehouse.

If optional dependencies are missing, install them into the existing environment:

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt -r service/requirements-ui.txt
.venv/bin/python -m playwright install chromium --only-shell
```

The current integration scripts run in the host virtual environment; their Docker
packaging is incomplete. They were qualified against Strategy build
11.6.1000.01589. A different release may need adapter changes.

**Checkpoint:** the warehouse is healthy, Tableau opens, and Strategy login works.
Do not proceed to chart authoring while those foundations are failing.

### 5.2 Connect Tableau to one existing physical table

For a new workbook, select PostgreSQL as the data connection and use:

| Setting | Value |
|---|---|
| Server | `localhost` |
| Port | Existing `PGHOST_PORT` from `.env` (normally `54329`) |
| Database | Existing `PGDATABASE` (normally `stc_poc`) |
| User | `poc_tableau_ro` |
| Password | Existing `TABLEAU_READER_PASSWORD` from `.env` |
| Table | `billing.invoice_payments` |
| Connection mode | Live |

Use only that table. Do not add CRM, joins, relationships to another table,
custom SQL, an extract, parameters or datasource filters in this first lab.
A single-table logical wrapper created normally by Tableau is expected; an extra
related table is outside this exercise's contract.

If you prefer to reuse a known working connection, open
`outputs/source_native_v6/sources/finance_commercial.twb`, immediately **Save As**
`inputs/my_finance_lab.twb`, and create the two new worksheets below. Leave the
original source unchanged. Extra existing sheets may appear in the offline
exception report; the dashboard adapter selects the named Finance Lab dashboard.

The new-connection option gives you the cleanest learning example. The existing
connection option avoids troubleshooting a driver or authentication twice.

### 5.3 Create two explicit calculated fields

On a worksheet, choose **Analysis > Create Calculated Field**. Make:

```text
Name: Revenue
Formula: SUM([billed_amount])

Name: Invoices
Formula: COUNT([invoice_id])
```

If Tableau displays generated captions such as Billed Amount, identify the physical
field and rename its display caption to `billed_amount` before entering the formula;
do the same for `invoice_id`. Use `channel` for the category caption in this lab.
Do not rename physical database columns. If reusing the Finance workbook, its
Revenue and Invoices fields already exist: inspect their formulas and reuse them.

The calculations return aggregate values. When placed in a view Tableau may show
`AGG(Revenue)` and `AGG(Invoices)`. That is expected. Using an explicit calculated
field also makes the expression visible to this adapter; merely dragging a raw
numeric field with an implicit aggregation is a different metadata pattern.

[Official calculated-field instructions](https://help.tableau.com/current/pro/desktop/en-us/calculations_calculatedfields_create.htm).

### 5.4 Build the two worksheets

Create and name a worksheet **Revenue by Channel**:

1. Put `channel` on **Rows**, as a discrete text category.
2. Put calculated `Revenue` on **Columns**, as a continuous measure.
3. Select **Bar** on the Marks card; keep **Analysis > Aggregate Measures** enabled.
4. Leave the default category order. Do not click a sort button.
5. Keep Filters empty and do not put fields on Color, Size, Detail, Label or Path.

Create **Invoices by Channel** the same way, using `Invoices` on Columns.

**Expected view:** each worksheet has three bars: Digital, Partner and Retail.
For the unchanged synthetic dataset, the Revenue totals are:

| channel | Revenue | Invoices |
|---|---:|---:|
| Digital | 16,955,460 | 31,667 |
| Partner | 16,923,709 | 31,667 |
| Retail | 16,892,281 | 31,666 |

These are reference values for the current generated data, not values to type into
a result file. If the warehouse has changed, investigate the revision and compare
live exports. Total invoice count should be 95,000 for the original dataset.

Optional: choose a constant mark color on each worksheet. Do not add a dimension
to Color. Explicit color transfer is an additional adapter operation, not a
requirement for the first numerical exercise.

**Checkpoint:** you can explain why each chart has three bars and what one bar
represents. Record the three actual values from each view.

### 5.5 Assemble and save the dashboard

1. Create a dashboard named exactly **Finance Lab**.
2. Use a fixed desktop size, for example 1200 × 700.
3. Place Revenue by Channel on the left and Invoices by Channel on the right.
4. Use tiled placement and approximately equal widths and heights. Both sheet
   zones must start at the same vertical position. A horizontal container can help.
5. Keep worksheet titles visible. For this lab omit the dashboard title, legends,
   text boxes, filter widgets, navigation objects, actions and phone layouts.
6. Save as **Tableau Workbook (`.twb`)** at `inputs/my_finance_lab.twb`.

The narrow adapter requires exactly two distinct named worksheet zones, side by
side without overlap. A visually similar arrangement that serializes differently
may fail its strict checks; section 10 explains how to diagnose that safely.

Do not overwrite one of the qualified source workbooks. The parser accepts TWBX,
but plain TWB makes this lab's definition easier to inspect.

### 5.6 Save genuine Tableau reference values

Before migrating, export the values Tableau actually produced. For each worksheet:

1. Open that worksheet, with no selected subset or filters.
2. Choose **Worksheet > Copy > Crosstab**.
3. Paste into a text editor, preserving tabs, and save UTF-8 text at:
   - Revenue: `outputs/training/tableau_exports/revenue.tsv`
   - Invoices: `outputs/training/tableau_exports/invoices.tsv`
4. Keep exactly two columns, one header row and three data rows. No totals row.

Create the destination directory first:

```bash
mkdir -p outputs/training/tableau_exports
```

The supplied validation profile expects header cells `channel` and an empty
measure heading, as in existing one-measure Tableau crosstabs. Inspect the actual
export: if its headers differ, edit **only the `header` arrays** in
`config/training_finance_validation.json` to match what Tableau exported. Preserve
the actual values and original export files. The validator removes thousands
commas from measure values; unexpected shapes or currency symbols should be
investigated rather than silently edited into matching results.

Also save screenshots of both worksheets and the dashboard for visual comparison.
Do not use a screenshot as the numerical reference.

[Official crosstab-copy instructions](https://help.tableau.com/current/pro/desktop/en-us/save_export_data.htm).

### 5.7 Inspect the source offline before writing to Strategy

```bash
.venv/bin/python -m service.cli migrate-offline \
  --path inputs/my_finance_lab.twb \
  --output outputs/training/offline \
  --target-source PG_STC_POC
```

This does not contact or modify Strategy. `PG_STC_POC` is a symbolic candidate
source alias, not a credential or automatically resolved target connection.

Open these files in your editor:

| File under `outputs/training/offline` | What to find |
|---|---|
| `workbook_ir.json` | Your physical source, two calculations, worksheet shelves and Finance Lab layout |
| `object_mappings.json` | Source fields, rule classifications and conversion status |
| `exceptions.json` | Unsupported operations and calculations; read their scope |
| `candidate_ossie.yaml`, if emitted | Candidate semantic interchange output, not an imported model |
| `manifest.json` | The source fingerprint and hashes of generated artifacts |

Find Revenue in the IR and follow its dependency to billed_amount. Find Invoices
and follow it to invoice_id. Find both worksheet names under Finance Lab.

A semantic candidate report may still list visual or deployment operations as
manual. The offline semantic compiler and the separate visual adapter have
different coverage. Read the operation and adapter scope rather than interpreting
one exception as a universal claim that no script can handle it.

**Checkpoint:** you have inspected the formulas the code will translate. Reading
JSON successfully does not mean Tableau or Strategy has executed those formulas.

### 5.8 Preview the target dashboard plan

```bash
.venv/bin/python scripts/deploy_visual_dashboard.py \
  --path inputs/my_finance_lab.twb --dashboard 'Finance Lab' \
  --target-name 'My Finance Lab' \
  --output outputs/training/dashboard
```

Without `--commit`, this command logs into Strategy to resolve folders and
configuration, writes a local plan and source IR, and does not create target
reports or dashboards. It is not a fully offline command.

Open `outputs/training/dashboard/dashboard_plan.json`. Check:

- `source_dashboard` is Finance Lab.
- Source is `billing.invoice_payments`.
- Attribute column is `channel`.
- There are two charts, with the right worksheet titles and metric formulas.
- The generated SQL groups by channel.
- `consumes_mosaic_model` is false.
- Limitations are explicit.

If the preview rejects a sort, encoding, parameter or layout, stop and correct the
lab's source. Do not bypass the check. Do not edit the generated plan to force it
through. The plan is hashed; it should describe the source you actually saved.

### 5.9 Create genuine target objects

Repeat the same command with `--commit`:

```bash
.venv/bin/python scripts/deploy_visual_dashboard.py \
  --path inputs/my_finance_lab.twb --dashboard 'Finance Lab' \
  --target-name 'My Finance Lab' \
  --output outputs/training/dashboard --commit
```

This writes to your genuine Strategy environment. It creates a report/dataset and
persistent dashboard, records returned IDs in `dashboard.json`, and queries the
starting target structure. **A grid at this stage is expected.** Chart authoring
is the next step, not something this API command silently promises to do.

### 5.10 Turn the target grid into native charts

```bash
.venv/bin/python scripts/author_visual_dashboard.py \
  --dashboard outputs/training/dashboard
```

The headless browser configures two horizontal bars, saves and reopens them. It
writes `ui_authoring.json`, `authoring.png` and `dashboard.png`. Expect
`status: saved_and_dom_verified` and `consumption_reopened: true`.

If you deliberately set explicit source colors and want to test that additional
rule, use `--preserve-mark-colors` on this command. An unresolved source default
color stops that operation; it is not replaced by a guessed palette.

To open the dashboard, use its returned ID in the Library URL. This helper prints
only the URL, not credentials:

```bash
.venv/bin/python - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, 'scripts')
from strategy_preflight import load_settings
from service.strategy_sdk import library_base
s = load_settings()
d = json.loads(Path('outputs/training/dashboard/dashboard.json').read_text())
print(library_base(s['STRATEGY_LIBRARY_URL']) + '/app/' + s['STRATEGY_PROJECT_ID'] + '/' + d['dashboard_id'])
PY
```

Use that URL in your browser and authenticate normally. Own-Library publication
in the next step also makes the accepted numerical demo discoverable there.

### 5.11 Compare real Tableau, PostgreSQL and Strategy results

The supplied profile tells the validator exactly which table, grouping, metrics,
reference query, Tableau exports and numerical tolerances apply:

```bash
.venv/bin/python scripts/reconcile_dashboard.py \
  --dashboard outputs/training/dashboard \
  --config config/training_finance_validation.json \
  --charts --publish-to-own-library
```

This queries the **saved charts**, compares them to an independent warehouse
query and your actual Tableau crosstabs, then publishes to your own Library only
if its numerical checks pass. Publication is not certification of visual parity.

Open `outputs/training/dashboard/validation/reconciliation.json`. Find:

- `sql`: both comparisons have `passed: true`.
- `tableau`: both comparisons have `passed: true`.
- Three matching Channel keys and zero mismatches for each metric.
- The source and plan hashes, target chart/metric mappings and reference hashes.

This exercise's profile requires exact agreement. If it fails, inspect the first
mismatches. Do not increase the tolerance merely to get a green result. The
separate generic `validate_visual_dashboard.py` can compare target charts to a
raw-row Python reference, but it does **not** replace these Tableau comparisons.

**Checkpoint:** you created the source yourself and obtained real target charts
whose values match your saved Tableau exports. You can now explain each stage
without claiming that all formatting or workbook behavior has been migrated.

### 5.12 Find your work in the CLI

```bash
./migrate sync
./migrate list --kind workbook
./migrate list --kind dashboard
./migrate reviews
```

Your source is discovered because `inputs/*.twb*` is a curated input root. Copy the
printed object ID and use `./migrate show ACTUAL_OBJECT_ID`.

Expected: a target mapping and retained numerical evidence, but remaining source
qualification/visual/functional/security findings. Manual source exports used in
the numerical comparison do not automatically produce a full-workbook execution
attestation. **Do not edit a journal or database to mark it migrated.** There is
not yet a complete CLI acceptance workflow for every remaining gate.

### 5.13 Your completed exercise checklist

- [ ] I made or inspected the live PostgreSQL connection in genuine Tableau.
- [ ] I created two explicit calculations and can explain their grain.
- [ ] I saved a native workbook and genuine crosstab references.
- [ ] I found the formulas and dependencies in the generated IR.
- [ ] I read the target plan before creating objects.
- [ ] I ran API deployment and browser chart authoring as separate stages.
- [ ] I opened the genuine Strategy dashboard.
- [ ] SQL and Tableau numerical comparisons pass for both charts.
- [ ] I can name the remaining differences without calling them migrated.

## 6. Optional lab: create and query a Mosaic model

### 6.1 Why do this separately?

The first lab puts correct data into a dashboard. Mosaic addresses reusable
business definitions. If five dashboards should share Revenue, a reusable model
should hold that definition once and the consumers should reference its identity.
Five independent report-local copies are not equivalent governance.

Our current live-model adapter can demonstrate the first part. General dashboard
consumption of those migrated models is not completed by the preceding commands.

### 6.2 Build from the same workbook

After completing the first exercise, run:

```bash
.venv/bin/python scripts/deploy_mosaic.py \
  --path inputs/my_finance_lab.twb \
  --output outputs/mosaic/my_finance_lab \
  --experimental-numeric --commit
```

This creates a genuine live Mosaic model through the modeling/workspace
integration. It uses a changeset, checks returned definitions and records target
IDs. It does not import the candidate YAML generated in section 5.7.

**Important command distinction:** `deploy_mosaic.py` without `--commit` is not a
pure offline preview. It can build an uncommitted target workspace/model. Use
`migrate-offline` for a genuinely offline inspection, and read the local semantic
plan/journal for live deployment details.

Direct numeric live aggregates require `--experimental-numeric` because the
successful Finance test does not qualify every numeric type or cached-engine
behavior. This is an explicit bounded capability, not general arithmetic coverage.

### 6.3 Read what the model contains

Open `outputs/mosaic/my_finance_lab/plan.json` and `deployment.json`.

| Source information | Model construction |
|---|---|
| PostgreSQL datasource ID | Bind the configured genuine target connection |
| `billing.invoice_payments` | Create the source pipeline and logical table |
| Physical `channel` | Expose an attribute/form for grouping |
| Physical billed_amount and invoice_id | Expose source forms used by qualified metric expressions |
| `SUM([billed_amount])` | `ApplyAgg("SUM(#0)", [src_billed_amount]@ID)` |
| `COUNT([invoice_id])` | `ApplyAgg("COUNT(#0)", [src_invoice_id]@ID)` |
| Source IDs and hashes | Retain source-to-target mappings and revision identity |

`#0` means the first bound argument in the pass-through aggregate, not a textual
placeholder for an AI to fill. `@ID` identifies the source attribute form. This
bounded adapter uses physical-column attribute forms; it does not claim to have
inferred a complete enterprise fact/dimension schema or business hierarchies.

The grouping is chosen when querying. A query by Channel should return three
rows. A different grouping changes the result grain; matching one grouping is not
proof for every possible analysis.

### 6.4 Query and reconcile the model

```bash
.venv/bin/python tools/qualification/validate_semantic_model.py \
  --deployment outputs/mosaic/my_finance_lab --group channel
```

Inspect `validation/channel/reconciliation.json`. This compares genuine Mosaic
query results to independent Python aggregation over physical warehouse rows.
It does not compare your Tableau exports automatically and does not validate a
rendered dashboard. In the new-connection version of the lab, expect Revenue and
Invoices. Reusing the larger Finance workbook may also create other eligible
metrics and retain LOD exceptions.

The previously executed Finance example, model
`AE7B78F2E0AD49CB87810621E17746E2`, has seven attributes and Revenue, Invoices and
Write-offs. All three match raw-row references by Channel; Revenue also has a
separate exact genuine Tableau comparison. Evidence is under
`outputs/mosaic/finance_numeric_v1/validation/channel`.

### 6.5 Why a model is not automatically a universal semantic layer

For two departments to share a metric, they must agree on its meaning, grain,
units, filters and security. The adapter does not infer approved business keys,
currency conversions or relationship cardinality just from matching names.
Shared schemas, model linking and general conformed-dimension migration remain
future work. The offline Ossie route remains a candidate until Studio import is
actually verified; local schema validation does not establish import success.

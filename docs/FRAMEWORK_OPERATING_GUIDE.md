# Learn the framework by migrating your own Tableau dashboard

**Start here.** This is a guided explanation and lab, not an API reference.
Read sections 1–4 first, do the exercise in section 5, then study Mosaic and
human review in sections 6–8. The command reference and troubleshooting come last.

Updated 16 November 2026. Commands refer to this repository and the current trial
configuration. The project uses genuine Tableau Desktop, PostgreSQL and Strategy
Cloud. It does not simulate either BI platform. The migration runtime uses rules
and scripts, including a headless browser; it does not call an AI to decide what
a calculation means.

**What you will accomplish:** create a Tableau Requests bar yourself, inspect its extracted definition,
create and qualify a required Mosaic model, and build a genuine Strategy visual
that consumes that model. Compare the actual target values with your Tableau
export and PostgreSQL reference. Full visual identity and all interactions are not implemented yet.

**Verification boundary:** the underlying adapters have real vendor evidence,
but your new workbook has not been created or executed yet. The exercise is a
procedure for you to perform, not a claim that your future run has passed.

## Contents

1. [The problem we are solving](#1-the-problem-we-are-solving)
2. [The objects and words you need](#2-the-objects-and-words-you-need)
3. [Follow one calculation through the pipeline](#3-follow-one-calculation-through-the-pipeline)
4. [Understand what a successful migration proves](#4-understand-what-a-successful-migration-proves)
5. [Hands-on lab: your visual must consume Mosaic](#5-hands-on-lab-your-tableau-visual-must-consume-mosaic)
6. [Understand the semantic adapter beyond this exercise](#6-understand-the-semantic-adapter-beyond-this-exercise)
7. [What Tableau metadata contributes](#7-what-tableau-metadata-contributes)
8. [Human review, with a concrete decision](#8-human-review-with-a-concrete-decision)
9. [Use the inventory CLI](#9-use-the-inventory-cli)
10. [Troubleshooting and safe reruns](#10-troubleshooting-and-safe-reruns)
11. [Your assessment and next exercise](#11-your-assessment-and-next-exercise)
12. [Code map and further reading](#12-code-map-and-further-reading)

## 1. The problem we are solving

Imagine a Finance analyst has made a Tableau dashboard with Revenue by Channel.
The dashboard contains three things that must travel together:

- A **data connection**: where the invoice rows live.
- A **business definition**: Revenue means `SUM([billed_amount])`.
- A **presentation**: horizontal bars, Channel on the category axis, Revenue on
  the value axis, plus titles, colors, size and interactions.

Copying the chart image transfers none of the reusable logic. Rebuilding a chart
with the same name does not establish that its values are correct. Our framework
reads the saved definition, translates supported pieces, creates target objects
and collects evidence that they behave as intended.

Both platforms read the same independent PostgreSQL warehouse. We are migrating
analytics definitions, not copying a database from inside Tableau into Strategy.
The warehouse remains usable if either BI platform is stopped.

```text
                         independent PostgreSQL
                          /                 \
                 Tableau Desktop      SDS -> Strategy Cloud
                       |                       ^
                  saved .twb                   |
                       |                API + headless UI
                       v                       |
                  extract -> common description -> rule-based plan
                                              |
                                evidence + inventory + review queue
```

SDS is the existing Secure Data Service connection between Strategy Cloud and
our locally hosted warehouse. It does not translate Tableau calculations or build
charts. The migration scripts do that separate work.

### Two target routes exist today

| Route | What is created | What it demonstrates |
|---|---|---|
| Dashboard route | A native Strategy report/dataset and dashboard; browser scripts configure native charts | Source-derived chart construction and reconciliation |
| Mosaic route | A reusable semantic model with attributes and supported metrics | Source-derived semantic construction and query validation |

The historical dashboard route uses report-local SQL. The revised lab instead
uses the bounded cached-model consumer: dashboard -> report -> Mosaic model. It
rejects missing model qualification and never substitutes SQL. Broader live/numeric
model-to-visual patterns still require qualification.

## 2. The objects and words you need

| Term | Meaning in this project | Finance example |
|---|---|---|
| Physical table | Stored database rows | `billing.invoice_payments` |
| Grain | What one row or result represents | One invoice row; later one total per Channel |
| Dimension / attribute | A category used to group results | `channel`, with Digital, Partner and Retail |
| Measure / metric | A numeric business calculation | Revenue = sum of billed amounts |
| Worksheet | One Tableau view | Revenue by Channel |
| Dashboard | A page combining views | Finance Lab, containing two worksheets |
| Workbook | The saved Tableau document holding sources, calculations and views | `inputs/my_finance_lab.twb` |
| TWB / TWBX | Native XML workbook / package containing a workbook and possibly other files | We use TWB for this lab |
| IR | Intermediate representation: the framework's common, structured description | JSON with fields, formulas, dependencies and chart bindings |
| Plan | Exact proposed target operations and their limitations | Two bars sharing Channel, with Revenue and Invoices |
| Journal | Persistent record of deployment requests and returned IDs | `dashboard.json` |
| Reconciliation | Comparison at matching keys, filters and aggregation | Three Channel totals from Tableau versus Strategy |
| Source hash | Fingerprint of the saved workbook bytes | Links evidence to one precise source revision |
| Model / schema | A semantic model is one reusable definition; shared schemas add broader organization and relationships | This adapter creates models, not a completed enterprise schema |

An **attribute** is not automatically a proven primary key. A text column called
Customer does not tell us whether it uniquely identifies a customer. Likewise,
metrics named Revenue in two departments may have different definitions.

### A tiny calculation you can check without software

Illustrative rows, not the warehouse's actual totals:

| invoice_id | channel | billed_amount |
|---|---|---:|
| 1 | Digital | 100 |
| 2 | Digital | 150 |
| 3 | Retail | 80 |

For Digital, Revenue is 250 and Invoices is 2. For Retail, Revenue is 80 and
Invoices is 1. The output grain is **one row per channel**. Comparing an invoice
row to a channel total would be meaningless even if both came from the same data.

`COUNT([invoice_id])` counts non-NULL invoice IDs. It does not mean distinct
customers. Adding another grouping, applying a filter, joining a detail table or
changing COUNT to COUNTD changes the contract.

## 3. Follow one calculation through the pipeline

We will use `Revenue = SUM([billed_amount])` throughout.

### Step A: Tableau saves a definition

The workbook records the physical source, the calculated field and its use on a
worksheet. The essential information is equivalent to this simplified example:

```text
Physical source: PostgreSQL / billing.invoice_payments
Calculation:    Revenue = SUM([billed_amount])
Rows shelf:     channel (discrete category)
Columns shelf:  Revenue (continuous aggregate)
Marks:         Bar
Dashboard:     Finance Lab
```

The real workbook also contains generated IDs, connection metadata, formatting
and layout structures. Those details are why hand-writing a few XML tags is not
a reliable way to create a valid Tableau workbook.

### Step B: extraction and normalization make an IR

The parser reads the native document. Normalization gives objects scoped IDs and
resolves formula references. A shortened, illustrative field record looks like:

```json
{
  "id": "field:EXAMPLE_SCOPED_ID",
  "source_name": "[Revenue]",
  "caption": "Revenue",
  "formula": "SUM([billed_amount])",
  "dependency_ids": ["field:EXAMPLE_BILLED_AMOUNT_ID"],
  "unresolved_references": []
}
```

Actual IDs are generated by the framework; do not type these example IDs into a
command. `dependency_ids` means Revenue needs billed_amount. An unresolved
reference blocks safe compilation. A caption is a label, not a globally unique
business identity.

### Step C: an exact rule produces a plan

The compiler recognizes a direct SUM over a physical numeric field. It checks the
source and worksheet shape against the adapter's supported contract. It does not
ask an AI to invent a replacement calculation.

For the current dashboard route, the planned dataset is equivalent to:

```sql
SELECT channel AS group_key,
       SUM(billed_amount) AS metric_value,
       COUNT(invoice_id) AS metric_value_1
FROM billing.invoice_payments
GROUP BY channel;
```

The real plan uses quoted identifiers and may order the two measures differently
according to the dashboard zones. Read your plan rather than relying on alias
order. It also says `consumes_mosaic_model: false`, making the SQL fallback visible.

### Step D: the target adapter creates and authors objects

The API script creates the persistent report and dashboard and records their
vendor-assigned IDs. At this point the dashboard can still be a grid containing
the planned data. The separate browser script selects native horizontal bars,
binds the right measure to each chart, sets titles, saves and reopens the result.

The browser runs headlessly: it does not take over Tableau Desktop or your mouse.
It uses normal Library controls. These UI selectors are release-sensitive; the
fallback is not described as a supported vendor chart-authoring API.

### Step E: validation asks separate questions

1. Does the saved target contain the intended two charts and metric bindings?
2. Do target numbers match an independent warehouse reference?
3. Do they also match actual Tableau worksheet exports?
4. Do appearance, interaction and security requirements pass?

Passing question 2 does not answer questions 3 or 4. The CLI keeps these distinctions.

## 4. Understand what a successful migration proves

Use this ladder to interpret evidence:

| Observation | What you can conclude | What you still cannot conclude |
|---|---|---|
| Workbook parsed | The framework can read this file | Tableau itself can execute every view |
| Candidate YAML validates locally | It matches the pinned candidate schema | Mosaic Studio has accepted an import |
| Target IDs exist | Objects were created | Correct chart bindings or values |
| Saved chart query matches PostgreSQL | Numerical agreement for checked keys and context | Agreement with all Tableau behavior |
| Saved chart query matches Tableau export | Cross-platform numerical agreement for that worksheet/context | All interactions, all worksheets or styling |
| Screenshot matches a defined acceptance contract | Visual agreement for the captured state | Correct access rules or interactive states |
| Source, numbers, visuals, functions and security pass | Full acceptance for that stated scope | Automatic generalization to every workbook |

The inventory currently contains historical candidates and test inputs as well as
real-loaded workbooks. Inventory counts are not migration completion counts.
Twelve added workbooks have genuine initial-view execution evidence; this does
not establish execution of all their sheets and actions.

The earlier visual mismatch came from incomplete presentation translation:
Strategy supplied default layout, fonts, axes, padding and colors. We have since
qualified explicit constant mark-color transfer on a two-chart pilot, saved and
reopened it. That does not complete layout or interaction parity.

## 5. Hands-on lab: your Tableau visual must consume Mosaic

### 5.1 The contract you will prove

Build one **Requests by Agency** horizontal bar in a Tableau dashboard named
**Mosaic Lab**. The target must reference a saved report whose source is a published
Mosaic model, using that model's exact attribute and metric IDs. A report-local SQL
fallback is not permitted by this exercise.

```text
Your Tableau workbook
  -> canonical IR
  -> cached Mosaic model with Requests metric
  -> report bound to that model and metric
  -> native Strategy horizontal bar
```

A report between the dashboard and model is normal. We verify the entire chain;
we do not mistake a report dataset ID for a direct model ID.

We use a small existing diagnostic table to keep publication predictable:
`migration_contract.nyc311_100`. It has **105 rows, 103 non-NULL unique_key values,
100 distinct keys, and nine Agency groups**. The extra rows deliberately exercise
NULL and duplicate semantics. Do not run the fixture-reset script during your lab.
This is synthetic/public practice data, not production STC data.

The cached semantic rule is currently qualified for physical text-key COUNT.
Finance SUM is a separate qualified live-model example, but the existing visual
consumer requires a published cached model. We must not pretend that those modes
are interchangeable. Once this complete path is reliable, broader metric rules can
be added and qualified.

Allow approximately 45–75 minutes for a first attempt, excluding installation or
service troubleshooting. All commands below run in Ubuntu/WSL from the project
root. Tableau authoring runs in Windows. Read the same project folders in Explorer.

### 5.2 Check prerequisites

Use the existing trial credentials and ignored `.env`; do not overwrite it with
`.env.example`. You need the independent warehouse, the existing working SDS
connection, Tableau Desktop and Strategy Cloud. Current UI qualification is on
Strategy build 11.6.1000.01589; another release may require selector updates.

```bash
./migrate doctor --live
mkdir -p outputs/training/tableau_exports
```

If stopped, start the existing warehouse with `docker compose up -d warehouse`.
Do not re-provision/reset its data. Verify the existing SDS agent in Docker Desktop
if cloud queries fail: successful authentication alone does not establish source
connectivity.

If optional dependencies are missing:

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt -r service/requirements-ui.txt
.venv/bin/python -m playwright install chromium --only-shell
```

These scripts currently run in the host virtual environment; complete integration
Docker packaging remains outstanding. No agent or AI service is used at runtime.

### 5.3 Create your source workbook yourself

In a new Tableau workbook, select PostgreSQL and use:

| Setting | Value |
|---|---|
| Server | localhost |
| Port | PGHOST_PORT from .env, normally 54329 |
| Database | PGDATABASE from .env, normally stc_poc |
| User | poc_tableau_ro |
| Password | TABLEAU_READER_PASSWORD from .env |
| Physical table | migration_contract.nyc311_100 |
| Mode | Live |

Use only this table, without joins, additional sources, custom SQL, parameters,
filters or an extract. A normal single-table logical wrapper is expected.

Choose **Analysis > Create Calculated Field** and create:

```text
Name: Requests
Formula: COUNT([unique_key])
```

If Tableau gives the physical key a display caption such as Unique Key, identify
that field and use it in the calculation editor. It must resolve to physical
`unique_key` in the saved definition. Do not create a COUNTD or count rows instead.
Do not change the database column type or create an extra cast calculation.

Create a worksheet named **Requests by Agency**:

1. Put physical `agency` on Rows, as a discrete category.
2. Put calculated Requests on Columns, as a continuous measure; AGG(Requests) is
   expected because the formula already aggregates.
3. Select Bar on Marks and leave Analysis > Aggregate Measures enabled.
4. Leave default category ordering. Do not add an explicit sort or any fields to
   Color, Size, Detail, Label or Path. Keep Filters empty.
5. Optionally set a constant mark color. A field-driven color palette is a
   different rule and is outside this exercise.

Expected results for the unchanged diagnostic table:

| agency | Requests |
|---|---:|
| __COUNT_NULL__ | 0 |
| __COUNT_OTHER__ | 1 |
| DFTA | 1 |
| DOB | 6 |
| DOT | 29 |
| DSNY | 42 |
| EDC | 3 |
| HPD | 2 |
| NYPD | 19 |

The result totals 103. Zero for the all-NULL group matters: the qualified cached
rule uses NullToZero around a non-distinct Count. Do not type these expected values
into an export file; obtain your actual results from Tableau.

Make a dashboard named **Mosaic Lab** with only this worksheet. Use fixed desktop
size, for example 1000 × 800, and one tiled worksheet zone. Omit extra dashboard
text, title, legends, filter controls, navigation objects, actions and phone layouts.
The worksheet title should remain visible.

Save as Tableau Workbook (`.twb`) to **inputs/demo/my_mosaic_lab.twb**. Do not
replace `inputs/demo/mosaic_requests.twb`, which is the retained demonstration.
The active inventory includes `inputs/demo`.

**Checkpoint:** nine bars/categories, a total of 103 and a native workbook saved
under your own filename. Explain why 105, 103 and 100 answer different questions.

[Official calculated-field instructions](https://help.tableau.com/current/pro/desktop/en-us/calculations_calculatedfields_create.htm).

### 5.4 Export Tableau's actual values

Open your Requests by Agency worksheet, with no selection/filter applied. Use
**Worksheet > Copy > Crosstab**. Paste into a text editor, preserving tabs, and save
UTF-8 text as **outputs/training/tableau_exports/requests.tsv**. Keep one header
row and nine two-column data rows, without a totals row. Save a genuine screenshot
of the worksheet and dashboard too.

The supplied profile expects header cells Agency and an empty measure heading.
If your actual crosstab has different headings, change only its `header` array in
`config/training_mosaic_validation.json` to match the actual export. Preserve the
exported values. The validator handles thousands commas but rejects unexpected
shapes rather than silently repairing business results.

[Official crosstab-copy instructions](https://help.tableau.com/current/pro/desktop/en-us/save_export_data.htm).

### 5.5 Plan the migration through the CLI

The CLI now controls extraction, model creation, chart authoring and reconciliation.
You do not need to invoke the individual scripts in this exercise.

```bash
./migrate plan \
  --source inputs/demo/my_mosaic_lab.twb \
  --name my-mosaic-lab \
  --tableau-export outputs/training/tableau_exports/requests.tsv
```

Planning is offline. It infers the dashboard and worksheet when unique, checks the
qualified Mosaic source pattern, snapshots your source/export, and generates a
strict COUNT reference profile using your actual export header. No manual profile
header edit is needed for this shortcut. A rejected pattern remains inspectable;
it does not trigger a SQL fallback. The accepted source/reference revision is
recorded under outputs/runs/my-mosaic-lab.

For the full command list use ./migrate --help, or open bare ./migrate for tabbed
planning, execution and inspection. Every CLI command and option is also available
from its TUI page; the Learn page explains terms and states. The [CLI guide](CLI_GUIDE.md) explains modes,
colors, JSON output and troubleshooting. Its pages display records immediately;
select an inventory item or artifact to inspect it. To investigate a run before
continuing deployment, open its Debug page: S steps once, C continues to a
breakpoint, B toggles a breakpoint, H browses saved boundaries and I traces a source
object. The [debugger walkthrough](PIPELINE_DEBUGGER.md) includes a local-only
checkpoint exercise and explains which actions contact Strategy.

### 5.6 Read the definitions before deploying

```bash
./migrate artifacts my-mosaic-lab
./migrate inspect my-mosaic-lab ir --pager
./migrate inspect my-mosaic-lab ir --path fields
./migrate inspect my-mosaic-lab model-plan
./migrate inspect my-mosaic-lab visual-plan
./migrate inspect my-mosaic-lab exceptions
```

Find Requests, its physical unique_key dependency, agency grouping and horizontal
bar instruction. Offline model/visual plans explicitly say preview_only and
unresolved target bindings. They are not imported objects or real target IDs.
The exceptions report belongs to the offline semantic compiler; inspect the
separate visual plan for the visual adapter's qualified coverage.

### 5.7 Create and qualify only the required Mosaic model first

```bash
./migrate run my-mosaic-lab --until model-check
./migrate status my-mosaic-lab
./migrate inspect my-mosaic-lab model
./migrate inspect my-mosaic-lab validation
```

This explicitly writes to real Strategy. It creates/commits/publishes the cached
model, then queries and compares it with PostgreSQL and your genuine Tableau
export. The qualified cached expression is:

```text
NullToZero(Count<Distinct=False>([src_unique_key]@ID))
```

Expect nine groups, total 103 and exact numerical agreement. The CLI deliberately
stops before report/dashboard creation, giving you time to inspect the model ID,
metric ID, formulas, publication and reconciliation evidence. An exact already
qualified model may be reused from local provenance and freshly verified; no
unknown remote identity is adopted by name alone.

### 5.8 Resume to build and validate the visual

```bash
./migrate resume my-mosaic-lab
```

Completed stages are retained. The remaining steps create a saved report bound
to the required Mosaic model, create its dashboard, drive the native Library
editor headlessly to author the bar, save/reopen it and compare actual chart
results with PostgreSQL and Tableau. Successful numerical checks publish it to
your own Library. Open the dashboard named Mosaic Lab - my-mosaic-lab, or the
source dashboard name plus run name if you used another name.

The report sourceType must be cube, with dataSource.cube.objectId equal to the
qualified model ID. Its Requests metric ID must be the model's saved metric ID.
The dashboard dataset references that report. No report-local SQL is substituted.

### 5.9 Inspect the result or diagnose a failed stage

```bash
./migrate status my-mosaic-lab
./migrate inspect my-mosaic-lab dashboard
./migrate inspect my-mosaic-lab validation
./migrate inspect my-mosaic-lab screenshot
./migrate inspect my-mosaic-lab logs --stage visual --tail 80
```

Screenshot inspection prints the native image path. Artifact browsing also accepts
listed relative filenames, and --path selects JSON keys/list indices. Use --json
for machine-readable output and --pager for long documents. Failures return a
nonzero code, preserve adapter journals, and print an inspection/resume command.
Do not delete journals or edit flags to make a failed run appear complete.

For a fresh model/chart comparison without persistent authoring or publication:

```bash
./migrate validate my-mosaic-lab
```

### 5.10 Inspect estate inventory and review

```bash
./migrate sync
./migrate status
./migrate runs
./migrate list --kind workbook
./migrate list --kind dashboard
./migrate list --kind mosaic_model
./migrate reviews
```

Status without a run name is retained estate evidence; it does not make a fresh
vendor probe. The run view describes each stage. The estate view can still show
pending full parity after pipeline checks pass: worksheet exports do not qualify
all source behavior, appearance, interactions or security.

### 5.11 Optional choices and safe revisions

Add --preserve-colors when creating the plan only if the source has an explicit
constant mark color. Unsupported/default color requirements stop that operation.
Use --no-publish to omit Library publication while still creating target objects.
Use --validation config/profile.json instead of --tableau-export for a reviewed
matching profile. The explicit --route sql is a different bounded adapter and does
not satisfy this required-Mosaic exercise.

If you change the saved source, create a new named plan. Snapshot revision changes
block execution rather than silently invalidating evidence. Before deployment
starts, missing references can be attached with configure:

```bash
./migrate configure my-mosaic-lab --tableau-export outputs/training/tableau_exports/requests.tsv
```

### 5.12 Completion checklist

- [ ] I created the source myself in genuine Tableau.
- [ ] I can explain the three different counts and the zero-valued group.
- [ ] I saved a native workbook, genuine TSV and screenshots.
- [ ] I followed the formula/dependency in the IR.
- [ ] I created, published and reconciled the Mosaic model.
- [ ] I confirmed the visual plan requires that model and has no SQL fallback.
- [ ] I created and reopened the native Strategy bar through scripts.
- [ ] I verified dashboard -> report -> Mosaic model -> metric identity.
- [ ] The saved chart matches my Tableau export and PostgreSQL reference.
- [ ] I can name remaining presentation/functional/security gaps accurately.

## 6. Understand the semantic adapter beyond this exercise

The lab uses cached non-distinct text-key COUNT because that complete path is
qualified. The separate live Finance example translates SUM(billed_amount) into
ApplyAgg("SUM(#0)", [src_billed_amount]@ID), with explicit numeric metadata and
experimental opt-in. It does not prove that cached SUM or every model consumer
supports identical behavior.

See [EDUCATION_AND_IR_WALKTHROUGH.md](EDUCATION_AND_IR_WALKTHROUGH.md) for real IR
excerpts, actual target payload shapes and a step-by-step explanation of pipeline,
changeset, table, attribute-form and metric creation. The historic Finance model
has exact query evidence by Channel, but cleanup may retire that unlinked target;
retained evidence is not a fresh live-state assertion.

A reusable semantic layer also needs approved keys, grain, units, relationships
and access rules. The adapter's physical-column forms do not establish a complete
enterprise fact/dimension schema. Shared schemas, model linking and general
conformed-dimension migration remain outstanding. Reusing a saved metric identity
is stronger than copying the same formula into separate reports.

The previous Finance report-local SQL lab is retained as historical material in
[archive/FINANCE_SQL_LAB.md](archive/FINANCE_SQL_LAB.md); it does not satisfy the new
required-Mosaic exercise.

## 7. What Tableau metadata contributes

Now that you have used the pipeline, these extraction details have a purpose.
The parser reads a TWB or the single TWB inside a TWBX. It rejects DTD/entities
and oversized packages and does not serialize source connection passwords/tokens.
It reads saved definitions, not the entire live server estate or every runtime state.

| Metadata | Example | How it is used | Remaining limit |
|---|---|---|---|
| File hash and workbook version/key | One saved Finance Lab revision | Bind results and reviews to the right source | Not a Tableau Server revision identity |
| Datasource identity, connector, database, table | PostgreSQL / billing.invoice_payments | Select adapter and bind configured target datasource | Does not provision credentials automatically |
| Fields, types, roles and captions | channel text; billed_amount numeric | Check grouping/measure compatibility and create candidate semantic objects | Does not prove a business key |
| Formula and dependencies | Revenue depends on billed_amount | Match a rule and resolve inputs in order | Regex subset, not a complete expression parser |
| Shelf expressions and mark type | channel on Rows; Revenue on Columns; Bar | Compile category/metric/orientation instructions | Multiple panes and complex grammars unsupported |
| Filters and group-filter details | A fixed text member | General adapter supports a bounded equality subset | First lab adapter deliberately requires no filters |
| Sorts and encodings | Manual order, category on Color | Detect requirements needing another rule | Extracted does not mean translated |
| Field formats and worksheet styles | Currency display or constant mark color | Preserve presentation requirements; constant-color rule can consume them | Fonts, labels and many formats still pending |
| Canvas and nested zones | Two chart rectangles | Check source structure and preserve geometry requirements | Complete target zone positioning is unfinished |
| Parameters and defaults/domains | Reporting period choice | Inventory required runtime controls and flag review | Does not create equivalent prompts automatically |
| Joins/custom-SQL/security/LOD risk flags | More than one table or FIXED expression | Stop unsafe conversion and expose review | Full lineage, relationship AST and security extraction incomplete |

IR version 1.1 is a typed common description. Keeping information in the IR allows
another target adapter to use it later. It does not mean every captured property
already has executable target instructions. Worksheet field-reference scanning is
bounded, and truncation is exposed rather than hidden.

### A calculation where literal-looking translation would be wrong

```text
IF [closed_date] >= [created_date]
THEN DATEDIFF('minute', [created_date], [closed_date]) / 60.0 END
```

The qualified duration rule keeps the original timestamp guard, minute-boundary
counting and NULL behavior before applying AVG. It does not substitute elapsed
seconds or treat missing durations as zero. Changing the denominator changes the
business result. Its PostgreSQL contract requires timestamp-without-time-zone
inputs; another timezone/type needs separate qualification.

### COUNT is another subtle example

A retained cached-engine diagnostic has 105 rows, 103 non-NULL key occurrences and
100 distinct keys. Those are three different answers. The cached native COUNT
rule and live pass-through COUNT rule are separately qualified. A live formula
working does not prove it works unchanged in memory.

## 8. Human review, with a concrete decision

### 8.1 Classify the problem before asking someone to decide

| Problem | Who supplies what | What happens afterward |
|---|---|---|
| Two Revenue definitions | Business owners approve meaning, names, units and ownership | Keep separate or implement a reviewed consolidation policy |
| Missing conversion rule | Engineer supplies a deterministic rule and acceptance tests | Supported matching cases can run without repeated reasoning |
| Ambiguous relationship | Data owner supplies keys, grain, cardinality and unmatched-row policy | Engineer implements and qualifies the relationship |
| Different visual rendering | Analyst states required properties or explicitly accepted differences | Engineer adds UI operations and validates saved output |
| Unknown partial write | Operator establishes existing IDs and request outcomes | Resume/adopt safely; no blind duplication |

Not every review item is a business ambiguity. Many are engineering gaps. An AI
can suggest an answer but cannot authorize the enterprise's definition or replace
vendor execution evidence.

### 8.2 Example: Commercial and Collections both say Revenue

Commercial defines `SUM([billed_amount])`; Collections defines
`SUM([collected_amount])`. A company can bill 100 and collect 60. Automatically
merging those metrics because their captions match would erase a real difference.

An approved outcome might be **Billed Revenue** and **Cash Collected**, retaining
both formulas. That is a decision a business owner can provide without editing
Python. The framework currently supports recording it as `keep_separate`.

### 8.3 Obtain a real template

```bash
./migrate sync
./migrate reviews
./migrate review-template ACTUAL_REVIEW_ID --output outputs/review_decision.json
```

Copy an actual `METRIC_DEFINITION_CONFLICT` review ID. Do not approve a source
execution or formatting finding using a naming action. The template supplies the
real finding identity and source hashes. Fill reviewer, reason and target names.
This is the shape, with deliberately non-executable example placeholders:

```json
{
  "schema_version": 1,
  "review_id": "review:ACTUAL_ID",
  "action": "keep_separate",
  "reviewed_by": "Actual business owner",
  "reason": "Billed charges and collected cash are separate approved measures",
  "source_hashes": ["ACTUAL_SOURCE_HASH_A", "ACTUAL_SOURCE_HASH_B"],
  "payload": {
    "target_names": {
      "field:ACTUAL_COMMERCIAL_ID": "Billed Revenue",
      "field:ACTUAL_COLLECTIONS_ID": "Cash Collected"
    }
  }
}
```

Every field listed by the real conflict must be covered. Two fields from different
workbooks are still separate identities. Use the generated template, not a copied
example with guessed IDs.

### 8.4 Record and apply the approved naming

Only after the actual reviewer supplies the decision:

```bash
./migrate review-apply --file outputs/review_decision.json
./migrate review-overlay --output outputs/approved_names.json
```

The CLI checks the action, finding, source revisions, coverage, distinct valid
names and reviewer/reason. It stores an immutable decision payload and hash in
SQLite. Refreshing the inventory preserves decisions; changed source/finding
content makes an old decision inapplicable.

The overlay does not change an existing vendor model. Supply it to a new semantic
deployment with a fresh output directory:

```bash
.venv/bin/python scripts/deploy_mosaic.py \
  --path outputs/source_native_v6/sources/finance_commercial.twb \
  --output outputs/mosaic/finance_reviewed_new_run \
  --review-overlay outputs/approved_names.json \
  --experimental-numeric --commit
```

This changes approved target naming for matching source fields; it does not merge
formulas, rewrite SQL or certify parity. The local reviewer string is an audit
declaration, not authenticated enterprise approval. Production needs authenticated
reviewers and appropriate access controls.

### 8.5 Decisions that do not yet have executable configuration

Only `defer` and metric-conflict `keep_separate` are implemented review actions.
The following need a reviewed engineering change and tests, not arbitrary JSON:

- LOD such as `{ FIXED [account_id] : SUM([billed_amount]) }`: fixed grain and
  context/dimension-filter behavior must be preserved.
- Running totals: partition, order, ties, frame and missing periods matter.
- Monthly targets joined to invoices: aggregating before the join may be necessary
  to avoid multiplying target values; keys/cardinality must be established.
- Parameters/actions: defaults, allowed values, selection/clear behavior and scope.
- Data quality: whether invalid dates/NULLs are preserved, quarantined or corrected.
- Security: identity/group mapping and positive/negative tests for each persona.

Unknown decisions stay pending while eligible unrelated objects can proceed.
Do not silently convert these cases to a simpler calculation.

### 8.6 Minimize future intervention

Turn a reviewed interpretation into an exact reusable rule with explicit
applicability and tests. Test NULLs, duplicates, grain, time boundaries, denominator
and filter semantics. Reuse approved definitions by identity rather than caption.
Group findings by underlying problem rather than asking the same question per
chart. Broader semantic-fingerprint reuse is future work; current source-hash
binding conservatively asks for revalidation after a source revision.

## 9. Use the inventory CLI

```bash
./migrate sync
./migrate status
./migrate list --kind workbook
./migrate list --kind dashboard
./migrate list --kind calculation --json
./migrate list --kind mosaic_model
./migrate list --kind semantic_metric --json
./migrate reviews
./migrate show ACTUAL_OBJECT_ID
```

`sync` indexes curated source files and retained evidence into
`outputs/control/state.sqlite`. It does not run a migration or make a fresh vendor
probe. Its roots are configured in `config/migration_inventory.json`; debug source
generations are excluded, and historical candidates remain traceable.

| Status/dimension | Read it as |
|---|---|
| `not_migrated` | No matching saved target evidence |
| `target_created_unverified` | Target ID exists; checks incomplete |
| `target_verified_source_or_parity_pending` | Numerical evidence passed; remaining acceptance incomplete |
| `migrated` | Matching source, Tableau numerical, visual, functional and security gates passed |
| `warehouse_verified` | Compared to a warehouse reference only |
| `tableau_verified` | Retained Tableau numerical comparison for the checked scope |
| Source `partially_executed` | Genuine initial view exported; not all workbook behavior |
| Source `vendor_load_failed` | Actual loader failure for this source revision |

A new filename, a green API response or a reviewer comment cannot replace those
gates. The registry is an evidence browser, not a complete production workflow UI.

For strict screenshot comparison, optional visual dependencies and `./migrate
parity` are available. Inputs must show genuine comparable content at equal canvas
size and data/filter state. Different sizes fail without resizing; any changed
pixel fails by default. Explicit relaxed tolerances change the acceptance claim.
Pixel similarity still does not prove correct formulas or security. Capturing
matching source/target states and completing the remaining authoring rules are
separate work; no tool paints a fake platform result to pass this comparison.

## 10. Troubleshooting and safe reruns

| Symptom | Likely cause / next action |
|---|---|
| PostgreSQL unavailable in Tableau | Check warehouse, exposed port and driver; use the Tableau reader credential |
| Strategy logs in but query fails | Check existing SDS agent and configured warehouse datasource; login is not connectivity proof |
| One direct source required | Remove extra sources, extract/parameters/joins for the first exercise |
| Discrete dimension/calculated measure required | Use channel on Rows and the explicit aggregate calculated field on Columns; do not use Measure Names/Values |
| Sorts/encodings rejected | Clear manual sorts and fields on Marks encodings; save the source again |
| Two zones / side-by-side rule rejected | Check the named dashboard, two distinct sheets, equal tiled geometry and matching top alignment |
| Plan or output belongs to another revision | Restore the exact source or use a new output directory and name for the deliberate new revision |
| Color default unresolved | First run without optional color transfer, or deliberately set and inspect an explicit source color |
| Headless UI stops | Inspect `ui_authoring.json`, `ui_progress.json` and failure screenshot; release/UI state may need adapter work |
| Export header/shape error | Inspect real TSV tabs/headers; correct the profile's header arrays, not business values |
| SQL passes, Tableau fails | Check filters, export freshness, metric formulas, keys and source revision |
| Numerical checks pass, CLI still pending | Expected until remaining source/visual/functional/security gates have evidence |
| Target not visible on Library home | Use the direct returned URL or successful reconciliation/publication step; creation and own-Library listing differ |

For an unchanged source, target name and plan, reuse the same output directory;
the deployment journal is intended to reuse known target IDs. Do not delete the
journal to work around a failure. An uncertain request outcome requires checking
what was actually created before retrying. Arbitrary partially edited UI states
may need operator investigation.

For an intentional revision, save a new source file and use a new target name and
output directory. Keep old evidence. API deployment, browser authoring and
reconciliation remain separate steps; rerun only what the retained state supports.

Some earlier generated Finance candidates actually failed Tableau's loader. Their
source hashes and failures remain recorded; the corrected generator preserves
required manifest, datasource, dashboard and window structures. That is why a
successful parser or target query is not proof of a valid source workbook.

## 11. Your assessment and next exercise

Explain these using your actual files:

1. Where is Requests saved, and which physical field does it depend on?
2. Why do 105 rows produce a total of 103 rather than 100 or 105?
3. Which command publishes Mosaic, which creates the report/dashboard, and which
   stage configures its bar chart?
4. How do you prove the chart uses the exact model metric instead of a local copy?
5. Which evidence compares the saved visual to Tableau, rather than only SQL?
6. Why can numerical checks pass while full migration acceptance remains pending?

Answer cues: TWB/IR; COUNT preserves non-NULL duplicates; CLI model publication versus
consumer deployment versus UI authoring stages; report cube source and metric IDs;
actual TSV comparison; remaining appearance/function/security gates.

For a deliberate unsupported case, Save As inputs/demo/my_mosaic_lab_lod.twb.
Create an Account-style fixed-grain calculation using an available physical
category, for example `{ FIXED [agency] : COUNT([unique_key]) }`, and run
migrate-offline into a fresh output directory. Find its review classification and
explain why a simple COUNT is not a general replacement for its grain/filter
behavior. Do not deploy a guessed conversion.

A strong presentation shows your Tableau source, its IR, the required model plan,
the persisted model/report/metric identity chain, the genuine target chart, the
numerical evidence, and one correctly blocked case.

## 12. Code map and further reading

| Question | Code / document |
|---|---|
| Where is native XML read? | `service/tableau_xml.py` |
| Where is the typed IR / offline compiler? | `service/migration.py` |
| Where are chart contracts and SQL compiled? | `service/dashboard_translation.py` |
| Where are target reports/dashboards created? | `service/strategy_dashboard.py` |
| Where are browser instructions executed? | `scripts/author_visual_dashboard.py`, `service/strategy_ui.py` |
| Where are actual saved chart values queried? | `service/strategy_visual_validation.py` |
| Where are three-way checks performed? | `scripts/reconcile_dashboard.py` |
| Where are live semantic objects planned/deployed? | `service/strategy_deploy.py`, `scripts/deploy_mosaic.py` |
| Where do statuses and human decisions live? | `service/migration_control.py` |
| Where does the unified terminal interface live? | `service/control_cli.py`, `service/console.py` |
| Where are named pipeline runs and resumable stages orchestrated? | `service/pipeline.py` |
| What remains verified/unverified? | [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) |
| What did the original two-chart demo establish? | [TWO_CHART_DEMO.md](TWO_CHART_DEMO.md) |
| What are wider generalization limits? | [GENERALIZATION_ASSESSMENT.md](GENERALIZATION_ASSESSMENT.md) |

Official product references, separate from the implementation-specific commands:

- [Tableau Desktop help](https://www.tableau.com/support/help/index).
- [Calculated fields](https://help.tableau.com/current/pro/desktop/en-us/calculations_calculatedfields_create.htm).
- [Crosstab exports](https://help.tableau.com/current/pro/desktop/en-us/save_export_data.htm).
- [Strategy Developer Hub](https://microstrategy.github.io/).
- [Mosaic documentation](https://www2.strategy.com/producthelp/Current/Mosaic/en-us/Content/home_mosaic.htm).

Consult the target release's documentation before adding a new vendor operation.
A read/execute endpoint is not evidence that it can author persistent charts.

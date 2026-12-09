# Gaps and next steps

The tool is a proof of concept. It handles a small set of patterns end to end and reports everything else. This page lists what is missing, in the product and in how the project is developed, and the recommended order of work. Last reviewed: December 2026.

```mermaid
flowchart LR
    A["1. Strengthen the IR<br/>(single source of truth,<br/>typed, versioned)"] --> B["2. One calculation<br/>rule registry and a<br/>formula parser"]
    B --> C["3. Widen coverage:<br/>aggregates on Mosaic,<br/>filters, more charts"]
    A --> D["Stable workbook IDs"]
    C --> E["4. Estate scale:<br/>Tableau Server source,<br/>batch runs"]
    F["Development basics:<br/>CI, TUI fixes"] -.-> C
```

## Implementation gaps

### What the tool can migrate

| Area | Today | Missing |
| --- | --- | --- |
| Sources | One direct PostgreSQL `schema.table`; extracts in a .twbx are [imported](operations.md#import-a-packaged-workbooks-data) into a database per workbook | Joins and multi-table extracts in one model, custom SQL, several data sources per workbook, other databases |
| Calculations | Mosaic metrics: `COUNT`, `COUNTD`, `SUM`, `AVG`, totals divided or subtracted, a total divided by a number, rows with one text value ([list](supported.md)) | Nested expressions, `IF`/`CASE` in general, date functions, level-of-detail (`{FIXED …}`), table calculations; the two hour rules need a check in Strategy. Operators can [translate one exact calculation](operations.md#translate-a-calculation-yourself) meanwhile; [reusable rules](#reusable-calculation-rules) are next |
| Default route | One unfiltered horizontal bar with `COUNT` of a text column, on an existing Mosaic model | Other aggregates on Mosaic (blocked by vendor behaviour, [decision 8](decisions.md#8-a-deliberately-narrow-default-route-count-on-one-horizontal-bar)), filters, sorts, colours, several charts per dashboard |
| Charts | Seven recipes on the dashboard-layout route: single number, table, horizontal and vertical bar, line, area and pie, in a fixed layout, with click-to-filter and saved selections ([list](supported.md)) | Sorted or combined charts, other mark types and maps, other filters and actions; parameter controls are preview only |
| Security | None | Permissions and row-level security |
| Scale | One dashboard per run, local files | Reading workbooks from Tableau Server in bulk, estate batches, scheduling |

The [support-a-new-calculation](how-to/support-a-new-calculation.md) and [add-a-chart-type](how-to/add-a-chart-type.md) how-tos show how coverage grows.

### Mosaic schema modeling

**Gap.** `./migrate models` creates one model per table, with an attribute per column and the metrics the rules or translations cover. It does not model several tables in one model, keys, relationships (the joins of a workbook or the foreign keys of a database), hierarchies, or calculated attributes (Tableau's calculated dimensions: labels, buckets, groups). Until it does, the agent skill `t2s-model-schema-in-mosaic` builds such models by hand and records each one as `outputs/mosaic_specs/<database>/model.json`. A schema-modeling module should read the database's schema and the workbook's relationships, produce that same spec deterministically, create the model through the REST API, and check every table and relationship against the warehouse; the recorded specs are its test cases.

### Uploaded data in Mosaic

**Gap.** `--serve-mode upload` sends a .twbx's extract to Strategy as a dataset (a Super Cube), not a Mosaic model: Strategy's public pipeline API (`/api/dataServer/.../pipelines`) imports files only from a URL, while Mosaic Studio's own file upload is not part of it. So an uploaded dataset has the extract's columns but not the workbook's calculated metrics, and the dashboard routes cannot use it. When Strategy documents a file source for pipelines, an upload can feed a Mosaic model the way the warehouse does today, and the metric rules, checks and dashboards follow unchanged. Until then, metrics on uploaded data would need their own creation path, against the dataset.

### Tableau's readings

**Partly done.** `./migrate tableau-readings` replays the SQL Tableau Desktop logged ([Capture Tableau's numbers](operations.md#capture-tableaus-numbers)), on the extract with Tableau's engine or on PostgreSQL; checked on Tableau Desktop 2026.3 logs. Still missing: logs from other Tableau versions; readings for table calculations and other work Tableau does after the query; matching each logged query to its worksheet automatically; and, once a Tableau Server licence exists, [reference capture](#independent-tableau-reference-capture) without Tableau Desktop.

### Coverage of real-world workbooks

**Measured.** Eleven Tableau Exchange accelerators (ENERGY Power Grid Connections, Banking Loans, Insurance Claims, Call Center, Service Desk, Citizen Service Requests, Emergency Calls, HR Headcount, Supply Chain Inventory, and two by Keyrus) were imported, connected to Strategy through SDS and modelled in Mosaic. Every table imported with matching row and value counts, and every model was created with all its columns as attributes. Only one calculation converts with the built-in rules (Store Supply Chain's *Fill Rate*, a ratio of two sums), and one more (*Weekly Cuts*) with a reviewed translation checked against Tableau's logged numbers. The rest are almost all parameter-driven (`CASE [Parameters].[…]`), nested (reading other calculations), table calculations (`LOOKUP`, `WINDOW_*`), level-of-detail expressions (`{FIXED …}`, `{INCLUDE …}`), display strings, or calculated dimensions, and many have captions with characters a metric name cannot hold. In order of reach, the next rules to build are: calculations that read other calculations, plain aggregations of a physical measure (Tableau's default aggregation), parameters with their default value, level-of-detail expressions, and reviewed target names for captions.

### Reusable calculation rules

**Next to clear.** Operators can record the translation of one exact calculation ([Translate a calculation yourself](operations.md#translate-a-calculation-yourself)). A translation matches only the same text: `AVG(DATEDIFF('hour', [opened_at], [resolved_at]))` on other columns, or with other spacing inside a string, needs another one. The next step is rules with typed placeholders, such as `AVG(DATEDIFF('hour', {start:datetime}, {end:datetime}))`, that match any columns of the right type. It needs:

- **A Tableau formula parser.** Today calculations are matched with regular expressions over their text (`onboarded_metrics.py`, `metric_rules.py`, `domain/formulas.py`). A parser that turns a formula into a tree lets a rule match structure, not spelling. This is most of the work.
- **One rule registry.** The Mosaic rules (`onboarded_metrics.lower`), the dashboard planner's rules (`metric_rules.py`) and operator translations are three separate lists today. Built-in and operator rules should share one format and one lookup, and the Supported list should read from it.
- **Typed placeholders and safe substitution.** A rule's text reaches Strategy formulas and warehouse SQL. Placeholders must bind only to columns of the declared type, and substitution must not let a rule name other tables or run statements.
- **Rule identity in the plan.** A plan records which rule and which rule version produced each metric, so that editing a rule changes the identity of the plans that used it ([decision 6](decisions.md#6-the-plan-digest-is-the-identity-of-target-objects)), and models checked with the old version are reported, not silently reused.
- **Tableau values for each rule.** As with translations, a rule needs values read from Tableau, for at least one workbook, before it is trusted; otherwise the SQL and the Strategy formula can share a mistake.
- **Parameters.** Calculations that read a Tableau parameter (such as *Within target*) need a Strategy value the dashboard can change, and its control; dashboard parameter controls are preview only today.

Operator translations already recorded should convert into such rules without being written again.

### Independent Tableau reference capture

Deferred until a Tableau Server or Cloud site is available with the source workbooks published and able to query their warehouse. At that point, automate source-side control replay and worksheet exports against a pinned workbook revision. A case should record the controls Tableau actually applied and the values each named worksheet returned.

When this lands, add a step "Compare with Tableau" to the [migration steps](concepts.md#the-migration-steps), after "Check the numbers".

In the interim, use independent PostgreSQL queries and saved Strategy results to qualify zoned recipes. Check interaction behavior in the Strategy browser. Record this outcome as warehouse and Strategy interaction verification, with Tableau parity pending. The zoned route already supports warehouse reconciliation and selection-action checks. Other routes may still require supplied Tableau exports. [Acceptance policy](migration-policy.md#4-prove-before-accepting)

### The intermediate representation (IR)

The IR (`extraction/workbook_ir.json`, built in `domain/workbook.py`) is sound for today's scope but not yet ready for wider coverage:

1. **It is not the only way the code reads a workbook.** `dashboard_translation.py` and `zoned_dashboard.py` read the `.twb` XML again for panes, sorts, encodings and marks. A new Tableau feature must then be added in several places. *Next step:* move everything visual into the IR, and add an architecture test that forbids XML access outside `adapters/tableau/`.
2. **Worksheets, dashboards and parameters are untyped dictionaries.** At least five modules read keys such as `sheet["mark_types"]` directly, so a renamed key breaks them silently. *Next step:* typed classes (Worksheet, Encoding, Filter, Sort, Zone, Parameter) and a JSON Schema for `workbook_ir.json`, checked when it is written and read.
3. **Calculation rules live in three places** with separate rule names: `compile_workbook` (`domain/workbook.py`), `plan_model` (`adapters/strategy/deploy.py`) and `compile_dashboard_metric` (`domain/metric_rules.py`). Formulas are matched by whole-string regular expressions (`domain/formulas.py`). *Next step:* a small formula parser that produces an expression tree, and one rule registry that all three consult. This is the main obstacle to wider coverage.
4. **IDs change when the workbook changes.** The workbook key is a hash of the file (`workbook_xml.py`), and field IDs and metric names derive from it. A new revision can therefore change generated metric names even when the formula stays the same. *Next step:* key on site, workbook ID and path, and record the revision separately.
5. **IR and run-spec versions lack read-time checks.** The workbook IR and named run spec record their format versions. Their readers currently accept an unknown version. Review decisions and naming overrides already validate their own schema versions. *Next step:* refuse unknown versions and add one upgrade function per format change.
6. **Unrecognized constructs are dropped silently.** *Next step:* keep an `unrecognized` list on each IR object, so coverage reports can count what was not understood.

### Other known gaps in the code

- The target source name `PG_WAREHOUSE` is hard-coded (`pipeline.py`, `deploy.py`).
- `plan_dashboard` (the older two-chart layout) is superseded by `plan_visual_dashboard` and is used only by the `sql` route. Move that route to the newer plan and remove the old one.
- About 335 public functions, mostly outside the core modules, have no docstring.
- Chart authoring depends on the Strategy Library editor's UI. A Strategy upgrade can break it ([decision 9](decisions.md#9-author-charts-by-driving-the-library-editor-in-a-browser)). Each upgrade needs the live checks to be rerun.
- The SDS agent runs below the vendor's sizing on an unsupported host, and trusts all certificates on its own channel ([SDS setup](sds-setup.md#verification-and-support-boundaries)). It is not fit for production.

### The terminal screen (TUI)

`./migrate` without arguments opens a terminal UI. It works, but a review found these improvements, most important first:

| Improvement | Effort |
| --- | --- |
| The confirmation before a live write is a single Enter press and does not name the run, the Strategy host or project, or the stages that will write. Show them, require typing the run name for `run`/`resume`, and make Esc the default. | Small |
| The review list shows raw codes (`SOURCE_EXECUTION_R…`). Show readable titles, and explain why a ready run can still have review items. | Small–medium |
| Forms have no file picker or path check. | Medium |

## Development gaps

- **No automated checks on the remote.** Nothing runs `./dev check` when changes are pushed. *Next step:* a CI job (for example, GitHub Actions) that runs `./dev check` on every pull request.
- **Live behaviour is tested only with recorded responses.** Tests use sanitized Strategy responses in `tests/fixtures/`. Changes to Strategy stages must still be checked against a real development project.
- **No type checking.** Adding a checker such as `mypy`, starting with `domain/`, would catch IR mistakes early.
- **Live runs need shared access.** Teammates need a development Strategy project, its datasource ID and a Mosaic model holding the example table. Agree who provides and maintains these.

## Recommended order

1. **Foundations:** CI, the small TUI safety fixes, stable workbook IDs, version checks on read.
2. **IR:** make it the single source of truth with typed, schema-checked parts.
3. **Rules:** a formula parser and one rule registry, for [reusable calculation rules](#reusable-calculation-rules).
4. **Coverage:** `SUM`/`AVG` on Mosaic (once the vendor behaviour allows), filters, vertical bar and grid, several charts per dashboard.
5. **Scale:** read workbooks from Tableau Server, run batches across the estate, report coverage.

Before starting any of these, read [Design decisions](decisions.md): several gaps exist on purpose, to keep the tool from guessing.

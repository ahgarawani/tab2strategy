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
| Sources | One direct PostgreSQL `schema.table` | Joins, custom SQL, several data sources per workbook, extracts, other databases |
| Calculations | `COUNT`, `SUM`, `AVG`, `MIN`, `MAX` of one column; one conditional count ratio | Nested expressions, `IF`/`CASE` in general, date functions, `COUNTD`, level-of-detail (`{FIXED …}`), table calculations, parameters |
| Default route | One unfiltered horizontal bar with `COUNT` of a text column, on an existing Mosaic model | Other aggregates on Mosaic (blocked by vendor behaviour, [decision 8](decisions.md#8-a-deliberately-narrow-default-route-count-on-one-horizontal-bar)), filters, sorts, colours, several charts per dashboard |
| Charts | Horizontal bar. Vertical bar, pie and grid have entries in `domain/visual_ir.py` but are not qualified | Every other mark type; layout, formatting and interactions (actions) |
| Security | None | Permissions and row-level security |
| Scale | One dashboard per run, local files | Reading workbooks from Tableau Server in bulk, estate batches, scheduling |

The [support-a-new-calculation](how-to/support-a-new-calculation.md) and [add-a-chart-type](how-to/add-a-chart-type.md) how-tos show how coverage grows.

### Independent Tableau reference capture

Deferred until a Tableau Server or Cloud site is available with the source workbooks published and able to query their warehouse. At that point, automate source-side control replay and worksheet exports against a pinned workbook revision. A case should record the controls Tableau actually applied and the values each named worksheet returned.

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

- The target source name `PG_STC_POC` is hard-coded (`pipeline.py`, `deploy.py`).
- `plan_dashboard` (the older two-chart layout) is superseded by `plan_visual_dashboard` and is used only by the `sql` route. Move that route to the newer plan and remove the old one.
- About 335 public functions, mostly outside the core modules, have no docstring.
- Chart authoring depends on the Strategy Library editor's UI. A Strategy upgrade can break it ([decision 9](decisions.md#9-author-charts-by-driving-the-library-editor-in-a-browser)). Each upgrade needs the live checks to be rerun.
- The SDS agent runs below the vendor's sizing on an unsupported host, and trusts all certificates on its own channel ([SDS setup](sds-setup.md#verification-and-support-boundaries)). It is not fit for production.

### The terminal screen (TUI)

`./migrate` without arguments opens a terminal UI. It works, but a review found these improvements, most important first:

| Improvement | Effort |
| --- | --- |
| The confirmation before a live write is a single Enter press and does not name the run, the Strategy host or project, or the stages that will write. Show them, require typing the run name for `run`/`resume`, and make Esc the default. | Small |
| Esc at the top level quits without asking, while Esc means "back" everywhere else. Ask before quitting. | Small |
| After an operation, the result is hidden behind "Operation completed." Open the new run or show its state and next step. | Medium |
| The review list shows raw codes (`SOURCE_EXECUTION_R…`). Show readable titles, and explain why a ready run can still have review items. | Small–medium |
| Forms label fields with command-line flags (`--source *`) and have no file picker or path check. | Medium |
| Debug, tools and the glossary are reachable only through F2. Give them a tab or list them on the overview. | Small |

## Development gaps

- **No automated checks on the remote.** Nothing runs `./dev check` when changes are pushed. *Next step:* a CI job (for example, GitHub Actions) that runs `./dev check` on every pull request.
- **Live behaviour is tested only with recorded responses.** Tests use sanitized Strategy responses in `tests/fixtures/`. Changes to Strategy stages must still be checked against a real development project.
- **No type checking.** Adding a checker such as `mypy`, starting with `domain/`, would catch IR mistakes early.
- **Live runs need shared access.** Teammates need a development Strategy project, its datasource ID and a Mosaic model holding the example table. Agree who provides and maintains these.

## Recommended order

1. **Foundations:** CI, the small TUI safety fixes, stable workbook IDs, version checks on read.
2. **IR:** make it the single source of truth with typed, schema-checked parts.
3. **Rules:** a formula parser and one rule registry.
4. **Coverage:** `SUM`/`AVG` on Mosaic (once the vendor behaviour allows), filters, vertical bar and grid, several charts per dashboard.
5. **Scale:** read workbooks from Tableau Server, run batches across the estate, report coverage.

Before starting any of these, read [Design decisions](decisions.md): several gaps exist on purpose, to keep the tool from guessing.

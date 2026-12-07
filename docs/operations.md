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

## Using the terminal screen

`./migrate` with no arguments opens a terminal screen with the same operations as the commands. Each form shows the equivalent command (F6), so you can repeat it in a script.

| Key | Action |
| --- | --- |
| Tab / arrow keys | Move between pages and items |
| Enter | Open the selected item; in a form, edit the field |
| D | Raw data of the selected item |
| / | Filter the list (submit empty text to clear) |
| N | New plan |
| G | Run or resume the selected run. **Writes to Strategy**; a confirmation screen comes first |
| F2 | All operations, including debugging and tools |
| F3 | Output of the last operation |
| F5 / F6 | Submit a form / show its command line |
| F8 | Environment checks |
| ? / F1 | Keyboard help / reference help |
| Esc | Back. At the top level it exits |
| Q | Exit |

Known rough edges are listed in [Gaps and next steps](roadmap.md#the-terminal-screen-tui).

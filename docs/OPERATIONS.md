# Run and verify a migration

Use this guide for one named dashboard run. Start from a configured checkout and a native Tableau workbook. Planning and inspecting saved artifacts work offline. Running a deployment contacts Strategy and can create or change persistent objects. [Setup and installation](../README.md)

## Prepare the source and references

For a first run, use the supported Mosaic pattern. Choose one direct PostgreSQL table already present in a published Mosaic model. Create a worksheet with a discrete category on Rows, a supported aggregate on Columns and Bar as the mark. Put only that worksheet on the dashboard. The default route expects an unfiltered horizontal bar. For the qualified Requests example, the grouping is agency and the calculation is `COUNT([unique_key])`. A nullable key makes the distinction from a row count observable.

Save the native workbook under `inputs/`. Export a genuine two-column worksheet crosstab from Tableau at the same grain, preserving its header, delimiter and values. Save it under `inputs/` as a TSV. The commands below assume filenames you supply. The automatic reference profile applies to the single-COUNT example. Other supported cases use a reviewed validation profile with source SQL, exports, metric aliases and tolerances.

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

Review the physical source table, field identities, aggregation and selected dashboard. Use `--dashboard` to select among several dashboards. A preview leaves target bindings unresolved. A run in `needs_reference` can accept an export later with `./migrate configure requests --tableau-export inputs/requests.tsv`. For `needs_review`, inspect the exceptions and correct the source or resolve the unsupported case. Choose a new run name for revised inputs.

## Execute and reconcile

Configure the warehouse and Strategy connection from the root environment template. Confirm the Strategy project and warehouse datasource ID. For cloud access through SDS, verify that the agent can reach the warehouse. Acquire the genuine Tableau reference and confirm the intended Strategy target before running the following commands. [Environment template](../.env.example) · [SDS setup](SDS_SETUP.md)

```bash
./migrate doctor --live
./migrate run requests --until model-check
./migrate inspect requests model
./migrate resume requests
./migrate inspect requests visual-recipe
./migrate inspect requests validation
```

The first execution verifies the existing model and reconciles its results. Resume creates the target dashboard, authors the visual and checks the reopened object. At planning time, `--no-publish` suppresses adding the verified dashboard to your Library. Target creation still happens during execution.

| Decision | Inspect |
| --- | --- |
| Is this the right model? | Match the configured Strategy datasource ID, physical schema and table, then inspect the saved model ID. Schema onboarding is a separate operator action. |
| Are the values equivalent? | Compare the saved target query, independent warehouse reference and genuine Tableau export at the same grain, filters and tolerances. Check null groups and missing categories. |
| Was the visual saved correctly? | Inspect the saved dashboard/report IDs, reopened chart bindings, versioned visual recipe and reconciliation report. |
| Can the result be accepted? | Record which checks passed. Layout, selectors, prompts, drilldown, user permissions and row-level security each need specific evidence when in scope. |

## Diagnose, resume or revise

| Situation | Action |
| --- | --- |
| Worker failed or execution was interrupted | Use `./migrate status requests` and `./migrate inspect requests logs --stage visual --tail 80`, substituting the failing stage. Inspect saved target IDs and vendor outcomes before `resume`. |
| Inspect a stage boundary | `./migrate debug requests checkpoint` saves the current context. `debug requests step` executes the next pending stage. `debug requests replay --stage model` reads a retained snapshot offline. |
| Repeat a comparison | `./migrate validate requests` re-queries existing targets. A debugger rerun of one stage invalidates downstream acceptance. Target-writing retries require explicit `--allow-writes`. |
| Source changed or target retired | Create a new named plan for the revised inputs. For an investigation from pinned snapshots, use `./migrate debug requests fork --name requests-investigation`. |
| Resolve an inventory finding | Use `./migrate sync`, `reviews` and `review-template ID --output outputs/decision.json`. Review the decision and apply with `review-apply --file outputs/decision.json`. |

Named run artifacts live in `outputs/runs/<name>/`. Use `./migrate artifacts requests` to list available files and `./migrate --json status requests` for machine-readable status. The mixed, explicit SQL, workbook and zoned workflows have different prerequisites and stage sequences. Use the route table and the relevant command’s `--help` before selecting one. [Routes and artifact layout](LOW_LEVEL_DESIGN.md)

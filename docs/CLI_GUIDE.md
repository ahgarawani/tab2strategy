# One CLI for migration control

Use `./migrate` from the project directory in Ubuntu/WSL. It runs the existing
Python environment and adapters. You no longer need to invoke individual scripts
for the supported migration workflow.

## Launch the tabbed interface

```bash
./migrate
```

Bare `./migrate` is the TUI entry point. `./migrate menu` is no longer a command.
Explicit subcommands remain non-interactive CLI operations; bare invocation in a
non-terminal prints help rather than waiting for keyboard input.

The main pages follow the migration workflow: **Overview**, **Source inventory**,
**Migration runs**, **Review queue**, and **Files & evidence**.

Overview shows recorded counts and explains the purpose of each workspace. Select
one and press Enter to open it. Migration runs contains the run list; Enter opens
that run's stages and debugging controls. **Esc returns to the run list**, preserving
its selection. Debugging is no longer a separate top-level destination.

Up/Down selects a row. At 110 columns or wider, a **Details** pane shows readable,
labeled information for that row. Enter opens full details (or opens the selected
workspace/run). **D** opens the original raw data separately. File contents remain
available in Files & evidence. Left/Right or Tab changes main pages; `/` filters the
list, and PgUp/PgDn scrolls Details. **?** shows all current-page and global keys.

| Page | Purpose | Main actions |
| --- | --- | --- |
| Overview | Choose the next workspace using recorded counts and next steps | Enter open workspace; N plan |
| Source inventory | Open a workbook, then a dashboard, then its worksheets. Each dashboard and worksheet shows the recorded migration state and reason. | Enter drill down; Esc back; W preview dashboard or run workbook; F type; T state; R sync; A evidence |
| Migration runs | Plan, execute and validate a workbook migration | N plan; C references; G run/resume; V validate; Enter stages |
| Run stages (inside a run) | Step through stages and inspect saved boundaries | S step; C continue; B breakpoint; P pause; H history; I trace; U rerun; K fork; Esc back |
| Review queue | Inspect recorded reasons and supplied human decisions | T template; A apply decision |
| Files & evidence | Read saved files for a run or source object | O choose run; Enter read; D raw data |

**F1** opens reference help and **F8** opens environment checks; Esc returns to
where you were. These utilities sit outside the main workflow. In environment
checks, L explicitly requests read-only live discovery. **Q** exits when idle.

The compact header leaves room for records. Short windows reduce live output to
its latest line (F3 expands it). Arrows at the ends of the tab strip indicate more
pages. The heading shows the selected row and total visible rows. Empty searches
explain how to clear the filter.

Browsing does not build a command or require a submit step. Planning and operations
that need input use forms. Required fields have an asterisk; Enter edits a value,
Left/Right changes choices and **F5 submits the operation**. F6 is an optional CLI
reference, not a step required for execution. Real run/resume and explicit stage
rerun actions describe their effects before submission.

Long operations run in a separate CLI process. The workspace remains open for
browsing while it shows progress and elapsed time. **F3** opens the operation's
output/result, including failures. **P** requests a pause at the next stage boundary
for Continue or normal Run/Resume operations. **X** interrupts the active operation; inspect
journals before retrying uncertain vendor outcomes. Leaving the workspace while an
operation is running is blocked so it cannot be abandoned accidentally.

Migration runs show a progress bar, current stage, and estimated time remaining.
The estimate uses the remaining stages and adjusts to the pace of completed
stages. Short operations with no stage estimates display activity and elapsed time.

**F2** opens all operations; read-only browsing actions display their results
immediately. **F4** opens the current page's advanced operation options, including
every CLI argument. Both use the same CLI handlers and parser registry. Forms are
for entering parameters, not the default navigation model. All CLI capabilities
remain available through these advanced options.

Within a run, H offers a local checkpoint capture or selects an existing immutable
boundary, then an artifact from that boundary.
I selects a source object and shows its matching saved definitions across stages.
These are historical reads. S/Continue execute real stages; U explicitly reruns a
selected stage and invalidates downstream checks. K creates an offline isolated
fork. Read the [stage debugger guide](PIPELINE_DEBUGGER.md) for exact replay,
prerequisite and vendor-write safeguards.

F1 opens reference help. The same explanations are callable without the TUI:

```bash
./migrate glossary grain
./migrate glossary debug_paused
./migrate glossary --section states --pager
./migrate help debug
./migrate debug my-lab
./migrate debug my-lab step
```

Terminals need at least 72 columns × 18 rows; narrower windows display resize
instructions while preserving the active operation. Terminals without curses use
numbered pages, with immediate output for read-only lists. Color-disabled terminals
still highlight selection. No new dependency is required.

Environment checking is also available through `./migrate doctor`. `doctor --live`
adds real read-only Strategy discovery. It does not install packages, start
containers or establish complete warehouse connectivity.

For presentation-specific steps and the two rehearsal workbooks, use the [team walkthrough](team/MEETING_WALKTHROUGH.md).

## The normal workflow

To run a complete local workbook, open **Source inventory**, select the workbook,
and press **W**. The equivalent command is:

```bash
./migrate run-workbook --source path/to/workbook.twb --name workbook-run
```

This checks the live Mosaic model tables before considering metric creation.
An exact binding uses the configured Strategy datasource ID and the physical
PostgreSQL schema and table. The report covers every dashboard and its worksheets,
including pages held for missing, unresolved, or ambiguous bindings. It is saved
at `outputs/workbook_runs/<name>/result.json`. A partial or held workbook run
returns exit status 2.

Use `--profiles profiles.json` with a JSON object mapping dashboard names to
qualified mixed validation profiles. The profile selects an existing model and
supplies genuine Tableau references. Eligible plans still pass the existing
formula, visual and validation guards. Prepare missing tables through schema
onboarding before running the migration. An ordinary Mosaic `run` can also reuse
an exact verified existing model.

Use `scripts/onboard_mosaic_table.py` for the separate, authorized setup of a direct
PostgreSQL table in Mosaic. It saves and verifies the physical binding before any
Tableau calculations are applied. `scripts/migrate_onboarded_metrics.py` adds
supported calculations to that published model and reconciles two or more
specified groups against read-only PostgreSQL queries. Pass the parent of the
per-table reconciliation directories as `--semantic-evidence` to show those
results in the dashboard inventory.

Use `scripts/deploy_mosaic_visual.py --worksheet-only` to qualify a native
horizontal bar from a larger page. Author it with `scripts/author_visual_dashboard.py`
and compare the saved chart with SQL and a Tableau crosstab using
`scripts/qualify_mixed_dashboard.py chart-check`. The worksheet result appears
under its source dashboard while the page keeps its own migration status.

Successful Strategy authoring retains the adapter revision, compiled visual
instructions, executed steps, and saved-view evidence in `visual-recipe.json`.
Read it with `./migrate inspect RUN visual-recipe` or from the run evidence menu.

For a fixed-layout page backed by a reconciled Mosaic model, the zoned dashboard
recipe reads each worksheet's mark, metric, grouping, and position directly from
Tableau. It supports metric-only KPI cards, discrete grids and bars, and calendar
month line and area charts. It also supports a Tableau select-to-filter action
that targets the other visuals on the page.

For the meeting demo, open **Source inventory → Telecom Operations Review** and
highlight **Service Impact Explorer**. Press **W**, enter a fresh run name, and
press **Enter** to show the offline migration plan. It shows the exact Strategy
objects it will create and reuse, including metric IDs and Tableau formulas, derived
attributes, chart positions, filter targets, and the checks required for acceptance.
Use **PgUp/PgDn** or **↓/↑** to review it. **Enter** on the plan starts the real
migration. **Esc** saves the plan locally and returns to inventory. **F3** shows
live progress and the result. To execute a previously saved plan, press **F2**
and choose **Execute native dashboard plan**.

```bash
.venv/bin/python scripts/deploy_zoned_dashboard.py \
  --source SOURCE.twb --dashboard 'Dashboard name' --model MODEL_EVIDENCE --output TARGET_EVIDENCE
.venv/bin/python scripts/author_zoned_dashboard.py --dashboard TARGET_EVIDENCE
for stage in add-headers wire-actions format-numbers color-marks; do
  .venv/bin/python scripts/author_zoned_dashboard.py --dashboard TARGET_EVIDENCE "--$stage"
done
.venv/bin/python scripts/validate_zoned_dashboard.py \
  --dashboard TARGET_EVIDENCE --model MODEL_EVIDENCE --check-actions
.venv/bin/python scripts/author_zoned_dashboard.py --dashboard TARGET_EVIDENCE --verify-actions
```

The final verification retains the saved visual types, relative geometry, model
bindings, warehouse comparisons and browser selections in the evidence directory.
This acceptance profile measures native visual types, bindings and layout.

Assess an unfamiliar workbook before creating a run:

```bash
./migrate assess --source inputs/demo/example.twbx
./migrate assess --source inputs/demo/example.twbx --dashboard 'Revenue' --json
```

The assessment uses the same offline Mosaic and report-local SQL checks as
`plan`. It reports the first planning failure for each route and ranks repeated
failures by the number of affected dashboards. The JSON output includes marks,
shelves, encodings, both workbook fingerprints, and the matched adapter rules.
These source details remain available when a route stops before inspecting charts.
A matched route still needs genuine Tableau references. Evaluate the mixed route
with `plan --route mixed --validation PROFILE.json` and its existing Mosaic evidence.
Assessment makes no vendor calls and creates no run. In the TUI, open **F2** and
choose **Assess workbook routes offline**.

Create your Tableau workbook and save its genuine two-column crosstab first. For
the current single-COUNT Mosaic exercise:

```bash
./migrate plan \
  --source inputs/demo/my_mosaic_lab.twb \
  --name my-mosaic-lab \
  --tableau-export outputs/training/tableau_exports/requests.tsv

./migrate inspect my-mosaic-lab ir --pager
./migrate inspect my-mosaic-lab model-plan
./migrate inspect my-mosaic-lab visual-plan
./migrate run my-mosaic-lab
./migrate status my-mosaic-lab
```

`plan` is offline. It extracts source metadata, checks the adapter's supported
pattern, snapshots the source/reference and stores a named run under
`outputs/runs/my-mosaic-lab`. It infers dashboard/worksheet only when unambiguous.
For multiple dashboards supply `--dashboard 'Exact source name'`. A plan creates
no vendor objects and requires no credentials. Preview target IDs are unresolved;
placeholder bindings are not vendor evidence.

`--tableau-export` reads the actual header and makes a strict validation profile
for a single direct COUNT. It preserves a snapshot of the real export. It does not
invent Tableau values. For another qualified contract, supply an existing reviewed
profile with `--validation config/profile.json` instead. The profile must cover
all visual metrics with genuine Tableau exports and explicit tolerances.

`run` explicitly authorizes the plan's real Strategy operations. The default route
requires a published, queried and reconciled cached Mosaic model. It then creates
a model-backed report/dashboard, authors the native bar through the headless editor,
reopens it, verifies actual bindings/values and publishes the numerically qualified
result to your own Library. `--no-publish` on plan creation omits Library publication;
it does not omit persistent report/dashboard creation.

By default, the qualified route is one unfiltered horizontal bar over a physical
text grouping with a supported cached text-key COUNT. General SUM/LOD/parameter
conversion is not inferred. Unsupported source patterns become a rejected plan
with inspectable artifacts, not a silent SQL substitution.

## Stop between stages and resume

```bash
./migrate run my-mosaic-lab --until model-check
./migrate inspect my-mosaic-lab model
./migrate inspect my-mosaic-lab validation
./migrate resume my-mosaic-lab
```

Other stop points are `model`, `dashboard`, `visual`, and `dashboard-check`, when
part of the selected route. Resume skips completed creation stages and retains
adapter journals. The adapters still guard partial/unknown vendor outcomes; the
CLI does not delete their journals or guess a recovery.

Changing the original source blocks execution of the old plan. Create a new named
run for a deliberate source revision. Snapshot tampering also blocks execution.
A per-run lock prevents two writers. Reference changes are accepted only before
deployment begins:

```bash
./migrate plan --source inputs/demo/my_mosaic_lab.twb --name inspect-first
./migrate configure inspect-first --tableau-export outputs/training/tableau_exports/requests.tsv
./migrate run inspect-first
```

If one exact qualified model has matching source/semantic-plan provenance in local
journals, the CLI can reuse that identity. The deployment adapter must still verify
the real target. Multiple matching model identities are not automatically chosen;
retired IDs cannot be revived by retained journals. Reuse does not skip fresh
reconciliation of the selected source/reference context.

## Inspect artifacts without hunting through directories

```bash
./migrate artifacts my-mosaic-lab
./migrate inspect my-mosaic-lab ir
./migrate inspect my-mosaic-lab ir --path fields
./migrate inspect my-mosaic-lab ir --path fields.0.formula --json
./migrate inspect my-mosaic-lab exceptions
./migrate inspect my-mosaic-lab model-plan
./migrate inspect my-mosaic-lab visual-plan
./migrate inspect my-mosaic-lab model
./migrate inspect my-mosaic-lab dashboard
./migrate inspect my-mosaic-lab validation
./migrate inspect my-mosaic-lab logs --stage visual --tail 80
./migrate inspect my-mosaic-lab screenshot
```

Aliases select actual deployed artifacts when available, otherwise offline previews.
The offline exceptions report describes the semantic compiler's scope; a visual
operation listed there must be checked against the separate visual adapter plan.
It does not mean all other adapters lack that capability.

`--pager` displays long content in terminal-sized pages. Enter advances and q stops.
`--path` selects dot-separated JSON keys/list indices. A listed relative artifact
filename is also accepted. PNG/PDF/package inspection prints the local file path
for its native viewer rather than binary bytes.

Existing evidence is browsable too:

```bash
./migrate inspect outputs/mosaic/curated_requests ir
./migrate artifacts outputs/dashboard/curated_mosaic_requests
./migrate inspect outputs/dashboard/curated_mosaic_requests validation
```

A dashboard/model inventory ID with an evidence path can be used as the subject.
Browsing is confined to output directories. Paths escaping the selected folder,
including symlinks, are rejected. Credentials are redacted from CLI output and
new subprocess logs; old evidence is not rewritten.

## Inspect progress, inventory and human review

```bash
./migrate runs
./migrate status my-mosaic-lab
./migrate sync
./migrate status
./migrate list --kind dashboard
./migrate list --kind calculation --search Requests
./migrate list --kind mosaic_model --json
./migrate list --limit 0
./migrate show ACTUAL_OBJECT_ID
./migrate reviews
```

The estate view is a local index of retained evidence, not a fresh vendor probe.
CLI runs register their sources and model/dashboard journals. Retired objects stay
excluded even though their evidence remains on disk. A run can pass all its
configured stages while a dashboard still awaits visual, functional and security
acceptance. No numerical success is promoted to full migration equivalence.

Review commands remain available:

```bash
./migrate review-template ACTUAL_REVIEW_ID --output outputs/decision.json
./migrate review-apply --file outputs/decision.json
./migrate review-overlay --output outputs/approved_names.json
```

An actual human must supply the reviewer, reason and decision. These commands
record existing supported actions; they do not approve business meaning, merge
metrics, execute arbitrary SQL or waive remaining acceptance gates. Applying an
overlay to a semantic deployment remains a separate adapter operation; the current
one-bar COUNT pipeline does not automatically consume review overlays.

## Fresh validation and troubleshooting

```bash
./migrate validate my-mosaic-lab
./migrate inspect my-mosaic-lab logs --stage model-check
./migrate inspect my-mosaic-lab logs --stage dashboard-check
./migrate resume my-mosaic-lab
```

`validate` requires existing targets and runs only model/chart checks. It does not
create persistent models/dashboards, author charts or publish to Library. Query
APIs may create transient execution instances. It updates reconciliation evidence
and reports incomplete pipeline stages accurately.

A failed stage returns a nonzero exit code, preserves logs and prints the inspect
and resume commands. Do not modify status flags to bypass failure. Unknown partial
writes or UI states may still need operator investigation. Source exports, licenses,
vendor privileges and source connectivity remain external dependencies.

## Explicit SQL route

The older two-horizontal-bar report-local adapter remains accessible only by an
explicit route choice and a reviewed matching validation profile:

```bash
./migrate plan --source inputs/demo/nyc311_resolution.twb \
  --name resolution-sql --route sql --dashboard 'NYC311 Resolution' \
  --validation outputs/curated_demo/resolution_validation_profile.json
./migrate run resolution-sql
```

This route does not consume Mosaic. It is not selected automatically after Mosaic
rejection. It retains the existing bounded two-chart source/formatting constraints.

## Color and machine output

```bash
./migrate status --color always
./migrate status --color never
./migrate status --json
./migrate status my-mosaic-lab --json
```

Automatic color is enabled in an interactive terminal and disabled for redirected
output. `NO_COLOR` and `--no-color` are supported. Passed stages are green, pending
or incomplete states yellow, failures red, and headings cyan. Meaning is always
written in words, so color is not required to interpret state. JSON is always
ANSI-free; pipeline progress goes to stderr and the result/error JSON goes to stdout.

Bare interactive launch and CLI JSON mode are separate; use explicit commands for automation.

## Verification

The CLI has completed a genuine cloud model-reuse, report/dashboard creation,
native-bar authoring, resume and exact Tableau/PostgreSQL reconciliation run.
Standalone validate also passed. An initial invalid target name and a transient
editor loading timeout remain in the evidence rather than being hidden. The
temporary dashboard/report were removed afterward; their successful history is
labeled retired. Current local verification: 105 tests, including PostgreSQL
contracts. These results do not establish general visual or security equivalence.

Legacy `python -m service.cli control ...` delegates to the same CLI, so existing
JSON inventory callers remain usable.

## Refresh platform inventory

`./migrate sync` rebuilds the local evidence index. To take a new read-only
Strategy project snapshot and rebuild against the objects visible to the
configured account, run:

```bash
.venv/bin/python scripts/refresh_platform_inventory.py
# Also back up and clear the local sync event log:
.venv/bin/python scripts/refresh_platform_inventory.py --clear-events
```

Backups are stored under `outputs/control/backups`. Human decisions, source
files and execution journals survive. Strategy dashboards appear separately as
`strategy_dashboard`; Mosaic models include objects without local migration
journals. Presence establishes existence at the recorded observation time only.
Retained targets absent from the snapshot are excluded from the active index;
absence can reflect permissions and does not prove deletion. Ordinary sync uses
the saved snapshot until this refresh command is run again.

Tableau inventory still comes from the configured local Desktop workbook files.
This command does not enumerate a Tableau Server/Cloud site or prove execution
of every local workbook in Desktop.

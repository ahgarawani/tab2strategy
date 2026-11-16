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

The horizontal pages are **Overview**, **Pipeline**, **Inventory**, **Artifacts**,
**Reviews**, **Tools** and **Learn**. Left/Right or Tab changes pages; Up/Down selects
an action and Enter opens its form. F1 jumps to Learn. Esc returns or exits.

Each form is generated from the actual CLI argument registry, including optional
flags, choice values, output format and color settings. Enter edits text or toggles
a value; Left/Right cycles choices. Required fields have an asterisk. **F5 executes**
the operation; **F6 shows the full equivalent CLI command**. No vendor action runs
just because you switch tabs, open a form or read a definition. Form values remain
available when you return to the same action. Commands use the same handlers as
the CLI, stream their ordinary output/progress, and then return to the same page.

All CLI operations are available from these pages: planning/configuration,
execution/resume/validation and stop points, inventory filters/object details,
artifact JSON selection/paging/log tails, review templates/decisions/overlays,
environment checks, image comparison, command help, and glossary searches. Global
JSON/color flags are present in the forms too. Tests compare the CLI parser's
complete command/argument set against the TUI registry so additions cannot silently
be omitted from the interface.

Learn explains terminology and every displayed state, including IR, model versus
schema, cached versus live, source/target IDs, snapshots, hashes, journals, uncertain
writes, acceptance gates and retired evidence. Press `/` on Learn to search. Read
any definition with Enter; its equivalent CLI lookup is displayed. The same content
is callable without the TUI:

```bash
./migrate glossary grain
./migrate glossary succeeded
./migrate glossary --section states --pager
./migrate glossary --json
./migrate help inspect
./migrate modes
```

Unsupported or small terminals use numbered pages and forms with the same action
and argument registry. Color-disabled terminals still highlight selection through
reverse video. No new dependency is required.

Environment checking is available from Tools and through `./migrate doctor`.
`doctor --live` adds real read-only Strategy discovery. It does not install packages,
start containers or establish complete warehouse connectivity.

## The normal workflow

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

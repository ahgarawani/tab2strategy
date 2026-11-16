# Stage debugging and historical replay

The debugger pauses **between pipeline stages**. It exposes saved configuration,
source/target identifiers, stage attempts, logs, plans, IR and reconciliation files.
It does not attach to Python stack frames or let you edit arbitrary live variables.
Changing a source or reference still requires a new plan; debugging cannot bypass
source fingerprints, review gates, prerequisites, run locks or retired-object checks.

## Step through a new run

First create an offline plan and attach genuine Tableau references using the normal
operating-guide exercise. Then:

```bash
./migrate debug my-lab
./migrate debug my-lab checkpoint
./migrate debug my-lab step
./migrate debug my-lab replay --stage model
./migrate inspect my-lab model
./migrate debug my-lab step
```

Checkpoint saves the current local context without executing any stage. It is
labeled `checkpoint`, not presented as reconstructed historical vendor execution.
The first step deploys/verifies the Mosaic model using the existing adapter. The
second step reconciles its values. Each step executes one pending stage, saves a
before/after context and returns control. Step/continue contact real Strategy;
status and replay do not. No vendor calls are made simply by opening the debugger.

## Breakpoints and pause

```bash
./migrate debug my-lab breakpoints --breakpoints dashboard,visual
./migrate debug my-lab continue
./migrate debug my-lab pause
./migrate debug my-lab continue
```

Continue stops **before** a breakpoint. Continuing from that pause crosses the
current breakpoint once, then observes subsequent ones. Pause can be requested
from another terminal while a stage runs, including a normal Run/Resume: that stage finishes, and execution stops
at the next stage boundary. It does not interrupt a vendor transaction halfway
through. Clear configured breakpoints with `--breakpoints none` (or `--breakpoints ''`) in the CLI.

## Inspect what existed at an earlier boundary

```bash
./migrate debug my-lab replay
./migrate debug my-lab replay --snapshot 2 --artifact extraction/workbook_ir.json
./migrate debug my-lab replay --stage dashboard --object 'Requests by Agency'
```

Status lists snapshot IDs. Replay can select a stage, one snapshot, an exact source
object name or a framework inventory ID. Object views select matching definitions
from saved JSON artifacts; they do not imply that a metric can execute independently
of its source, model or dashboard dependencies. An explicit artifact is read from
the latest selected saved boundary, not from the current output file. Manifests
include changed/deleted paths and hashes; content-addressed blobs retain redacted
versions without copying unchanged files at every boundary. Credentials and the
process environment are not exposed as debugger variables.

Older runs lack boundary snapshots. Their current artifacts remain inspectable,
but past values cannot be reconstructed or presented as historical snapshots.
Replay remains available for retired runs and performs no deployment.

## Rerun one stage or fork a whole run

```bash
# Re-query the model; downstream stages/checks become pending.
./migrate debug my-lab rerun --stage model-check
# Explicitly permit a target-writing stage retry using retained target journals.
./migrate debug my-lab rerun --stage visual --allow-writes
# Offline new plan from pinned source/reference snapshots; no old target journals copied.
./migrate debug my-lab fork --name my-lab-investigation
./migrate debug my-lab-investigation step
```

Rerun requires successful prerequisites. Check-only reruns do not publish to your
Library. A rerun invalidates downstream acceptance; it never labels old checks as
fresh. Target-writing reruns require `--allow-writes` and preserve adapter journals,
so unknown vendor outcomes still need investigation rather than blind recreation.
Fork is the way to repeat extraction or the entire run with isolated target journals.
Exact qualified model reuse remains possible under the normal provenance rules.

To select another supported source dashboard/worksheet, use fork with `--dashboard`
and/or `--worksheet`, or `--object INVENTORY_ID` for a dashboard/worksheet. Unsupported
selections are rejected and recorded for review by the normal planner. Field/metric
IDs are inspection selections, not executable fragments with invented dependencies.

## Prepared local walkthrough

The local run `debug-walkthrough` was forked offline from the genuine Requests
source and its saved reference exports. It has one explicit checkpoint and
breakpoints at `model-check` and `dashboard`. No vendor stage has executed in this
run. Its existence is a local UI/debugging exercise, not new migration evidence.

1. Launch `./migrate`, select `debug-walkthrough` in Overview/Pipeline and press
   Enter. Debug shows the pending stages and current source/target context.
2. Press H, choose the saved checkpoint (rather than Capture current context),
   then choose `extraction/workbook_ir.json`. Inspect the field definitions.
3. Return to Debug and press I. Select Requests to trace its saved definitions
   through extraction, object mappings, Mosaic planning and visual planning.
4. Browse Artifacts to inspect the current files separately from saved history.
5. S executes the first real vendor stage. Use it only when you intend to contact
   Strategy; the preceding walkthrough is entirely local.

This named run and its evidence are ignored local assets. A clone can create an
equivalent exercise with fork/checkpoint after supplying a genuine supported
source and Tableau reference results.

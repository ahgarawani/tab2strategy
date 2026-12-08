---
name: stc-diagnose-run
description: Find out, read-only, why a migration run, workbook run or zoned dashboard run failed or went to review, and say what to do next, from the run's journals, logs, retained artifacts and the stage debugger. Use when a run shows failed, needs attention, or a command stopped with an error. Never reruns or resumes anything itself.
---

# Diagnose a run

Everything here reads local files; nothing contacts Strategy except `doctor --live`, which only reads. Do **not** run `run`, `resume`, `run-zoned`, `run-workbook`, or `debug … step|continue|rerun`: those write to Strategy. Recommend them to the user instead.

## Find the run

```bash
./migrate runs                       # every run and its state
./migrate status RUN                 # one run: stages, state, next step
./migrate progress                   # dashboards and what blocks each
ls outputs/zoned_runs/ outputs/workbook_runs/ 2>/dev/null
```

## Read what happened

- `./migrate inspect RUN` lists what the run kept (IR, plans, evidence, logs); `./migrate artifacts RUN` lists files.
- `./migrate debug RUN status` shows each stage; `./migrate debug RUN replay --stage STAGE` replays a saved boundary without writing; `--artifact PATH` reads a file as it was at that boundary.
- Zoned runs: `outputs/zoned_runs/RUN/` holds `plan.json`, `result.json` and the worker logs.
- Mosaic model creation: `outputs/mosaic/<folder>/logs/<table>-<worker>.log` and each table's `deployment.json`.
- Workers write their whole output to the log beside their journal: read the end of the log first, then the first traceback.

## Classify the cause

| Signal | Usually | Next |
| --- | --- | --- |
| `doctor` not OK, 401/403, connection refused | settings, sign-in, SDS or warehouse down | `docs/troubleshooting.md`, `./migrate doctor --live` |
| "No reconciled Mosaic metric", "needs a qualified rule" | a model or metric is missing | `./migrate models`, `stc-translate-calculations` |
| "Unsupported visual binding", sort, composite marks | no chart recipe | `stc-replicate-dashboards` |
| reconciliation mismatches | numbers differ | compare the group values in the run's evidence with warehouse SQL; check NULL and empty groups, rounding, date grain |
| journal conflict, "differs; refusing" | the plan changed after objects were created | do not delete journals; explain and ask |
| timeout, 5xx | Strategy busy | resuming with the same run name is safe: journals make it idempotent |

## Report

State the cause in one sentence, the evidence (file and line, or the message), and the exact next command, marking whether it writes to Strategy. If the cause is a gap in the tool, name the roadmap item.

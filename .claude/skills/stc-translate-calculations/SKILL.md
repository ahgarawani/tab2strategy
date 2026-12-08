---
name: stc-translate-calculations
description: Convert Tableau calculations the deterministic Mosaic rules cannot (the "!" lines of ./migrate models) into Strategy metric formulas, recorded as operator translations that the pipeline then reuses on its own. Use while migrating a workbook whose models preview lists unconverted calculations. Not for calculated dimensions (labels, buckets) or table calculations, which have no route yet.
---

# Translate Mosaic calculations

Until reusable calculation rules exist (`docs/roadmap.md`, "Reusable calculation rules"), a calculation that no built-in rule converts can be translated by hand: a Strategy formula, the PostgreSQL that computes the same number, and values read from Tableau. A saved translation is deterministic from then on: `./migrate models` converts that exact calculation in any workbook without help.

Read `docs/operations.md#translate-a-calculation-yourself` for the mechanics. This skill is about doing it well.

## Steps

1. **List what needs translating:**
   ```bash
   ./migrate models --source "inputs/WORKBOOK.twbx"
   ```
   Calculations already covered by a rule or a saved translation show as `✓` and need nothing: `./migrate translations` lists what is saved, so never translate one twice. Work through the `!` lines. Skip the calculated dimensions it lists separately, and anything using `RUNNING_*`, `WINDOW_*`, `LOOKUP`, `INDEX`, `RANK` or `{FIXED …}`: record them as not migrated.

2. **Order the work:** calculations that other calculations read first (a formula reading `[Calculation_…]` or `[LinPack_…]` depends on another field; translations cannot read other calculations yet, so translate the inner one into plain columns, or record the outer one as not migrated). Then those the dashboards use most (`./migrate assess --source …`).

3. **Understand the Tableau meaning exactly.** Look up each function in Tableau's documentation when unsure. Traps that change numbers:
   - `DATEDIFF('hour', a, b)` counts hour **boundaries crossed**, not elapsed hours. Same for day, month, year.
   - `AVG(IF … THEN 1 ELSE 0 END)` versus `AVG(IF … THEN 1 END)`: the second ignores the other rows.
   - `COUNTD` ignores NULL; `COUNT` counts non-NULL values, not rows.
   - `TODAY()` and `NOW()` change every day: a translation is fine, but its Tableau readings must be taken the same day as the warehouse check.
   - `ZN(x)` is `COALESCE(x, 0)`; integer division in Tableau is real division.
   - Parameters (`[Parameters].[…]`) cannot be translated yet: record as not migrated, and mention the default value.
   If the readings from `stc-capture-tableau-readings` contain the query for this field, **read Tableau's SQL**: it is Tableau's own definition. Write your `--sql` to compute the same thing.

4. **Get Tableau values** (`stc-capture-tableau-readings`): at least one whole-table value and one per-group value, at the precision Tableau shows. Without them the translation is provisional.

5. **Check, then save:**
   ```bash
   ./migrate translate --source "inputs/WORKBOOK.twbx" --metric "NAME"   # lists the {columns}
   ./migrate translate --source … --metric "NAME" \
     --strategy "…" --sql "…" --example ":VALUE" --example "COLUMN=VALUE:VALUE" \
     --evidence tableau-log           # or tableau-desktop, or none
   ```
   When every example shows ✓, add `--reviewed-by "<the user's name, not yours>" --reason "…" --save`. Ask the user to confirm the reviewer name; the reason states the Tableau meaning in one sentence and how the evidence was obtained.
   - The Strategy formula is checked only when the model is created: `./migrate models … --apply` compares every metric with the warehouse, group by group. If Strategy disagrees, remove the translation (`./migrate translations --remove ID`), fix it and save again.
   - Strategy function names: follow the built-in rules' output (`./migrate supported`, the *In Strategy* column) and Strategy's own function reference. Do not invent functions; if unsure, try the formula in Mosaic Studio first.

6. **With no Tableau evidence**, save with `--evidence none` only to finish this migration, and say so in the report: it is provisional and must be confirmed with Tableau values before it counts as a rule.

## Output

`rules/metric_translations.json` gains the translations. It is tracked: offer the user a commit on a branch (never commit to the default branch, never push without asking). In the migration report, list each translation with its evidence, and list each calculation left as not migrated with the reason.

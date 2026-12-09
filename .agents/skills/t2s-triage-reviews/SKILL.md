---
name: t2s-triage-reviews
description: Work through the inventory's pending review items, explain each in plain words, group them by cause, and draft decision files for a person to approve and record; never records a decision itself. Use when ./migrate reviews or the TUI shows review items, or before planning a migration batch.
---

# Triage review items

Review items are things the pipeline would not guess: duplicate or ambiguous definitions, unsupported expressions, missing bindings. A **person** decides them. You explain and draft.

## Steps

1. `./migrate sync`, then `./migrate reviews` (add `--json` to read every field).
2. For each item, read the definitions it cites: `./migrate show ID`.
3. Group items by cause, and explain each group in one or two sentences a non-developer understands. Typical groups: the same calculation defined in several workbooks; a name that clashes; an expression no rule converts (point to `t2s-translate-calculations`); a source the tool cannot bind (point to `t2s-import-workbook-data` or `t2s-model-schema-in-mosaic`).
4. For items a decision can settle, draft the file the tool expects:
   ```bash
   ./migrate review-template REVIEW_ID --output outputs/decisions/REVIEW_ID.json
   ```
   Fill in a proposed `action` (`defer` or `keep_separate`), `reason`, and for `keep_separate` distinct business names in `payload.target_names`. Leave `reviewed_by` as `REPLACE_WITH_REVIEWER`: the tool refuses it until a person puts their name.
5. Show the user the drafts and the reasoning. Only they run `./migrate review-apply --file …`. The tool accepts no formulas or SQL in a decision; conversions go through translations.

## Report

A table: review ID, cause in plain words, proposed decision or the skill that resolves it, and whether it blocks a dashboard (`./migrate progress`).

---
name: stc-graduate-rules
description: Turn repeated operator translations into built-in calculation rules, so a family of calculations converts deterministically on any columns instead of one exact formula at a time. Use when rules/metric_translations.json holds several translations of the same shape, or before working on the reusable calculation rules in the roadmap. Developer work on a branch; never changes behaviour without tests.
---

# Graduate translations into rules

A translation converts one exact calculation text. When several translations share a shape (the same functions, different columns), a built-in rule can cover all of them and every future workbook. This skill drafts that rule; a developer reviews it.

## 1. Find candidates

```bash
./migrate translations --json
```
Group translations by shape: replace each `[column]` in `tableau_formula` and each `{column}` in `strategy` and `sql` with a placeholder and its type (from `columns`). Two or more translations with the same shape, all non-provisional (`evidence` is not `none`), are a candidate. Provisional ones never graduate: they need Tableau values first (`stc-capture-tableau-readings`).

## 2. Write the rule (on a branch)

Follow `docs/how-to/support-a-new-calculation.md`:
- add the pattern to `stc_migration/adapters/strategy/onboarded_metrics.py`: a regular expression, a name returned by `rule_name()`, and its lowering in `lower()` (Strategy formula and reference SQL);
- list it in `ITEMS` in `stc_migration/interfaces/supported.py` and regenerate `docs/supported.md` (`./migrate supported --markdown > docs/supported.md`);
- tests: every graduating translation's formula must lower to the same Strategy formula and SQL its translation gives (after placeholder substitution), and near-misses must still go to review.

Keep the rule as narrow as the evidence: a rule that matches formulas none of the translations had is a guess.

## 3. Retire the translations it replaces

Once the rule is merged, `rule_name()` matches first, so the translations become unused; remove them with `./migrate translations --remove ID` in the same branch, and say so in the commit.

## 4. Hand over

Run `./dev check`. Ask before committing; never push to the default branch. Summarise: the shape, the translations and evidence behind it, the formulas it now covers, and what it deliberately does not. When the reusable-rules module (`docs/roadmap.md`) exists, rules become data instead of code; until then this is the path.

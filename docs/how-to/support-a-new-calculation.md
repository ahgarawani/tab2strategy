# Support a new calculation

When a Tableau calculation has no rule, the tool marks it `manual_review` with *Expression has no supported conversion rule*, or stops with *Dashboard metric has no verified aggregate rule*. This guide shows how to add a rule safely. The running example is distinct counts, `COUNTD([field])`, which the Mosaic rules below already convert but the semantic rules do not.

Read [Concepts](../concepts.md) and the [development guide](../development.md) first.

An operator who needs one calculation converted now, without changing the code, can [translate it](../operations.md#translate-a-calculation-yourself) instead. A calculation that many workbooks use, with different columns, deserves a rule.

## Where a calculation is handled

A formula passes through three places. All three must accept it before a dashboard can be migrated.

| Step | File | What it decides | Result if no rule matches |
| --- | --- | --- | --- |
| 1. Semantic rule | `stc_migration/domain/workbook.py`, function `compile_workbook`; grammar in `domain/formulas.py` | Is this formula understood, and what is its SQL meaning? Each success records a rule name such as `direct_aggregate_v1`. | `manual_review` in `exceptions.json` |
| 2. Strategy metric | `stc_migration/adapters/strategy/deploy.py`, function `plan_model` | Which Strategy metric formula and data type represent it in a Mosaic model? Checks differ for cached (`in_memory`) and live (`connect_live`) models. | `target_manual_review` |
| 3. Dashboard metric | `stc_migration/domain/metric_rules.py`, function `compile_dashboard_metric` | Can a chart on a dashboard use it, and with which SQL expression? | Plan stops: *Dashboard metric has no verified aggregate rule* |

Measures on the dashboard-layout route become Mosaic metrics through two other rule sets: `rule_name` and `lower` in `adapters/strategy/onboarded_metrics.py`, when the tool creates a model for a table, and `compile_metric` in `adapters/strategy/mosaic_extension.py`, when it adds a metric to an existing model. Whichever rule set you change, add the rule to `ITEMS` in `stc_migration/interfaces/supported.py` and regenerate [the list](../supported.md) with `./migrate supported --markdown > docs/supported.md`. `tests/test_supported.py` fails until the list matches the code.

The `mosaic` route also requires, in `adapters/execution/stage_plans.py` (`preview_dashboard`), that the chart's metric appears among the planned Mosaic metrics.

## Steps

### 1. Define the meaning precisely

Write down what the calculation means in SQL, including the edge cases:

- **NULLs:** `COUNTD([unique_key])` in Tableau ignores NULLs, the same as `COUNT(DISTINCT "unique_key")`.
- **Duplicates:** that is the whole point of `COUNTD`. The example data has two duplicate copies of request `43331279`.
- **Data types:** which column types the rule allows.
- **What stays out of scope:** for example `COUNTD` over a calculated field, or with a filter.

If you can't state the meaning without "usually", the rule isn't ready.

### 2. Write a failing test first

In `tests/test_migration.py`, the `FIXTURE` workbook already has a `[key]` column. Add a test that builds a workbook with your formula and asserts the rule and the SQL:

```python
def test_countd_on_physical_column_is_a_candidate(self):
    with tempfile.TemporaryDirectory() as d:
        _, wb = self.workbook(d, FIXTURE.replace("COUNT([key])", "COUNTD([key])"))
        model, mappings, _ = compile_workbook(wb, "PG")
        requests = next(m for m in mappings if m["caption"] == "Requests")
        self.assertEqual(requests["status"], "candidate")
        self.assertEqual(requests["rule"], "distinct_count_v1")
        expressions = [m["expression"]["dialects"][0]["expression"]
                       for m in model["datasets"][0]["metrics"]]
        self.assertIn('COUNT(DISTINCT "key")', expressions)
```

Also add a test for something that must **stay** unsupported, such as `COUNTD([duration])` over a calculated field. Then run it:

```bash
./dev test tests/test_migration.py -k countd
```

It should fail. That proves the test checks something.

### 3. Add the semantic rule

In `domain/formulas.py`, add a pattern that matches only the exact form:

```python
DISTINCT_COUNT = re.compile(r"COUNTD\s*\(\s*\[([^\[\]]+)\]\s*\)", re.I)
```

In `domain/workbook.py`, add `DISTINCT_COUNT` to the `from stc_migration.domain.formulas import (...)` list at the top. Then, inside `compile_workbook`, add a branch next to the existing `aggregate` and `ratio` ones. Give it a new, versioned rule name. Only reference physical columns, through the existing `physical()` helper:

```python
distinct = DISTINCT_COUNT.fullmatch(f.formula.strip())
...
elif distinct:
    base = physical(distinct.group(1))
    if base:
        expression = f"COUNT(DISTINCT {sql_identifier(distinct.group(1))})"
        rule = "distinct_count_v1"
```

Run the test again; the semantic part should now pass.

### 4. Add the Strategy metric

In `adapters/strategy/deploy.py`, `plan_model` builds a Strategy formula for each candidate. A candidate it doesn't recognise raises *Candidate has no target conversion rule*. Add a branch for your rule that produces the Strategy formula and data type.

**Do not invent the Strategy formula.** Find the documented Strategy function, then prove it in step 6. If it is only verified for one serve mode, add a `target_manual_review` exception for the other mode, as the existing branches do.

Extend `tests/test_strategy_deploy.py` to assert the planned formula.

### 5. Allow it on dashboards

In `domain/metric_rules.py`, `compile_dashboard_metric` accepts `COUNT`, `SUM`, `AVG`, `MIN` and `MAX` of a physical column, plus `AVG` of one DATEDIFF duration calculation (`DURATION`). Two hour rules, an average of hour differences and the share of rows within an integer-parameter hour limit, are proposed only in zoned previews and still need live qualification. Add your case, returning the same structure as the existing branches with its own `rule` name. Test it in `tests/test_dashboard_translation.py`.

Then plan a workbook that uses it:

```bash
./migrate plan --source inputs/countd_test.twb --name countd-1 --validation inputs/countd_profile.json
```

Use `--validation` with a [validation profile](add-a-validation-profile.md) you write. `--tableau-export` only builds automatic profiles for plain `COUNT`.

### 6. Qualify against real Strategy

Offline tests prove that the rule does what you wrote. Only a live run shows that Strategy computes the same thing.

1. Make a small workbook in Tableau Desktop against the warehouse that uses the calculation, and export the chart.
2. Write a validation profile whose reference SQL you write independently.
3. In a development Strategy project, run the plan, then check `./migrate inspect <run> validation`.
4. Try the edge cases: NULLs, duplicates and an empty group.

Record the run name, the result and any limitation in the pull request. If Strategy behaves differently, keep the rule out, or limit it to the case that matched, and send the rest to review.

### 7. Finish

```bash
./dev check
```

Then update [Concepts → What is supported today](../concepts.md#what-is-supported-today).

See also: [Code walkthrough](../code-walkthrough.md) · [Design decisions](../decisions.md) · [Gaps and next steps](../roadmap.md#the-intermediate-representation-ir)

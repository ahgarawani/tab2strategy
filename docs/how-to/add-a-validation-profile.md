# Add a validation profile

A validation profile tells a run how to prove its numbers. Write one whenever `--tableau-export` is not enough, which is anything other than one direct `COUNT`. You need:

- the warehouse table and the column the chart groups by;
- a SQL query that computes the expected values independently;
- a genuine export of the chart from Tableau.

The example is `examples/requests/validation.json`.

## The fields

```json
{
  "source_table": "migration_contract.nyc311_100",
  "group_column": "agency",
  "filter_context": "All rows; count non-NULL unique_key values grouped by agency; no filters",
  "reference_sql_file": "examples/requests/reference.sql",
  "reference_sql_statement_index": 0,
  "metric_columns": {"Requests": "requests"},
  "absolute_tolerances": {"requests": "0"},
  "tableau_exports": {
    "requests": {"path": "examples/requests/requests_by_agency.tsv", "header": ["Agency", ""]}
  }
}
```

| Field | Meaning |
| --- | --- |
| `source_table` | The physical `schema.table` the chart reads. It must equal the table the run binds to, or reconciliation refuses to compare. |
| `group_column` | The warehouse column that identifies one row of the result, the business key. Use a plain identifier such as `agency`. |
| `filter_context` | Plain-language description of the scope: filters, NULL handling, what is counted. People read it during review. |
| `reference_sql_file` | Path to a SQL file, relative to the workspace (the project folder). |
| `reference_sql_statement_index` | Which statement in the file to use, counting from 0. Statements are split on `;`. |
| `metric_columns` | Maps each **Strategy metric caption** (the Tableau calculation's caption) to the **SQL column alias** that holds the same value. |
| `absolute_tolerances` | Allowed absolute difference per SQL column, written as a string. Use `"0"` for counts. For decimals, choose what the business accepts, such as `"0.005"`. |
| `tableau_exports` | One entry per SQL column. `path` is the export file and `header` is its exact header row. |
| `null_key_label` | Optional. The label the warehouse and Strategy use for a NULL group, when the two need aligning. |

## Steps

1. **Write the reference SQL.** Group by the key and alias each value to the name used in `metric_columns`:

   ```sql
   SELECT agency, COUNT(unique_key) AS requests
   FROM migration_contract.nyc311_100
   GROUP BY agency
   ORDER BY agency;
   ```

   Write it from the business definition, not by copying what the tool generates. An independent query is the point of the check. Mind NULLs: `COUNT(column)` skips them and `COUNT(*)` does not.

2. **Export from Tableau.** Open the worksheet in Tableau Desktop and choose **Worksheet → Copy → Crosstab**. Paste into a text editor and save as tab-separated UTF-8 under `inputs/`. Don't edit the values. Remove grand totals and currency formatting in Tableau before exporting, because values must be plain numbers.

3. **Copy the header exactly.** Open the file and copy its first row into `header`. Tableau often leaves the measure column's header empty. That is why the example has `["Agency", ""]`.

4. **Plan with the profile:**

   ```bash
   ./migrate plan --source inputs/my_workbook.twb --name my-run --validation inputs/my_profile.json
   ```

   For an existing run waiting for references, use `./migrate configure my-run --validation inputs/my_profile.json`.

   The run copies the profile, the SQL and every export into `outputs/runs/my-run/source/`, with fingerprints. If you change a file afterwards, the run refuses to deploy. Plan again under a new name.

## What is checked

During a live run, for every group key:

- the Strategy value, the SQL value and the Tableau value must agree within the tolerance;
- a key present in one result and missing from another is a failure;
- a column that doesn't line up is a failure;
- an empty result is a failure.

Results are written to the run's `validation` folders. See them with `./migrate inspect my-run validation`.

## Common errors

| Message | Fix |
| --- | --- |
| `Provide genuine Tableau export references` | `tableau_exports` is empty. A warehouse-only check is not accepted. |
| `Tableau reference missing: …` | Wrong `path`, or the file is not saved yet. Paths are relative to the project folder. |
| `Tableau crosstab header differs from profile` | Make `header` match the file's first row exactly, including empty strings. |
| `Validation profile is for a different physical source` | `source_table` doesn't match the workbook's table. |
| `Requested validation metric is absent from the model` | A `metric_columns` key isn't a metric caption in the model. Check `./migrate inspect my-run model-plan`. |

See also: [Concepts: validation profile](../concepts.md) · [Tutorial](../tutorial.md) · [Troubleshooting](../troubleshooting.md) · [Support a new calculation](support-a-new-calculation.md)

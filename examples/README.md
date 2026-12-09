# Examples

Synthetic material for learning and testing the tool. It contains no client data. Every workbook reads `migration_contract.nyc311_100`, which the local warehouse loads from `warehouse/03_example_requests.sql`.

| Path | What it is |
| --- | --- |
| `requests/requests.twb` | One dashboard with one horizontal bar: `Requests = COUNT([unique_key])` by Agency. Supported by the default route. |
| `requests/requests_by_agency.tsv` | A genuine crosstab export of that chart from Tableau Desktop. Kept byte for byte: UTF-8 with BOM, Windows line endings. |
| `requests/reference.sql` | The independent warehouse query for the same numbers. |
| `requests/validation.json` | The validation profile tying the three together. |
| `exercises/double_requests.twb` | Uses `COUNT([unique_key]) * 2`, which has no rule, so it is routed to review. |
| `exercises/categorized_requests.twb` | Uses `COUNT([complaint_type])`. Supported, but no Tableau export is supplied: making one is the exercise. |

The [tutorial](../docs/tutorial.md) uses all of them. `tests/test_examples.py` checks that they keep behaving as described. If you change an example, update both.

Tableau Desktop opens these workbooks against the local warehouse at `127.0.0.1:54329`, database `tab2strategy`, user `poc_tableau_ro`.

See also: [Tutorial](../docs/tutorial.md) · [Add a validation profile](../docs/how-to/add-a-validation-profile.md) · [warehouse/README](../warehouse/README.md)

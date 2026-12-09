# Write a test

A test is a small Python function that runs part of the tool on known inputs and checks the result. The suite in `tests/` runs offline in seconds. Run it before every commit with `./dev check`.

## Anatomy of a test

Tests are grouped in classes in files named `test_*.py`. Each method whose name starts with `test_` is one test:

```python
import unittest


class ExampleTests(unittest.TestCase):
    def test_unsupported_calculation_is_routed_to_review(self):
        # 1. Arrange: prepare inputs
        # 2. Act: call the code
        # 3. Assert: check the outcome
        self.assertEqual(actual, expected)
```

Common checks are `assertEqual(a, b)`, `assertIn(item, collection)`, `assertTrue(x)` and `assertRaisesRegex(ValueError, "message part")`. The last one checks that the code refuses something with a specific message.

## Pick the right level

| You are testing… | Build inputs with | Example |
| --- | --- | --- |
| A conversion rule | A small workbook XML string, compiled with `compile_workbook` | `tests/test_migration.py` (`FIXTURE`) |
| A comparison rule | Plain dictionaries of rows | `tests/test_reconciliation_use_cases.py` |
| A whole offline plan | A generated `.twb` and a `Pipeline` with a fake stage runner | `tests/test_control_cli.py` (`fixture()`), `tests/test_examples.py` |
| A Strategy adapter | A saved, sanitized real Strategy response in `tests/fixtures/` | `tests/test_strategy_query.py` |

Prefer the smallest level that shows the behaviour. Rule tests are quick to write and easy to read.

## Example: test a whole plan offline

This plans a migration in a temporary folder. The fake runner records stage calls instead of contacting Strategy, so the test can prove that planning never runs a stage.

```python
import io, tempfile, unittest
from pathlib import Path

from tab2strategy.bootstrap import Pipeline
from tab2strategy.interfaces.console import Console
from tests.test_control_cli import fixture  # builds a one-chart workbook


class MyPlanTests(unittest.TestCase):
    def test_sum_metric_is_not_a_mosaic_count(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "lab.twb"
            fixture(source, formula="SUM([unique_key])")
            console = Console(root, stream=io.StringIO(), error_stream=io.StringIO())
            calls = []
            pipeline = Pipeline(root, console, lambda *call: calls.append(call))

            with self.assertRaises(ValueError):
                pipeline.plan(source, "lab")
            self.assertEqual(calls, [])
```

`fixture()` in `tests/test_control_cli.py` writes a workbook with one bar chart over `[demo].[events]`. Pass a different `formula=` to try other calculations.

## Run your test

```bash
./dev test tests/test_my_area.py                 # one file
./dev test -k sum_metric                         # by name
./dev test -x                                    # stop at the first failure
```

In VS Code, open the **Testing** panel, find the test and click run, or debug to stop at breakpoints.

## Good habits

- **See it fail first.** Write or change the test before the code and check that it fails for the right reason.
- **Test the edge that matters.** For a rule, include an input where the right and wrong behaviour give different answers. For counts, that means NULLs and duplicates.
- **Test refusals too.** Unsupported inputs must go to review. Assert the status or the error message.
- **Keep tests offline.** Don't read `.env`, call Strategy or rely on files in `outputs/`. Use `tempfile.TemporaryDirectory()` for files.
- **Add fixtures carefully.** A new Strategy response fixture must be real, sanitized (no tokens, cookies, passwords or client data) and described in `tests/fixtures/STRATEGY_RESPONSE_PROVENANCE.md`.
- **Mark optional dependencies.** If a test needs the Strategy SDK, decorate the class with `@unittest.skipUnless(importlib.util.find_spec("mstrio"), "...")`, like the existing ones.

See also: [Development guide: tests](../development.md#tests) · [Strategy response fixtures and their provenance](../../tests/fixtures/STRATEGY_RESPONSE_PROVENANCE.md) · [Support a new calculation](support-a-new-calculation.md) · [Add a chart type](add-a-chart-type.md)

"""The Supported list matches the code: no rule or recipe is missing or invented."""

import inspect
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest import TestCase

from stc_migration.adapters.strategy import mosaic_extension, onboarded_metrics
from stc_migration.adapters.strategy.zoned_library_ui import GALLERY
from stc_migration.adapters.translation.zoned_dashboard import CHART_NAMES
from stc_migration.domain import metric_rules
from stc_migration.interfaces import supported

ROOT = Path(__file__).resolve().parents[1]
NUMBERS = {"billed_amount", "collected_amount", "minutes_down", "writeoff_amount"}


def items(area):
    return [i for i in supported.ITEMS if i["area"] == area]


def literals(function):
    return set(re.findall(r'"([a-z_0-9]+)"', inspect.getsource(function)))


def attributes(formula):
    return {
        column: {"name": "src_" + column, "datatype": "real" if column in NUMBERS else "string"}
        for column in re.findall(r"\[([a-z_]+)\]", formula)
    }


class SupportedListTests(TestCase):
    def test_new_model_rules_match_the_code(self):
        # sheet_aggregate is where metrics come from, not a formula rule: checked below.
        rules = [i for i in items("mosaic-new") if i["key"] != "sheet_aggregate"]
        returned = literals(onboarded_metrics.rule_name) - {"SUM", "COUNT"}
        self.assertEqual({i["key"] for i in rules}, returned)
        for item in rules:
            with self.subTest(item["key"]):
                example = item["tableau"].split(" or ")[0]
                self.assertEqual(onboarded_metrics.rule_name(example), item["key"])
                expression = onboarded_metrics.lower(example, attributes(example))[0]
                self.assertEqual(expression, item["strategy"].split(" or ")[0])

    def test_add_to_model_rules_match_the_code(self):
        keys = {i["key"] for i in items("mosaic-add")}
        self.assertTrue(keys <= literals(mosaic_extension.compile_metric))
        for item in items("mosaic-add"):
            with self.subTest(item["key"]):
                formula, _, rule = mosaic_extension.compile_metric(
                    item["tableau"], attributes(item["tableau"])
                )
                self.assertEqual(rule, item["key"])
                if "…" not in item["strategy"]:
                    self.assertEqual(formula, item["strategy"])
        names = {"nonnull_count", "distinct_nonnull_count", "conditional_row_rate"}
        self.assertEqual(keys, names | {"repeat_records"})

    def test_preview_rules_match_the_code(self):
        keys = {i["key"] for i in items("mosaic-preview")}
        rules = {x for x in literals(metric_rules.hour_metric_reference) if x.endswith("_v1")}
        self.assertEqual(keys, rules)

    def test_every_chart_recipe_is_listed(self):
        kinds = {i["key"]: i["name"] for i in items("chart") if i["key"] in GALLERY}
        self.assertEqual(kinds, CHART_NAMES)
        # The other chart items are details of those charts, read in compile_zones.
        details = {i["key"] for i in items("chart")} - set(GALLERY)
        self.assertEqual(details, {"column_copy", "month_from_timestamp", "last_mark_highlight"})
        # Each recipe also needs its button in the Strategy editor.
        self.assertEqual(set(GALLERY), set(CHART_NAMES))

    def test_the_docs_page_is_current(self):
        page = (ROOT / "docs/supported.md").read_text(encoding="utf-8")
        self.assertEqual(
            page,
            supported.markdown(),
            "Run ./migrate supported --markdown > docs/supported.md",
        )

    def test_usage_counts_only_successful_runs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(sum(r["used"] for r in supported.supported(root)), 0)
            for name, status in (("a", "succeeded"), ("b", "failed")):
                run = root / "outputs/zoned_runs" / name
                run.mkdir(parents=True)
                plan = {
                    "dashboard": name,
                    "charts": [{"visualization": "pie"}, {"visualization": "pie"}],
                    "actions": [{"initial_member": "X"}],
                }
                (run / "plan.json").write_text(json.dumps(plan))
                (run / "result.json").write_text(json.dumps({"status": status}))
            used = {(r["area"], r["key"]): r["used"] for r in supported.supported(root)}
            self.assertEqual(used["chart", "pie"], 1)
            self.assertEqual(used["dashboard", "saved_selection"], 1)
            self.assertEqual(used["chart", "kpi"], 0)


class SupportedTabTests(TestCase):
    def test_every_tab_has_a_label_and_footer_keys(self):
        from stc_migration.interfaces.terminal_workspace import NAV_PAGES, PAGE_KEYS, PAGE_LABELS

        for page in NAV_PAGES:
            with self.subTest(page):
                self.assertIn(page, PAGE_LABELS)
                self.assertIn(page, PAGE_KEYS)


class SheetAggregateItemTests(TestCase):
    def test_lists_the_aggregations_the_code_covers(self):
        (item,) = [i for i in items("mosaic-new") if i["key"] == "sheet_aggregate"]
        for function in onboarded_metrics.IMPLICIT.values():
            self.assertIn(function[0], item["needs"])

import json, importlib.util
from pathlib import Path
import unittest
from stc_migration.adapters.strategy.visual_validation import query_charts

FIXTURES = Path(__file__).parent / "fixtures"


class Response:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class Worker:
    def __init__(self):
        self.definition = json.loads((FIXTURES / "strategy_two_bars_definition.json").read_text())
        self.requests = json.loads((FIXTURES / "strategy_requests_bar_response.json").read_text())
        self.duration = json.loads((FIXTURES / "strategy_resolution_bar_response.json").read_text())
        attr = self.requests["definition"]["grid"]["rows"][0]
        count = self.requests["definition"]["grid"]["columns"][0]["elements"][0]
        duration = self.duration["definition"]["grid"]["columns"][0]["elements"][0]
        self.state = {
            "dashboard_id": self.definition["id"],
            "report_id": self.definition["datasets"][0]["id"],
            "report_attribute": attr,
            "report_metrics": [
                dict(count, source_id="count"),
                dict(duration, source_id="duration"),
            ],
        }
        self.plan = {
            "charts": [
                {
                    "title": "Requests by Agency",
                    "source_worksheet": "Requests by Agency",
                    "metric_source_id": "count",
                },
                {
                    "title": "Resolution Hours by Agency",
                    "source_worksheet": "Resolution Hours by Agency",
                    "metric_source_id": "duration",
                },
            ]
        }
        self.conn = None

    def request(self, method, path, codes, **kwargs):
        if "/api/model/reports/" in path:
            return Response({})
        if path.endswith("/definition"):
            return Response(self.definition)
        if method == "post":
            return Response({"mid": "A" * 32})
        if path.endswith("/K52"):
            return Response(self.requests)
        if path.endswith("/W62"):
            return Response(self.duration)
        raise AssertionError(path)

    def bind_report(self, definition):
        pass

    def save(self, name, value):
        pass

    def checkpoint(self):
        pass


@unittest.skipUnless(importlib.util.find_spec("mstrio"), "Optional Strategy SDK parser required")
class ChartTests(unittest.TestCase):
    def test_actual_two_bar_responses_preserve_metric_identity_and_values(self):
        w = Worker()
        f = query_charts(w, "agency")
        self.assertEqual(len(f), 17)
        self.assertEqual(int(f["Requests"].sum()), 1000000)
        self.assertEqual(int(f.loc[f.agency == "NYPD", "Requests"].iloc[0]), 381388)
        self.assertAlmostEqual(
            float(f.loc[f.agency == "NYPD", "Average Resolution Hours"].iloc[0]), 4.1564903281
        )
        self.assertEqual(len(w.state["chart_mappings"]), 2)

    def test_wrong_visual_type_filter_or_semantic_id_is_rejected(self):
        for kind in ["type", "filter", "metric"]:
            w = Worker()
            if kind == "type":
                w.definition["chapters"][0]["pages"][0]["visualizations"][1][
                    "visualizationType"
                ] = "grid"
            if kind == "filter":
                w.definition["chapters"][0]["filters"] = [{"key": "filter"}]
            if kind == "metric":
                w.duration["definition"]["grid"]["columns"][0]["elements"][0]["id"] = "F" * 32
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                query_charts(w, "agency")

    def test_different_key_sets_between_charts_fail(self):
        w = Worker()
        d = w.duration
        d["definition"]["grid"]["rows"][0]["elements"].pop()
        d["data"]["headers"]["rows"].pop()
        for values in d["data"]["metricValues"].values():
            values.pop()
        d["data"]["paging"].update(total=16, current=16)
        with self.assertRaisesRegex(ValueError, "different business key sets"):
            query_charts(w, "agency")

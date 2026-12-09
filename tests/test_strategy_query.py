import copy, json, tempfile, unittest, importlib.util
from pathlib import Path
from unittest.mock import patch
from stc_migration.adapters.strategy.query import canonical_frame, query_model, normalize_null_key

FIXTURE = Path(__file__).parent / "fixtures/strategy_mosaic_agency_response.json"


@unittest.skipUnless(
    importlib.util.find_spec("mstrio"), "Optional Strategy SDK required for response fixture tests"
)
class QueryTests(unittest.TestCase):
    def setUp(self):
        self.response = json.loads(FIXTURE.read_text())
        attribute = self.response["definition"]["grid"]["rows"][0]
        self.attr = {"name": attribute["name"], "column": "agency", "id": attribute["id"]}
        self.metrics = [
            {"name": m["name"], "id": m["id"]}
            for m in self.response["definition"]["grid"]["columns"][0]["elements"]
        ]

    def test_real_tenant_response_preserves_exact_counts_and_keys(self):
        frame = canonical_frame(self.response, self.attr, self.metrics, "agency")
        self.assertEqual(len(frame), 17)
        self.assertEqual(frame["agency"].nunique(), 17)
        self.assertEqual(sum(int(x) for x in frame["Requests"]), 1000000)
        self.assertEqual(int(frame.loc[frame.agency == "NYPD", "Requests"].iloc[0]), 381388)

    def test_partial_and_empty_results_are_rejected(self):
        for current, total in [(16, 17), (0, 0)]:
            response = copy.deepcopy(self.response)
            response["data"]["paging"].update(current=current, total=total)
            with self.assertRaises(ValueError):
                canonical_frame(response, self.attr, self.metrics, "agency")

    def test_async_query_waits_for_complete_results(self):
        response = self.response

        class Response:
            def __init__(self, status, data):
                self.status_code, self.data = status, data

            def json(self):
                return self.data

        class Conn:
            def post(self, **kwargs):
                return Response(202, {"instanceId": "D" * 32})

            def get(self, **kwargs):
                return Response(200, response)

        state = {
            "committed": True,
            "model_id": "E" * 32,
            "attributes": [self.attr],
            "metrics": self.metrics,
        }
        with (
            tempfile.TemporaryDirectory() as d,
            patch("stc_migration.adapters.strategy.query.time.sleep"),
        ):
            frame = query_model(Conn(), state, "agency", d)
            self.assertEqual(len(frame), 17)

    def test_live_model_rows_are_read_from_the_instance_whole(self):
        # A live model answers the request with its instance only; a first page of a
        # larger result is read again whole.
        complete = self.response
        first_page = copy.deepcopy(complete)
        first_page["data"]["paging"].update(current=10)
        calls = []

        class Response:
            def __init__(self, data):
                self.status_code, self.data = 200, data

            def json(self):
                return self.data

        class Conn:
            def post(self, **kwargs):
                return Response({"instanceId": "D" * 32, "status": 1})

            def get(self, **kwargs):
                calls.append(kwargs["params"])
                return Response(first_page if len(calls) == 1 else complete)

        state = {
            "committed": True,
            "model_id": "E" * 32,
            "attributes": [self.attr],
            "metrics": self.metrics,
        }
        with tempfile.TemporaryDirectory() as d:
            frame = query_model(Conn(), state, "agency", d)
        self.assertEqual(len(frame), 17)
        total = complete["data"]["paging"]["total"]
        self.assertEqual(calls[-1], {"offset": 0, "limit": total})

    def test_explicit_null_policy_preserves_unknown_bucket_and_rejects_collisions(self):
        import pandas as pd

        frame = pd.DataFrame({"borough": ["BRONX", ""], "Requests": [1, 8609]})
        refs = [{"borough": "BRONX", "Requests": 1}, {"borough": None, "Requests": 8609}]
        actual, expected = normalize_null_key(frame, refs, "borough", "__NULL__")
        self.assertEqual(actual.iloc[1]["borough"], "__NULL__")
        self.assertEqual(expected[1]["borough"], "__NULL__")
        self.assertEqual(actual["Requests"].sum(), 8610)
        with self.assertRaises(ValueError):
            normalize_null_key(
                frame, refs + [{"borough": "", "Requests": 1}], "borough", "__NULL__"
            )
        with self.assertRaises(ValueError):
            normalize_null_key(
                frame, refs + [{"borough": "__NULL__", "Requests": 1}], "borough", "__NULL__"
            )

    def test_text_metric_types_and_wrong_object_ids_are_rejected(self):
        response = copy.deepcopy(self.response)
        response["definition"]["grid"]["columns"][0]["elements"][0]["dataType"] = "varChar"
        with self.assertRaises(ValueError):
            canonical_frame(response, self.attr, self.metrics, "agency")
        response = copy.deepcopy(self.response)
        response["definition"]["grid"]["rows"][0]["id"] = "0" * 32
        with self.assertRaises(ValueError):
            canonical_frame(response, self.attr, self.metrics, "agency")

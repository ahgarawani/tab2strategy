import copy
import unittest

from tab2strategy.adapters.strategy.datasource import SDSPostgres, provision


class Response:
    def __init__(self, status, data=None):
        self.status_code, self.data = status, data

    def json(self):
        if self.data is None:
            raise AssertionError("204 response must not be parsed as JSON")
        return self.data


class Connection:
    def __init__(self, config, existing=False, drift=False, test_status=204):
        self.config, self.existing = config, existing
        self.drift, self.test_status = drift, test_status
        self.calls = []

    def get(self, endpoint):
        self.calls.append(("GET", endpoint))
        if endpoint == "/api/datasources":
            return Response(
                200,
                {
                    "datasources": [{"id": "A" * 32, "name": self.config.name}]
                    if self.existing
                    else []
                },
            )
        actual = copy.deepcopy(self.config.datasource_body())
        if self.drift:
            actual["database"]["embeddedConnection"]["connectionString"] = "other"
        return Response(200, actual)

    def post(self, endpoint, json):
        self.calls.append(("POST", endpoint))
        if endpoint.endswith("/test"):
            return Response(self.test_status)
        return Response(201, {"id": "A" * 32})


class DatasourceTests(unittest.TestCase):
    def setUp(self):
        self.config = SDSPostgres(
            "00000000-0000-4000-8000-000000000001", "t2s-sds-agent", "tab2strategy"
        )

    def test_create_and_reuse_without_duplicate_writes(self):
        self.assertTrue(provision(Connection(self.config), self.config)["created"])
        conn = Connection(self.config, existing=True)
        self.assertFalse(provision(conn, self.config)["created"])
        self.assertEqual(
            [p for m, p in conn.calls if m == "POST"], ["/api/datasources/connections/test"]
        )

    def test_test_failure_and_configuration_drift_prevent_writes(self):
        for conn, error in [
            (Connection(self.config, test_status=500), RuntimeError),
            (Connection(self.config, existing=True, drift=True), ValueError),
        ]:
            with self.assertRaises(error):
                provision(conn, self.config)
            self.assertNotIn(("POST", "/api/datasources"), conn.calls)

    def test_connection_values_reject_injection_and_use_placeholder_only(self):
        with self.assertRaises(ValueError):
            SDSPostgres(self.config.agent_id, "agent;other=value", "tab2strategy")
        self.assertEqual(
            self.config.test_body()["database"]["login"]["password"], "sds-placeholder"
        )
        self.assertIn("USING_DGC_ID=" + self.config.agent_id, self.config.connection_string())

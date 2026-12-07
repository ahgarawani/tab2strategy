import unittest
from stc_migration.adapters.strategy.model import contract_test


class Response:
    def __init__(self, status, body=None):
        self.status_code = status
        self.body = body

    def json(self):
        return self.body


class Fake:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def post(self, endpoint, **kwargs):
        self.calls.append(("post", endpoint, kwargs))
        if endpoint == "/api/model/changesets":
            return Response(201, {"id": "A" * 32})
        if self.fail:
            return Response(403)
        return Response(201, {"information": {"objectId": "B" * 32}})

    def get(self, endpoint, **kwargs):
        self.calls.append(("get", endpoint, kwargs))
        return (
            Response(200, {"information": {"name": "test"}})
            if kwargs.get("headers")
            else Response(404)
        )

    def delete(self, endpoint, **kwargs):
        self.calls.append(("delete", endpoint, kwargs))
        return Response(204)


class ModelContractTests(unittest.TestCase):
    def plan(self):
        return {
            "plan_sha256": "test",
            "scope": "contract",
            "body": {"information": {"name": "test"}},
        }

    def test_never_commits_or_publishes_and_verifies_cleanup(self):
        conn = Fake()
        result = contract_test(conn, self.plan())
        self.assertTrue(result["cleanup_verified"])
        self.assertFalse(result["committed"])
        self.assertTrue(
            all("commit" not in path and "publish" not in path for _, path, _ in conn.calls)
        )
        self.assertEqual(conn.calls[1][2]["headers"]["X-MSTR-MS-Changeset"], "A" * 32)

    def test_discards_on_model_failure(self):
        conn = Fake(fail=True)
        with self.assertRaisesRegex(RuntimeError, "403"):
            contract_test(conn, self.plan())
        self.assertEqual(conn.calls[-1][:2], ("delete", "/api/model/changesets/" + "A" * 32))

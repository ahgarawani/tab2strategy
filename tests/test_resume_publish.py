"""A model publication that outlives the wait is resumed, not started again."""

from tempfile import TemporaryDirectory
from unittest import TestCase

from stc_migration.adapters.strategy.deploy import Deployment


class Response:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    def json(self):
        return self.body


class Strategy:
    """Publishing finishes after `polls` status checks."""

    def __init__(self, polls):
        self.polls, self.calls = polls, []

    def post(self, endpoint, **kwargs):
        self.calls.append(("post", endpoint))
        if endpoint.endswith("/instances"):
            return Response(204, headers={"X-MSTR-DataModelInstanceId": "I1"})
        return Response(204)

    def get(self, endpoint, **kwargs):
        self.calls.append(("get", endpoint))
        self.polls -= 1
        done = self.polls <= 0
        return Response(
            200,
            {
                "status": 1 if done else 6,
                "tables": [{"status": "completed" if done else "publishing"}],
            },
        )

    def delete(self, endpoint, **kwargs):
        self.calls.append(("delete", endpoint))
        return Response(204)


class EndedSession(Strategy):
    """The instance is gone with its session; the cube shows the data after `polls`."""

    def get(self, endpoint, **kwargs):
        self.calls.append(("get", endpoint))
        if endpoint.endswith("/publishStatus"):
            return Response(404, {"code": "ERR004"})
        self.polls -= 1
        loaded = self.polls <= 0
        info = {"status": 17478 if loaded else 0, "size": 4096 if loaded else 0}
        return Response(200, {"cubesInfos": [{**info, "modificationTime": "2026-12-09 11:40:00"}]})


class ResumePublishTests(TestCase):
    def test_a_timed_out_load_is_waited_on_again(self):
        with TemporaryDirectory() as folder:
            strategy = Strategy(polls=3)
            worker = Deployment(
                strategy,
                {
                    "serve_mode": "in_memory",
                    "plan_sha256": "P",
                    "source_sha256": "S",
                    "exceptions": [],
                },
                folder,
            )
            worker.state.update(committed=True, model_id="M", table_id="T")
            with self.assertRaises(TimeoutError):
                worker.publish(timeout=-1, poll_interval=0)
            self.assertNotIn(("delete", "/api/dataModels/M/instances/I1"), strategy.calls)
            worker.publish(timeout=60, poll_interval=0)
            self.assertTrue(worker.state["published"])
            publishes = [c for c in strategy.calls if c == ("post", "/api/dataModels/M/publish")]
            self.assertEqual(len(publishes), 1)
            self.assertEqual(worker.state["publication_resumed"], 1)
            self.assertIn(("delete", "/api/dataModels/M/instances/I1"), strategy.calls)

    def test_a_load_whose_run_was_cut_off_is_waited_on_again(self):
        with TemporaryDirectory() as folder:
            strategy = Strategy(polls=2)
            worker = Deployment(
                strategy,
                {
                    "serve_mode": "in_memory",
                    "plan_sha256": "P",
                    "source_sha256": "S",
                    "exceptions": [],
                },
                folder,
            )
            worker.state.update(
                committed=True,
                model_id="M",
                table_id="T",
                publication_status="requested_not_verified",
                publication_instance_id="I0",
            )
            worker.publish(timeout=60, poll_interval=0)
            self.assertTrue(worker.state["published"])
            self.assertNotIn(("post", "/api/dataModels/M/publish"), strategy.calls)


class EndedSessionTests(TestCase):
    def test_a_load_from_an_ended_session_is_waited_on_not_started_again(self):
        with TemporaryDirectory() as folder:
            strategy = EndedSession(polls=3)
            worker = Deployment(
                strategy,
                {
                    "serve_mode": "in_memory",
                    "plan_sha256": "P",
                    "source_sha256": "S",
                    "exceptions": [],
                },
                folder,
            )
            worker.state.update(
                committed=True,
                model_id="M",
                table_id="T",
                publication_status="timed_out_outcome_unknown",
                publication_instance_id="I0",
            )
            worker.publish(timeout=60, poll_interval=0)
            self.assertTrue(worker.state["published"])
            self.assertEqual(worker.state["publication_status"], "cube_reports_loaded")
            self.assertFalse([c for c in strategy.calls if c[0] == "post"])

    def test_a_reload_counts_only_once_newer_than_its_request(self):
        from stc_migration.adapters.strategy.deploy import cube_loaded

        loaded = {"status": 17478, "size": 4096, "modificationTime": "2026-12-09 11:40:00"}
        self.assertTrue(cube_loaded(loaded))
        self.assertTrue(cube_loaded(loaded, "2026-12-09 10:00:00"))
        self.assertFalse(cube_loaded(loaded, "2026-12-09 12:00:00"))
        self.assertFalse(cube_loaded({"status": 0, "size": 0}))
        self.assertFalse(cube_loaded({**loaded, "status": 17479}))

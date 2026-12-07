import unittest
from stc_migration.adapters.strategy.sdk import library_base, probe


class SDKTests(unittest.TestCase):
    def test_custom_app_id_is_not_a_project(self):
        self.assertEqual(
            library_base("https://tenant.example/MicroStrategyLibrary/CustomApp?id=ABC"),
            "https://tenant.example/MicroStrategyLibrary",
        )
        self.assertEqual(
            library_base("https://tenant.example/MicroStrategyLibrary/api"),
            "https://tenant.example/MicroStrategyLibrary",
        )
        with self.assertRaises(ValueError):
            library_base("http://tenant.example")
        with self.assertRaises(ValueError):
            library_base("https://user:password@tenant.example")

    def test_missing_credentials_does_not_connect(self):
        def factory(**kwargs):
            raise AssertionError("Must not connect")

        with self.assertRaisesRegex(ValueError, "no credentials were sent"):
            probe(
                {"STRATEGY_LIBRARY_URL": "https://tenant.example/MicroStrategyLibrary"},
                factory,
                None,
            )

    def test_sdk_session_closed_and_secrets_not_reported(self):
        sessions = []

        class Fake:
            iserver_version = "test-build"

            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.closed = False
                sessions.append(self)

            def close(self):
                self.closed = True

        settings = {
            "STRATEGY_LIBRARY_URL": "https://tenant.example/MicroStrategyLibrary",
            "STRATEGY_USERNAME": "tester",
            "STRATEGY_PASSWORD": "secret-value",
        }
        report = probe(
            settings, Fake, lambda c: [{"id": "project", "name": "POC", "extra": "ignored"}]
        )
        self.assertTrue(sessions[0].closed)
        self.assertTrue(sessions[0].kwargs["ssl_verify"])
        self.assertNotIn("secret-value", str(report))

        def failing(c):
            raise RuntimeError("discovery failed")

        with self.assertRaises(RuntimeError):
            probe(settings, Fake, failing)
        self.assertTrue(sessions[-1].closed)

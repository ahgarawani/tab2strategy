"""Two copies of the project on one machine never share a warehouse by accident."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from stc_migration.adapters.environment import settings_file as env
from stc_migration.interfaces import warehouse_guard


def fake_docker(container_password=None):
    def run(argv, **_):
        if argv[1] == "ps":
            return SimpleNamespace(stdout="abc123\n" if container_password else "")
        info = {
            "Config": {
                "Env": [f"POSTGRES_PASSWORD={container_password}", "PATH=/usr/bin"],
                "Labels": {"com.docker.compose.project.working_dir": "/elsewhere/copy"},
            }
        }
        return SimpleNamespace(stdout=json.dumps([info]))

    return run


class WarehouseGuardTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".env").write_text(
            "PGADMIN_PASSWORD=mine-long-enough\nPGHOST_PORT=54329\n", encoding="utf-8"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, password=None, listening=False):
        return warehouse_guard.problem(
            self.root, run=fake_docker(password), listening=lambda port: listening
        )

    def test_its_own_warehouse_may_start_again(self):
        self.assertIsNone(self.check("mine-long-enough"))

    def test_another_copys_warehouse_is_never_taken_over(self):
        found = self.check("theirs-long-enough")
        self.assertIn("/elsewhere/copy", found)
        self.assertIn("STC_DOCKER_PROJECT", found)
        self.assertNotIn("theirs-long-enough", found)

    def test_a_busy_port_is_reported(self):
        self.assertIn("Port 54329", self.check(listening=True))
        self.assertIsNone(self.check())


class NewSettingsFileTests(TestCase):
    def test_a_new_warehouse_gets_its_own_docker_name(self):
        first, second = {}, {}
        env.fill_generated(first)
        env.fill_generated(second)
        self.assertTrue(first["STC_DOCKER_PROJECT"].startswith("stc-warehouse-"))
        self.assertNotEqual(first["STC_DOCKER_PROJECT"], second["STC_DOCKER_PROJECT"])
        setting = env.BY_KEY["STC_DOCKER_PROJECT"]
        self.assertIsNone(env.check(setting, first["STC_DOCKER_PROJECT"]))
        self.assertIsNotNone(env.check(setting, "Has Spaces"))

    def test_an_existing_warehouse_keeps_its_name(self):
        values = {"PGADMIN_PASSWORD": "already-started-1", "PGHOST_PORT": "54329"}
        env.fill_generated(values)
        self.assertEqual(values["STC_DOCKER_PROJECT"], "stc-real-platform-poc")
        self.assertEqual(values["PGHOST_PORT"], "54329")

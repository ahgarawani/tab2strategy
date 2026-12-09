import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tab2strategy.interfaces.control_cli import main


class SettingsCommandTests(TestCase):
    def run_cli(self, root, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            patch("sys.stdin", io.StringIO(stdin)),
        ):
            code = main(["--json", "settings", *argv], root)
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".env").write_text("STRATEGY_PASSWORD=old-secret\nPGDATABASE=tab2strategy\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_never_prints_secrets(self):
        code, out, _ = self.run_cli(self.root)
        self.assertEqual(code, 0)
        rows = {r["key"]: r for r in json.loads(out)}
        self.assertEqual(rows["STRATEGY_PASSWORD"]["value"], "set")
        self.assertNotIn("old-secret", out)
        self.assertTrue(rows["PGDATABASE"]["read_only"])

    def test_set_checks_the_value_and_keeps_a_backup(self):
        code, _, _ = self.run_cli(self.root, "STRATEGY_PROJECT_ID", "short")
        self.assertEqual(code, 2)
        self.assertFalse((self.root / ".env.backup").exists())
        code, out, _ = self.run_cli(self.root, "strategy_project_id", "a" * 32)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["saved"], "STRATEGY_PROJECT_ID")
        self.assertIn("STRATEGY_PROJECT_ID=" + "A" * 32, (self.root / ".env").read_text())
        self.assertTrue((self.root / ".env.backup").exists())

    def test_secret_from_stdin_is_saved_but_not_printed(self):
        code, out, err = self.run_cli(
            self.root, "STRATEGY_PASSWORD", "--stdin", stdin="new-secret\n"
        )
        self.assertEqual(code, 0)
        self.assertIn("STRATEGY_PASSWORD=new-secret", (self.root / ".env").read_text())
        self.assertNotIn("new-secret", out + err)

    def test_warehouse_settings_and_unknown_names_are_refused(self):
        self.assertEqual(self.run_cli(self.root, "PGDATABASE", "other")[0], 2)
        self.assertEqual(self.run_cli(self.root, "NOT_A_SETTING")[0], 2)
        self.assertIn("PGDATABASE=tab2strategy", (self.root / ".env").read_text())

    def test_only_one_way_to_give_a_value(self):
        self.assertEqual(self.run_cli(self.root, "STRATEGY_PROJECT_ID", "x", "--clear")[0], 2)

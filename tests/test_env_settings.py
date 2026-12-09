"""The .env settings list, file format and setup wizard (./dev env)."""

import io
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
import unittest

from tab2strategy.adapters.environment import settings_file as env
from tab2strategy.adapters.strategy.settings import credentials
from tab2strategy.interfaces import env_wizard

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ID = "A" * 32
DATASOURCE_ID = "0123456789abcdef0123456789abcdef"


def scripted(answers):
    """Stand in for input() and getpass(): return the next answer each time."""
    queue = list(answers)

    def ask(prompt=""):
        if not queue:
            raise AssertionError("Wizard asked more questions than expected: " + prompt)
        return queue.pop(0)

    return ask, queue


def run_wizard(path, answers, **options):
    ask, remaining = scripted(answers)
    output = io.StringIO()
    wizard = env_wizard.Wizard(path, env_wizard.Screen(output), ask=ask, ask_secret=ask)
    code = wizard.run(**options)
    return code, output.getvalue(), remaining


class SettingsFileTests(unittest.TestCase):
    def test_example_file_matches_the_settings_list(self):
        self.assertEqual(
            (ROOT / ".env.example").read_text(),
            env.render({}, example=True),
            "Regenerate it: ./dev env --print-example > .env.example",
        )

    def test_every_compose_variable_is_a_known_setting(self):
        compose = (ROOT / "docker-compose.yml").read_text()
        for key in set(re.findall(r"\$\{([A-Z_]+)", compose)):
            with self.subTest(key=key):
                self.assertIn(key, env.BY_KEY)

    def test_awkward_values_survive_writing_and_reading(self):
        values = {"STRATEGY_PASSWORD": "pa$$ word #1", "STRATEGY_USERNAME": 'say "hi"'}
        self.assertEqual(env.parse(env.render(values))["STRATEGY_PASSWORD"], "pa$$ word #1")
        self.assertEqual(env.parse(env.render(values))["STRATEGY_USERNAME"], 'say "hi"')
        with self.assertRaises(ValueError):
            env.quote("it's")

    def test_generation_replaces_only_missing_and_placeholder_values(self):
        values = {"PGADMIN_PASSWORD": "kept-existing-password", "POC_READER_PASSWORD": "REPLACE_ME"}
        filled = env.fill_generated(values)
        self.assertEqual(values["PGADMIN_PASSWORD"], "kept-existing-password")
        self.assertNotIn("PGADMIN_PASSWORD", filled)
        self.assertIn("POC_READER_PASSWORD", filled)
        self.assertGreaterEqual(len(values["POC_READER_PASSWORD"]), 24)
        self.assertEqual(values["PGDATABASE"], "tab2strategy")
        self.assertTrue(env.group_status(values, "warehouse")[0])
        self.assertFalse(env.group_status(values, "strategy")[0])

    def test_written_file_is_private_and_keeps_unknown_settings(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            env.write(path, {"MY_OWN_SETTING": "x"})
            env.set_value(path, "STRATEGY_PROJECT_ID", PROJECT_ID)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            values = env.read(path)
            self.assertEqual(values["MY_OWN_SETTING"], "x")
            self.assertEqual(values["STRATEGY_PROJECT_ID"], PROJECT_ID)

    def test_tool_reads_quoted_values_without_quotes(self):
        with TemporaryDirectory() as directory:
            (Path(directory) / ".env").write_text("T2S_TEST_ONLY_SETTING='a b'\n")
            self.assertEqual(credentials(directory)["T2S_TEST_ONLY_SETTING"], "a b")

    def test_checks_explain_bad_values(self):
        self.assertIn("https", env.check(env.BY_KEY["STRATEGY_LIBRARY_URL"], "http://x"))
        self.assertIn("32", env.check(env.BY_KEY["STRATEGY_PROJECT_ID"], "abc"))
        self.assertIsNone(env.check(env.BY_KEY["STRATEGY_PROJECT_ID"], PROJECT_ID))


class WizardTests(unittest.TestCase):
    def test_new_file_with_strategy_details(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            code, output, remaining = run_wizard(
                path,
                [
                    "y",  # live Strategy runs?
                    "",  # sign in with user name and password (default 1)
                    "http://not-secure.example.com",  # rejected
                    "https://strategy.example.com/MicroStrategyLibrary/",
                    PROJECT_ID.lower(),
                    "analyst",
                    "secret password",
                    "",  # login mode: keep default 1
                    DATASOURCE_ID,
                    "",  # no template
                    "",  # no expected build
                    "n",  # SDS agent?
                    "n",  # Tableau Server?
                    "y",  # save
                ],
            )
            self.assertEqual(code, 0, output)
            self.assertEqual(remaining, [])
            values = env.read(path)
            self.assertEqual(
                values["STRATEGY_LIBRARY_URL"], "https://strategy.example.com/MicroStrategyLibrary"
            )
            self.assertEqual(values["STRATEGY_PROJECT_ID"], PROJECT_ID)
            self.assertEqual(values["STRATEGY_WAREHOUSE_DATASOURCE_ID"], DATASOURCE_ID.upper())
            self.assertEqual(values["STRATEGY_PASSWORD"], "secret password")
            self.assertTrue(env.group_status(values, "warehouse")[0])
            self.assertTrue(env.group_status(values, "strategy")[0])
            self.assertIn("must start with https://", output)
            self.assertNotIn("secret password", output)

    def test_existing_values_are_kept_and_backed_up(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("PGADMIN_PASSWORD=REPLACE_WITH_RANDOM_STRONG_PASSWORD\nMY_NOTE=1\n")
            code, output, _ = run_wizard(path, ["n", "n", "y"])
            self.assertEqual(code, 0, output)
            values = env.read(path)
            self.assertFalse(env.is_placeholder(values["PGADMIN_PASSWORD"]))
            self.assertEqual(values["MY_NOTE"], "1")
            self.assertEqual(len(list(Path(directory).glob(".env.backup-*"))), 1)

            again, output, _ = run_wizard(path, ["n", "n"])
            self.assertEqual(again, 0)
            self.assertIn("Nothing changed", output)
            self.assertEqual(env.read(path), values)

    def test_declining_to_save_leaves_no_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            code, _, _ = run_wizard(path, ["n", "n", "n"])
            self.assertEqual(code, 1)
            self.assertFalse(path.exists())

    def test_generate_and_check_without_questions(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            screen = env_wizard.Screen(io.StringIO())
            self.assertEqual(env_wizard.report(path, screen), 1)
            self.assertEqual(env_wizard.non_interactive(path, screen), 0)
            self.assertEqual(env_wizard.report(path, screen), 0)
            self.assertEqual(env_wizard.report(path, screen, "strategy"), 1)


if __name__ == "__main__":
    unittest.main()

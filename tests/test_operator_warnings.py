from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tab2strategy.interfaces import operator_warnings as ow

GOOD = (
    "STRATEGY_LIBRARY_URL=https://strategy.example.com/MicroStrategyLibrary\n"
    "STRATEGY_PROJECT_ID=" + "A" * 32 + "\n"
    "STRATEGY_WAREHOUSE_DATASOURCE_ID=" + "B" * 32 + "\n"
    "STRATEGY_DASHBOARD_TEMPLATE_ID=" + "C" * 32 + "\n"
    "STRATEGY_USERNAME=someone\nSTRATEGY_PASSWORD=secret\n"
    "PGDATABASE=tab2strategy\nPGADMIN_USER=poc_owner\nPGHOST_PORT=54329\n"
    "PGADMIN_PASSWORD=long-enough-pass-1\nTABLEAU_READER_PASSWORD=long-enough-pass-2\nSTRATEGY_READER_PASSWORD=long-enough-pass-3\n"
    "POC_READER_PASSWORD=long-enough-pass-4\n"
)


class OperatorWarningTests(TestCase):
    def check(
        self, env_text=GOOD, environ=None, listening=True, model=True, workbook=True, files=None
    ):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            if env_text is not None:
                (root / ".env").write_text(env_text)
            for name, text in (files or {}).items():
                (root / name).write_text(text)
            if workbook:
                (root / "inputs").mkdir()
                (root / "inputs/a.twb").write_text("<workbook/>")
            with (
                patch.object(ow, "_warehouse_listening", return_value=listening),
                patch.object(ow, "_browser_installed", return_value=True),
                patch.object(ow, "_ready_models", return_value=1 if model else 0),
                patch.object(ow.shutil, "which", return_value="/usr/bin/docker"),
                patch.object(ow, "find_spec", return_value=object()),
            ):
                return {w["key"]: w for w in ow.operator_warnings(root, environ or {})}

    def test_a_complete_setup_has_no_warnings(self):
        self.assertEqual(self.check(), {})
        self.assertIsNone(ow.summary([]))

    def test_no_settings_file_stops_runs(self):
        found = self.check(env_text=None)
        self.assertEqual(found["settings-file"]["severity"], ow.BLOCKING)

    def test_missing_strategy_values_stop_runs_and_name_the_setting(self):
        found = self.check(GOOD.replace("STRATEGY_PROJECT_ID=" + "A" * 32, "STRATEGY_PROJECT_ID="))
        self.assertEqual(found["setting:STRATEGY_PROJECT_ID"]["problem"], "Project ID is not set.")
        text = GOOD.replace("STRATEGY_USERNAME=someone\nSTRATEGY_PASSWORD=secret\n", "")
        self.assertIn("strategy-sign-in", self.check(text))

    def test_warehouse_problems_are_one_warning(self):
        text = GOOD.replace("PGADMIN_PASSWORD=long-enough-pass-1\n", "").replace(
            "POC_READER_PASSWORD=long-enough-pass-4\n", ""
        )
        found = self.check(text)
        self.assertEqual([k for k in found if "warehouse" in k], ["warehouse-settings"])
        self.assertIn("./dev env --review", found["warehouse-settings"]["fix"])

    def test_limits_are_listed_after_blocking_problems(self):
        found = self.check(
            GOOD.replace("STRATEGY_PROJECT_ID=" + "A" * 32, "STRATEGY_PROJECT_ID="),
            listening=False,
            model=False,
            workbook=False,
        )
        severities = [w["severity"] for w in found.values()]
        self.assertEqual(severities[0], ow.BLOCKING)
        self.assertTrue({"warehouse", "mosaic", "workbooks"} <= set(found))
        self.assertTrue(ow.summary(list(found.values())).startswith("Runs will fail: "))

    def test_exported_values_that_replace_the_file_are_named(self):
        found = self.check(environ={"STRATEGY_PROJECT_ID": "D" * 32})
        self.assertIn("Project ID", found["exported"]["problem"])

    def test_a_leftover_profile_that_disagrees_is_reported(self):
        other = "STRATEGY_PROJECT_ID=" + "D" * 32 + "\n"
        found = self.check(files={".env.migration": other})
        self.assertEqual(found["legacy-profile"]["severity"], "blocking")
        self.assertIn("Project ID", found["legacy-profile"]["problem"])
        same = "STRATEGY_PROJECT_ID=" + "A" * 32 + "\n"
        self.assertNotIn("legacy-profile", self.check(files={".env.migration": same}))

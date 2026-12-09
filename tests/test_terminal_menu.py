import argparse
import contextlib
import io
import textwrap
import unittest
from unittest.mock import patch

from stc_migration.interfaces.control_cli import build_parser, main, STATES
from stc_migration.interfaces.interface_catalog import catalog, PAGES
from stc_migration.interfaces.glossary import entries, lookup
from stc_migration.interfaces.terminal_menu import form, rows_for_page


class Keys:
    KEY_UP, KEY_DOWN, KEY_HOME, KEY_END, KEY_ENTER, KEY_RESIZE = 259, 258, 262, 360, 343, 410
    KEY_LEFT, KEY_RIGHT, KEY_BTAB, KEY_F1, KEY_F5 = 260, 261, 353, 265, 269
    KEY_BACKSPACE, KEY_DC = 263, 330
    A_REVERSE, A_BOLD = 1, 2

    class error(Exception):
        pass

    @staticmethod
    def curs_set(value):
        pass

    @staticmethod
    def has_colors():
        return False


class Screen:
    def __init__(self, keys, height=25, width=100):
        self.keys = iter(keys)
        self.size = (height, width)
        self.lines = []

    def keypad(self, value):
        pass

    def getmaxyx(self):
        return self.size

    def erase(self):
        pass

    def addnstr(self, *args):
        self.lines.append(args)

    def refresh(self):
        pass

    def getch(self):
        return next(self.keys)

    def get_wch(self):
        return next(self.keys)

    def move(self, *args):
        pass


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.parser = build_parser()
        self.actions = catalog(self.parser)
        self.definitions = entries(STATES)

    def test_all_cli_actions_and_parameters_are_available_in_tui(self):
        sub = next(a for a in self.parser._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual({a.command for a in self.actions}, set(sub.choices))
        self.assertNotIn("menu", sub.choices)
        for action in self.actions:
            self.assertIn(action.page, PAGES)
            expected = {
                a.dest for a in action.parser._actions if not isinstance(a, argparse._HelpAction)
            } | {"json", "color", "no_color"}
            self.assertEqual({f.key for f in action.fields}, expected)
        self.assertTrue(all(rows_for_page(self.actions, self.definitions, page) for page in PAGES))

    def test_action_form_emits_same_cli_and_never_executes_on_enter_alone(self):
        status = next(a for a in self.actions if a.command == "status")
        self.assertEqual(form(Screen([Keys.KEY_F5]), Keys, status, self.parser), ["status"])
        self.assertEqual(form(Screen([7]), Keys, status, self.parser), ["status"])
        plan = next(a for a in self.actions if a.command == "plan")
        self.assertIsNone(form(Screen([Keys.KEY_F5, 27]), Keys, plan, self.parser))
        self.assertIsNone(form(Screen([27]), Keys, status, self.parser))

    def test_models_form_offers_how_strategy_gets_the_data(self):
        models = next(a for a in self.actions if a.command == "models")
        values = models.defaults()
        values["source"] = "inputs/Store.twbx"
        screen = Screen([Keys.KEY_F5])
        self.assertEqual(
            form(screen, Keys, models, self.parser, saved_values=values),
            ["models", "--source", "inputs/Store.twbx"],
        )
        shown = [line[2] for line in screen.lines]
        self.assertIn("  How Strategy gets the data = in-memory (the default)", shown)
        # Down to the field, Left from blank wraps to the last choice, upload.
        keys = [Keys.KEY_DOWN] * 4 + [Keys.KEY_LEFT, Keys.KEY_F5]
        argv = form(Screen(keys), Keys, models, self.parser, saved_values=values)
        self.assertEqual(
            argv, ["models", "--source", "inputs/Store.twbx", "--serve-mode", "upload"]
        )
        # The form shows two lines of help, wrapped to the width less 5: fits 80 columns.
        self.assertLessEqual(len(textwrap.wrap(models.fields[4].description, 75)), 2)

    def test_required_optional_choice_and_boolean_values_roundtrip(self):
        action = next(a for a in self.actions if a.command == "plan")
        values = action.defaults()
        values.update(
            source="inputs/a file.twb",
            name="test",
            route="sql",
            preserve_colors=True,
            no_publish=True,
            json=True,
            color="never",
        )
        args = action.arguments(values)
        parsed = self.parser.parse_args(args)
        self.assertEqual(parsed.source, "inputs/a file.twb")
        self.assertEqual(parsed.route, "sql")
        self.assertTrue(parsed.preserve_colors)
        self.assertTrue(parsed.no_publish)
        self.assertTrue(parsed.json)
        self.assertEqual(parsed.color, "never")
        self.assertIn("'inputs/a file.twb'", action.equivalent(values))

    def test_missing_required_positionals_cannot_shift_into_optional_fields(self):
        action = next(a for a in self.actions if a.command == "inspect")
        with self.assertRaisesRegex(ValueError, "Run or object"):
            action.arguments(action.defaults())
        self.assertIn("<subject>", action.equivalent(action.defaults()))

    def test_exclusive_reference_fields_are_not_both_emitted(self):
        action = next(a for a in self.actions if a.command == "configure")
        values = action.defaults()
        values.update(run="test", validation="config.json", tableau_export="source.tsv")
        field = next(f for f in action.fields if f.key == "tableau_export")
        action.clear_exclusive_peers(values, field)
        parsed = self.parser.parse_args(action.arguments(values))
        self.assertIsNone(parsed.validation)
        self.assertEqual(parsed.tableau_export, "source.tsv")

    def test_learn_covers_every_displayed_state_and_separates_acceptance(self):
        defined = {e["key"] for e in self.definitions if e["section"] == "states"}
        self.assertTrue(set(STATES) <= defined)
        description = lookup(STATES, "succeeded")[0]["description"]
        self.assertIn("Full visual", description)
        self.assertTrue(lookup(STATES, "grain", section="terms"))
        self.assertTrue(lookup(STATES, "outcome_unknown", section="states"))

    def test_glossary_and_help_are_also_callable_from_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["glossary", "succeeded", "--json"])
        import json

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())[0]["key"], "succeeded")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["help", "inspect", "--json"])
        self.assertEqual(code, 0)
        self.assertIn("--path", json.loads(out.getvalue())["help"])

    def test_only_bare_invocation_launches_tui(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True

        with (
            patch("sys.stdin", Terminal()),
            patch("sys.stdout", Terminal()),
            patch("stc_migration.interfaces.control_cli.tui", return_value=0) as ui,
        ):
            self.assertEqual(main([]), 0)
            ui.assert_called_once()
        with (
            patch("sys.stdout", io.StringIO()),
            patch("stc_migration.interfaces.control_cli.tui") as ui,
        ):
            self.assertEqual(main(["menu", "--json"]), 2)
            ui.assert_not_called()
            self.assertEqual(main(["--json"]), 0)
            ui.assert_not_called()


if __name__ == "__main__":
    unittest.main()

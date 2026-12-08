"""Guided creation and update of the local .env file: ./dev env

Run it any time. It keeps the values you already have, generates the local warehouse
passwords, asks only about the parts you say you need, and shows a summary before saving.
"""

import argparse
from datetime import datetime
import getpass
import os
from pathlib import Path
import shutil
import sys

from stc_migration.adapters.environment import settings_file as env
from stc_migration.adapters.strategy.settings import sources
from stc_migration.workspace import DEFAULT_WORKSPACE

OPTIONAL_GROUPS = ("strategy", "sds", "tableau")
QUESTIONS = {
    "strategy": "Will you run live migrations against a real Strategy environment?",
    "sds": "Will you connect Strategy to the warehouse yourself with an SDS agent?",
    "tableau": "Will you download workbooks from Tableau Server or Tableau Cloud?",
}


class Screen:
    """Plain terminal output; colour only on an interactive terminal without NO_COLOR."""

    def __init__(self, stream=sys.stdout):
        self.stream = stream
        self.color = stream.isatty() and not os.environ.get("NO_COLOR")

    def paint(self, text, code):
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def say(self, text="", style=None):
        codes = {"title": "1", "good": "32", "warn": "33", "bad": "31", "muted": "2"}
        print(self.paint(text, codes[style]) if style else text, file=self.stream)

    def heading(self, text):
        self.say()
        self.say(text, "title")
        self.say("-" * len(text), "muted")


def mask(setting, value):
    if not value:
        return "(empty)"
    if setting.is_secret:
        return "******** (set)"
    return value


class Wizard:
    def __init__(self, path, screen=None, ask=input, ask_secret=getpass.getpass):
        self.path = Path(path)
        self.screen = screen or Screen()
        self.ask = ask
        self.ask_secret = ask_secret
        self.existed = self.path.exists()
        self.original = env.read(self.path)
        self.values = dict(self.original)

    # ----- small prompts -------------------------------------------------------------
    def yes_no(self, question, default):
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            answer = self.ask(f"{question} {hint} ").strip().lower()
            if not answer:
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self.screen.say("Please answer y or n.", "warn")

    def prompt(self, setting):
        current = self.values.get(setting.key, "")
        if env.is_placeholder(current):
            current = ""
        self.screen.say()
        self.screen.say(f"{setting.key}", "title")
        self.screen.say("  " + setting.help, "muted")
        if setting.kind == "choice":
            self.screen.say("  Options: " + ", ".join(setting.choices), "muted")
        while True:
            if setting.is_secret:
                shown = "Enter keeps the current one" if current else "Enter leaves it empty"
                answer = self.ask_secret(f"  Value (hidden as you type; {shown}): ")
            else:
                shown = current or setting.default
                answer = self.ask(f"  Value [{shown}]: " if shown else "  Value: ")
            if not answer.strip():
                value = current or ("" if setting.is_secret else setting.default)
            elif answer.strip() == "-":
                value = ""
            else:
                value = env.normalize(setting, answer)
            problem = env.check(setting, value)
            if problem:
                self.screen.say(f"  That value {problem}. Try again.", "bad")
                continue
            try:
                env.quote(value)
            except ValueError as error:
                self.screen.say(f"  {error}. Try again.", "bad")
                continue
            self.values[setting.key] = value
            return

    # ----- steps ---------------------------------------------------------------------
    def warehouse(self, review):
        self.screen.heading("Local warehouse")
        self.screen.say(env.GROUPS["warehouse"][1])
        generated = env.fill_generated(self.values)
        if generated:
            self.screen.say(f"Generated {len(generated)} new password(s): " + ", ".join(generated))
        else:
            self.screen.say("Your existing warehouse settings are kept.", "good")
        if review:
            admin_before = self.original.get("PGADMIN_PASSWORD", "")
            for s in env.SETTINGS:
                if s.group == "warehouse":
                    self.prompt(s)
            admin_after = self.values.get("PGADMIN_PASSWORD", "")
            if (
                admin_before
                and not env.is_placeholder(admin_before)
                and admin_after != admin_before
            ):
                self.screen.say(
                    "You changed PGADMIN_PASSWORD. A warehouse that already started keeps the old "
                    "password; see docs/troubleshooting.md, section 'Login failures after "
                    "changing passwords in .env'.",
                    "warn",
                )

    def optional_group(self, group, forced=False):
        configured = describe(self.values, group)[0] != "not set up"
        title, description = env.GROUPS[group]
        self.screen.heading(title)
        self.screen.say(description)
        if not forced and not self.yes_no(QUESTIONS[group], default=configured):
            self.screen.say("Skipped. Run ./dev env again whenever you need it.", "muted")
            return
        self.screen.say(
            "Press Enter to keep the value shown in [brackets]. Type - to clear a value.", "muted"
        )
        settings = [s for s in env.SETTINGS if s.group == group]
        if group == "strategy":
            settings = self.strategy_sign_in(settings)
        for s in settings:
            self.prompt(s)

    def strategy_sign_in(self, settings):
        """Ask only for the sign-in method the person actually uses."""
        token = bool(self.values.get("STRATEGY_API_TOKEN"))
        self.screen.say()
        self.screen.say("How do you sign in to Strategy?", "title")
        self.screen.say("  1) User name and password (most people)")
        self.screen.say("  2) API token")
        while True:
            answer = self.ask(f"  Choose 1 or 2 [{2 if token else 1}]: ").strip() or (
                "2" if token else "1"
            )
            if answer in ("1", "2"):
                break
        if answer == "1":
            self.values["STRATEGY_API_TOKEN"] = ""
            skip = {"STRATEGY_API_TOKEN"}
        else:
            skip = {"STRATEGY_USERNAME", "STRATEGY_PASSWORD", "STRATEGY_LOGIN_MODE"}
        return [s for s in settings if s.key not in skip]

    def summary(self):
        self.screen.heading("Summary")
        for group, (title, _) in env.GROUPS.items():
            state, style, problems = describe(self.values, group)
            self.screen.say(f"{title}: {state}", style)
            if state == "not set up":
                continue
            for s in env.SETTINGS:
                if s.group == group:
                    self.screen.say(f"    {s.key:34} {mask(s, self.values.get(s.key, ''))}")
            for problem in problems:
                self.screen.say("    ! " + problem, "warn")

    def save(self):
        if self.existed:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = self.path.with_name(f".env.backup-{stamp}")
            shutil.copy2(self.path, backup)
            backup.chmod(0o600)
            self.screen.say(f"Previous file kept as {backup.name} (also never committed).", "muted")
        env.write(self.path, self.values)
        self.screen.say(f"Saved {self.path}. Only your user can read it.", "good")

    def run(self, only=None, review=False):
        self.screen.say("Settings for the STC migration tool", "title")
        self.screen.say(f"File: {self.path}" + ("" if self.existed else " (will be created)"))
        self.screen.say(
            "This file holds passwords and is never committed to git. Nothing is saved until "
            "you confirm at the end. Press Ctrl+C to stop without saving."
        )
        groups = [only] if only else ["warehouse", *OPTIONAL_GROUPS]
        for group in groups:
            if group == "warehouse":
                self.warehouse(review or only == "warehouse")
            elif group == "sds" and not only and not self.values.get("STRATEGY_LIBRARY_URL"):
                continue
            else:
                self.optional_group(group, forced=bool(only))
        self.summary()
        if self.values == self.original and self.existed:
            self.screen.say()
            self.screen.say("Nothing changed.", "good")
            return 0
        self.screen.say()
        if not self.yes_no("Save these settings?", default=True):
            self.screen.say("Nothing was saved.", "warn")
            return 1
        self.save()
        self.next_steps()
        return 0

    def next_steps(self):
        self.screen.say()
        self.screen.say("Next:", "title")
        self.screen.say("  ./init                    finish setting up and start the warehouse")
        if env.group_status(self.values, "strategy")[0]:
            self.screen.say("  ./migrate doctor --live   sign in to Strategy (read-only) to check")


def describe(values, group):
    """Return (state, style, problems) for one part of the settings."""
    ready, problems = env.group_status(values, group)
    if ready:
        return "ready", "good", []
    started = any(
        values.get(s.key) and not env.is_placeholder(values[s.key])
        for s in env.SETTINGS
        if s.group == group and not s.default
    )
    if group != "warehouse" and not started:
        return "not set up", "muted", []
    return "incomplete", "warn", problems


def non_interactive(path, screen):
    existed = path.exists()
    original = env.read(path)
    values = dict(original)
    generated = env.fill_generated(values)
    if existed and values == original:
        screen.say(".env already has every local warehouse setting. Nothing changed.", "good")
        return 0
    env.write(path, values)
    screen.say(
        f"{'Updated' if existed else 'Created'} {path.name}"
        + (f" with {len(generated)} generated password(s)." if generated else "."),
        "good",
    )
    return 0


def report(path, screen, only=None):
    """Print each part's state. Exit 0 when the warehouse part (or the --only part) is ready."""
    if not path.exists():
        screen.say("No .env yet. Run ./dev env to create it.", "bad")
        return 1
    values = env.read(path)
    for group, (title, _) in env.GROUPS.items():
        if only and group != only:
            continue
        state, style, problems = describe(values, group)
        screen.say(f"{title}: {state}", style)
        for problem in problems:
            screen.say("    " + problem, "muted")
    return 0 if env.group_status(values, only or "warehouse")[0] else 1


def profile_values(screen=None):
    """Return what a migration profile sets over .env, and say so when a screen is given.

    ./dev env edits .env only, so a person must know when ./migrate reads other files.
    """
    try:
        base, profile, overrides = sources(DEFAULT_WORKSPACE)
    except FileNotFoundError as error:
        if screen:
            screen.say(str(error), "bad")
        return {}
    if screen and base != DEFAULT_WORKSPACE / ".env":
        screen.say(
            f"Note: ./migrate reads {base.relative_to(DEFAULT_WORKSPACE)} instead of .env "
            "(STC_MIGRATION_ENV_FILE). ./dev env edits .env only.",
            "warn",
        )
    if screen and profile:
        name = profile.relative_to(DEFAULT_WORKSPACE)
        screen.say(
            f"Note: {name} overrides {', '.join(sorted(overrides)) or 'nothing'}. "
            f"Edit {name} to change those. See docs/operations.md, "
            "'Configure a Strategy target profile'.",
            "warn",
        )
    return overrides


EXAMPLE_ROWS = 105


def verify_warehouse(values, screen):
    """Read the example table the way the tool does: as poc_migration_ro over localhost."""
    import psycopg

    try:
        with psycopg.connect(
            host="127.0.0.1",
            port=int(values.get("PGHOST_PORT") or 54329),
            dbname=values.get("PGDATABASE") or "stc_poc",
            user="poc_migration_ro",
            password=values.get("POC_READER_PASSWORD", ""),
            connect_timeout=10,
        ) as conn:
            rows = conn.execute("SELECT count(*) FROM migration_contract.nyc311_100").fetchone()[0]
    except psycopg.OperationalError as error:
        message = str(error).strip().splitlines()[0]
        screen.say("  Could not sign in to the warehouse: " + message, "bad")
        if "password authentication failed" in message:
            screen.say(
                "  The warehouse was first started with other passwords. See "
                "docs/troubleshooting.md, 'Login failures after changing passwords in .env'.",
                "warn",
            )
        return 1
    except psycopg.Error as error:
        screen.say("  The example data is not readable: " + str(error).strip(), "bad")
        return 1
    if rows != EXAMPLE_ROWS:
        screen.say(f"  Expected {EXAMPLE_ROWS} example rows, found {rows}.", "bad")
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="./dev env",
        description="Create or update the local .env file step by step. Existing values are kept.",
    )
    parser.add_argument(
        "--only",
        choices=list(env.GROUPS),
        help="Go straight to one part, for example --only strategy (with --check: check only it)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--review", action="store_true", help="Also show and allow editing the warehouse settings"
    )
    mode.add_argument(
        "--generate",
        action="store_true",
        help="No questions: fill in missing warehouse passwords and defaults only",
    )
    mode.add_argument(
        "--check", action="store_true", help="Report which parts are ready; change nothing"
    )
    mode.add_argument("--print-example", action="store_true", help="Print the text of .env.example")
    mode.add_argument("--get", metavar="KEY", help="Print one setting that is not a secret")
    mode.add_argument(
        "--verify-warehouse",
        action="store_true",
        help="Sign in as the tool's read-only user and read the example data",
    )
    parser.add_argument("--file", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    path = args.file or DEFAULT_WORKSPACE / ".env"
    screen = Screen()
    if args.print_example:
        sys.stdout.write(env.render({}, example=True))
        return 0
    if args.get:
        setting = env.BY_KEY.get(args.get)
        if setting is None or setting.is_secret:
            screen.say(f"{args.get} is unknown or secret; open .env to see it.", "bad")
            return 2
        values = env.read(path)
        if args.file is None:
            values.update(profile_values())
        print(values.get(args.get) or setting.default)
        return 0
    if args.verify_warehouse:
        return verify_warehouse(env.read(path), screen)
    if args.check:
        code = report(path, screen, args.only)
        if args.file is None:
            profile_values(screen)
        return code
    if args.generate:
        return non_interactive(path, screen)
    if not sys.stdin.isatty():
        screen.say(
            "./dev env asks questions, so it needs a terminal. Use --generate instead.", "bad"
        )
        return 2
    if args.file is None:
        profile_values(screen)
    try:
        return Wizard(path, screen).run(only=args.only, review=args.review)
    except (KeyboardInterrupt, EOFError):
        screen.say()
        screen.say("Stopped. Nothing was saved.", "warn")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

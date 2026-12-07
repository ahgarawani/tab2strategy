"""Dependency-free terminal presentation, paging and credential redaction."""

import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

SECRET_KEY = re.compile(
    r"(^|_)(password|passwd|secret|api_token|access_token|auth_token|authorization|cookie|username)($|_)",
    re.I,
)
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
MIGRATION_PROGRESS_PREFIX = "MIGRATION_PROGRESS "


from stc_migration.adapters.strategy.settings import credentials


class Console:
    CODES = {
        "good": "32",
        "warning": "33",
        "bad": "31",
        "title": "1;36",
        "muted": "90",
        "info": "36",
    }

    def __init__(self, root, color="auto", json_mode=False, stream=None, error_stream=None):
        self.root, self.json_mode = Path(root), json_mode
        self.out, self.err = stream or sys.stdout, error_stream or sys.stderr
        self.color = color == "always" or (
            color == "auto" and self.out.isatty() and "NO_COLOR" not in os.environ
        )
        if color == "never" or json_mode:
            self.color = False
        self.secrets = [
            v for k, v in credentials(root).items() if SECRET_KEY.search(k) and len(v) >= 4
        ]

    def redact(self, value):
        if isinstance(value, dict):
            return {
                k: "<redacted>" if SECRET_KEY.search(k) else self.redact(v)
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [self.redact(v) for v in value]
        if isinstance(value, str):
            for secret in sorted(self.secrets, key=len, reverse=True):
                value = value.replace(secret, "<redacted>")
            value = re.sub(
                r"""(?i)(\b(?:password|passwd|secret|api_token|access_token|auth_token|authorization|cookie|username)\s*(?:=|:)\s*)(["'])(.*?)\2""",
                lambda m: m[1] + m[2] + "<redacted>" + m[2],
                value,
            )
            return ANSI.sub("", value)
        return value

    def paint(self, value, style="info"):
        value = str(value)
        return f"\033[{self.CODES[style]}m{value}\033[0m" if self.color else value

    def say(self, value="", style=None, progress=False):
        value = str(self.redact(str(value)))
        if style:
            value = self.paint(value, style)
        print(value, file=self.err if self.json_mode or progress else self.out, flush=True)

    def emit(self, value):
        print(
            json.dumps(self.redact(value), indent=2, ensure_ascii=False, default=str), file=self.out
        )

    def migration_progress(self, stages, statuses, active=None, label=None):
        if os.environ.get("MIGRATION_TUI_PROGRESS") != "1":
            return
        event = {
            "seconds": stages,
            "completed": [key for key in stages if statuses.get(key) == "succeeded"],
            "active": active,
            "label": self.redact(label),
            "timestamp": time.monotonic(),
        }
        print(MIGRATION_PROGRESS_PREFIX + json.dumps(event), file=self.err, flush=True)

    def table(self, columns, rows):
        rows = [[str(self.redact(str(v))).replace("\n", " ") for v in row] for row in rows]
        width = max(shutil.get_terminal_size((120, 30)).columns, 60)
        widths = [min(max([len(c)] + [len(r[i]) for r in rows]), 54) for i, c in enumerate(columns)]
        while sum(widths) + 3 * (len(widths) - 1) > width and max(widths) > 14:
            i = max(range(len(widths)), key=widths.__getitem__)
            widths[i] -= 1

        def line(row):
            cells = []
            for column, v, w in zip(columns, row, widths):
                cell = (v if len(v) <= w else v[: w - 1] + "…").ljust(w)
                if column == "STATE":
                    text = v.casefold()
                    style = (
                        "bad"
                        if any(k in text for k in ("failure", "failed", "stopped", "interrupted"))
                        else "warning"
                        if any(
                            k in text
                            for k in ("pending", "incomplete", "not started", "needs", "deferred")
                        )
                        else "good"
                        if any(k in text for k in ("passed", "checked", "approved", "ready"))
                        else "info"
                    )
                    cell = self.paint(cell, style)
                cells.append(cell)
            return " | ".join(cells)

        self.say(line(columns), "title")
        for row in rows:
            print(line(row), file=self.out)
        if not rows:
            self.say("No matching items.", "muted")

    def document(self, value, pager=False):
        if not isinstance(value, str):
            value = json.dumps(self.redact(value), indent=2, ensure_ascii=False)
        else:
            value = self.redact(value)
        lines = value.splitlines()
        page_size = max(10, shutil.get_terminal_size((120, 30)).lines - 4)
        if not pager or not self.out.isatty() or not sys.stdin.isatty():
            self.say(value)
            return
        for i in range(0, len(lines), page_size):
            self.say("\n".join(lines[i : i + page_size]))
            if i + page_size < len(lines):
                try:
                    answer = input(self.paint("Enter: next page   q: stop > ", "muted"))
                except EOFError:
                    return
                if answer.lower().strip() == "q":
                    return

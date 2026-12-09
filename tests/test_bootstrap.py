"""The bootstrap scripts stay runnable on the machines they are for."""

import os
from pathlib import Path
import re
import shutil
import subprocess
from unittest import TestCase, skipUnless

ROOT = Path(__file__).resolve().parents[1]
UNIX = ROOT / "bootstrap/linux-macos.sh"
WINDOWS = ROOT / "bootstrap/windows.ps1"


class UnixBootstrapTests(TestCase):
    def test_is_valid_posix_shell(self):
        subprocess.run(["sh", "-n", str(UNIX)], check=True)

    def test_check_changes_nothing_and_uses_this_copy(self):
        result = subprocess.run(
            ["sh", str(UNIX), "--check"],
            capture_output=True,
            text=True,
            env={**os.environ, "NO_COLOR": "1"},
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"Using this copy: {ROOT}", result.stdout)
        self.assertIn("Nothing was changed (--check).", result.stdout)

    def test_documented_options_exist(self):
        text = UNIX.read_text(encoding="utf-8")
        for option in ("--check", "--yes", "--dir", "--repo"):
            self.assertIn(f"    {option}", text.replace("|-y", ""))


class WindowsBootstrapTests(TestCase):
    def test_is_ascii(self):
        # Windows PowerShell 5.1 reads a script without a BOM as the ANSI code page.
        WINDOWS.read_bytes().decode("ascii")

    def test_finds_its_unix_half(self):
        self.assertIn("'linux-macos.sh'", WINDOWS.read_text(encoding="ascii"))

    def test_no_variable_followed_by_colon_in_strings(self):
        # "$Distro:" parses as a drive-qualified variable; it must be written ${Distro}:.
        self.assertEqual(re.findall(r'"[^"\n]*\$[A-Za-z]+:[^"\n]*"', WINDOWS.read_text()), [])

    @skipUnless(shutil.which("pwsh"), "PowerShell is not installed")
    def test_parses(self):
        command = (
            "$e=$null; [Management.Automation.Language.Parser]::ParseFile("
            f"'{WINDOWS}', [ref]$null, [ref]$e) | Out-Null; exit $e.Count"
        )
        subprocess.run(["pwsh", "-NoProfile", "-Command", command], check=True)

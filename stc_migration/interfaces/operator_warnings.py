"""Warnings for the operator: missing settings or setup that would stop normal work.

Every check here is local and quick (well under a second), so screens can run them on
start and after a setting changes. A check that needs Strategy itself stays in
./migrate doctor --live.
"""

from importlib.util import find_spec
import json
import os
from pathlib import Path
import shutil
import socket

from stc_migration.adapters.environment import settings_file

BLOCKING = "blocking"  # runs that write to Strategy will fail
LIMITING = "limiting"  # some work is unavailable, or results cannot be checked

PACKAGES = {
    "psycopg": "Database driver (psycopg)",
    "yaml": "YAML reader (PyYAML)",
    "jsonschema": "Schema checker (jsonschema)",
    "mstrio": "Strategy library (mstrio)",
    "playwright": "Browser automation (Playwright)",
}


def _warning(key, severity, problem, stops, fix):
    return {"key": key, "severity": severity, "problem": problem, "stops": stops, "fix": fix}


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _warehouse_listening(port):
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.3):
            return True
    except (OSError, ValueError):
        return False


def _browser_installed():
    folder = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache/ms-playwright"
    )
    return any(folder.glob("chromium*"))


def _ready_models(root, datasource):
    """Published, reconciled Mosaic models on the configured datasource."""
    count = 0
    for path in (root / "outputs/mosaic").glob("**/deployment.json"):
        deployed, plan = _read_json(path), _read_json(path.with_name("plan.json"))
        if not deployed or not plan:
            continue
        if not (deployed.get("published") and deployed.get("reconciliation_passed")):
            continue
        if datasource and plan.get("datasource_id") != datasource:
            continue
        count += 1
    return count


def operator_warnings(root, environ=None):
    """What is missing, what it stops and how to fix it, most serious first."""
    root = Path(root)
    environ = os.environ if environ is None else environ
    path = root / ".env"
    found = []
    if not path.is_file():
        found.append(
            _warning(
                "settings-file",
                BLOCKING,
                "There is no settings file (.env).",
                "Every run that signs in to Strategy or checks numbers.",
                "Run ./init, or ./dev env, to create it.",
            )
        )
        values = {}
    else:
        values = settings_file.read(path)
    effective = {**values, **{k: v for k, v in environ.items() if k in settings_file.BY_KEY}}

    warehouse = []
    for setting in settings_file.SETTINGS:
        if setting.group == "warehouse" and path.is_file():
            value = effective.get(setting.key, "")
            if (value and settings_file.check(setting, value)) or (
                not value and (setting.required or setting.kind == "generated")
            ):
                warehouse.append(settings_file.LABELS[setting.key])
            continue
        if setting.group != "strategy":
            continue
        value = effective.get(setting.key, "")
        label = settings_file.LABELS[setting.key]
        problem = settings_file.check(setting, value) if value else None
        if problem:
            found.append(
                _warning(
                    "setting:" + setting.key,
                    BLOCKING,
                    f"{label} is not valid: {problem}.",
                    "Runs that use it.",
                    "Correct it on the Settings tab.",
                )
            )
        elif not value and setting.required and path.is_file():
            stops, fix = "Every run that signs in to Strategy.", "Set it on the Settings tab."
            found.append(
                _warning("setting:" + setting.key, BLOCKING, f"{label} is not set.", stops, fix)
            )
    if warehouse:
        found.append(
            _warning(
                "warehouse-settings",
                BLOCKING,
                "Warehouse settings are missing or still placeholders: "
                + ", ".join(warehouse)
                + ".",
                "Starting the warehouse and checking numbers against it.",
                "Run ./dev env --review; it fills in the passwords for you.",
            )
        )
    token = effective.get("STRATEGY_API_TOKEN")
    login = effective.get("STRATEGY_USERNAME") and effective.get("STRATEGY_PASSWORD")
    if path.is_file() and not token and not login:
        found.append(
            _warning(
                "strategy-sign-in",
                BLOCKING,
                "There is no way to sign in to Strategy: no user name and password, and no API "
                "token.",
                "Every run that signs in to Strategy.",
                "Set the user name and password, or an API token, on the Settings tab.",
            )
        )
    if path.is_file() and not effective.get("STRATEGY_DASHBOARD_TEMPLATE_ID"):
        found.append(
            _warning(
                "template",
                LIMITING,
                "No blank dashboard template is set.",
                "Migrating a whole workbook at once.",
                "Ask the project owner for the template ID and set it on the Settings tab.",
            )
        )

    missing = [name for module, name in PACKAGES.items() if find_spec(module) is None]
    if missing:
        found.append(
            _warning(
                "packages",
                BLOCKING,
                "Some tool components are not installed: " + ", ".join(missing) + ".",
                "Runs that need them.",
                "Run ./dev setup --live.",
            )
        )
    elif not _browser_installed():
        found.append(
            _warning(
                "browser",
                BLOCKING,
                "The browser the tool uses to draw charts is not installed.",
                "Drawing charts in Strategy.",
                "Run ./dev setup --live.",
            )
        )

    port = effective.get("PGHOST_PORT") or "54329"
    if not shutil.which("docker"):
        found.append(
            _warning(
                "docker",
                LIMITING,
                "Docker is not available, so the local warehouse cannot run.",
                "Checking numbers against the warehouse.",
                "Install Docker Desktop and turn on its WSL integration (docs/setup-windows.md).",
            )
        )
    elif path.is_file() and not _warehouse_listening(port):
        found.append(
            _warning(
                "warehouse",
                LIMITING,
                f"The local warehouse is not running (nothing answers on port {port}).",
                "Checking numbers against the warehouse.",
                "Start it with ./dev warehouse.",
            )
        )

    if path.is_file() and not _ready_models(
        root, effective.get("STRATEGY_WAREHOUSE_DATASOURCE_ID")
    ):
        found.append(
            _warning(
                "mosaic",
                LIMITING,
                "No checked Mosaic model is recorded for the configured warehouse datasource.",
                "Migrating dashboards: each one needs a Mosaic model that holds its data.",
                "Create them with ./migrate models --source WORKBOOK (M on the Workbooks "
                "tab), or copy the records of whoever set them up into outputs/mosaic/.",
            )
        )

    if not any((root / "inputs").rglob("*.twb*")):
        found.append(
            _warning(
                "workbooks",
                LIMITING,
                "There are no Tableau workbooks in inputs/.",
                "Finding dashboards to migrate.",
                "Copy .twb or .twbx files into inputs/, then press R on the Workbooks tab.",
            )
        )

    overridden = sorted(
        settings_file.LABELS[k]
        for k in settings_file.BY_KEY
        if k in environ and environ[k] != values.get(k)
    )
    if overridden:
        found.append(
            _warning(
                "exported",
                LIMITING,
                "Values exported in this terminal replace the settings file: "
                + ", ".join(overridden)
                + ".",
                "Changes made on the Settings tab, for these settings.",
                "Close this terminal, or unset them, if that is not intended.",
            )
        )
    legacy = Path(root) / ".env.migration"
    if legacy.is_file():
        old = settings_file.read(legacy)
        differ = sorted(
            settings_file.LABELS[k]
            for k in settings_file.BY_KEY
            if old.get(k) and old[k] != values.get(k)
        )
        if differ:
            found.append(
                _warning(
                    "legacy-profile",
                    BLOCKING,
                    ".env.migration is no longer read, and it disagrees with .env on: "
                    + ", ".join(differ)
                    + ".",
                    "Runs use the values in .env, which may be another Strategy project.",
                    "Copy the values you want into .env on the Settings tab, then delete "
                    ".env.migration.",
                )
            )
    found.sort(key=lambda w: w["severity"] != BLOCKING)
    return found


def summary(warnings):
    """One line for the top of a screen, or None when nothing is missing."""
    if not warnings:
        return None
    blocking = [w for w in warnings if w["severity"] == BLOCKING]
    first = (blocking or warnings)[0]["problem"]
    others = len(warnings) - 1
    more = f" (+{others} more)" if others else ""
    lead = "Runs will fail: " if blocking else "Limited: "
    return f"{lead}{first}{more} F8: details"

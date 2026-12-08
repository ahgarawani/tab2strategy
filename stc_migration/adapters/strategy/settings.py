"""Load runtime settings from the one settings file, .env in the workspace.

Every setting is defined once in adapters/environment/settings_file.py and its value
lives in .env, edited with ./dev env or the TUI's Settings tab. A variable exported in
the shell takes precedence, for one-off overrides and automation.
"""

import os
from pathlib import Path

from stc_migration.adapters.environment import settings_file
from stc_migration.workspace import DEFAULT_WORKSPACE


def settings_path(root):
    """The settings file for a workspace."""
    return Path(root) / ".env"


def credentials(root):
    """Settings from .env, with exported environment variables taking precedence."""
    values = settings_file.read(settings_path(root))
    values.update(os.environ)
    return values


def load_settings(root):
    for key, value in credentials(root).items():
        os.environ.setdefault(key, value)
    return os.environ


def worker_settings():
    return load_settings(DEFAULT_WORKSPACE)

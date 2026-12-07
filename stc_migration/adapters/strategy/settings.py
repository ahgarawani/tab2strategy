"""Load Strategy worker settings with process environment values taking precedence."""

import os
from pathlib import Path

from stc_migration.adapters.environment import settings_file
from stc_migration.workspace import DEFAULT_WORKSPACE


def load_settings(root):
    for key, value in settings_file.read(Path(root) / ".env").items():
        os.environ.setdefault(key, value)
    return os.environ


def credentials(root):
    values = dict(os.environ)
    for key, value in settings_file.read(Path(root) / ".env").items():
        values.setdefault(key, value)
    return values


def worker_settings():
    return load_settings(DEFAULT_WORKSPACE)

"""Load Strategy worker settings with process environment values taking precedence."""

from stc_migration.workspace import DEFAULT_WORKSPACE
import os
from pathlib import Path


def load_settings(root):
    for line in (root / ".env").read_text().splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key, value)
    return os.environ


def credentials(root):
    values = dict(os.environ)
    env = Path(root) / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values.setdefault(k, v.strip().strip("\"'"))
    return values


def worker_settings():
    return load_settings(DEFAULT_WORKSPACE)

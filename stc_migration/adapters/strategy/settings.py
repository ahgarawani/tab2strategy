"""Load runtime settings from the workspace and an optional migration profile."""

import os
from pathlib import Path

from stc_migration.adapters.environment import settings_file
from stc_migration.workspace import DEFAULT_WORKSPACE


def settings_path(root, profile):
    """Find the local credentials file without changing the workspace."""
    location = os.environ.get(
        "STC_MIGRATION_ENV_FILE", profile.get("STC_MIGRATION_ENV_FILE", ".env")
    )
    return Path(root) / Path(location).expanduser()


def profile_path(root):
    """Return the migration profile that applies, or None.

    STC_MIGRATION_PROFILE names it; the default is .env.migration, which is optional.
    A profile named explicitly must exist.
    """
    name = os.environ.get("STC_MIGRATION_PROFILE", ".env.migration")
    if not name:
        return None
    path = Path(root) / Path(name).expanduser()
    if path.is_file():
        return path
    if "STC_MIGRATION_PROFILE" in os.environ:
        raise FileNotFoundError(f"Migration profile does not exist: {path}")
    return None


def sources(root):
    """Return the settings file, the profile file (or None) and the profile's values."""
    profile = profile_path(root)
    overrides = settings_file.read(profile) if profile else {}
    return settings_path(root, overrides), profile, overrides


def describe_sources(root):
    """Name the settings files in the order they apply, and the keys a profile overrides.

    Never includes a value, so the text is safe to print.
    """
    base, profile, overrides = sources(root)

    def name(path):
        return os.path.relpath(path, root)

    lines = [f"{name(base)} ({'found' if base.is_file() else 'missing'})"]
    if profile:
        keys = ", ".join(sorted(overrides)) or "nothing"
        lines.append(f"then {name(profile)}, which overrides {keys}")
    return lines


def credentials(root):
    """Resolve environment overrides, the selected profile and local credentials."""
    base, _, overrides = sources(root)
    values = settings_file.read(base)
    values.update(overrides)
    values.update(os.environ)
    return values


def load_settings(root):
    for key, value in credentials(root).items():
        os.environ.setdefault(key, value)
    return os.environ


def worker_settings():
    return load_settings(DEFAULT_WORKSPACE)

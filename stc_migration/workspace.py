"""Locate package resources and the workspace selected for a worker process."""

import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
checkout = PACKAGE_ROOT if (PACKAGE_ROOT / "migrate").is_file() else Path.cwd()
DEFAULT_WORKSPACE = Path(os.environ.get("STC_MIGRATION_WORKSPACE", checkout)).resolve()

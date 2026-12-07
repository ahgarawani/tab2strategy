"""Locate the project folder that holds inputs/, outputs/, config/ and .env.

The tool runs from its source folder; it is not installed as a package. Stage workers are
started by the pipeline with STC_MIGRATION_WORKSPACE set, so they use the same folder as
the command that started them (tests use this to run workers in temporary folders).
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE = Path(os.environ.get("STC_MIGRATION_WORKSPACE", PROJECT_ROOT)).resolve()

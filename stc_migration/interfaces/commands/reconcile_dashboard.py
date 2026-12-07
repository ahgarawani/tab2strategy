"""Validate actual persisted native-grid values against SQL and Tableau exports."""

from stc_migration.workspace import DEFAULT_WORKSPACE

from pathlib import Path
import sys

ROOT = DEFAULT_WORKSPACE

from stc_migration.application.reconciliation import (
    write_rows,
)  # Imported by qualification tools.
from stc_migration.interfaces.reconciliation import dashboard_command


def main():
    dashboard_command(ROOT)


if __name__ == "__main__":
    main()

"""Validate actual persisted native-grid values against SQL and Tableau exports."""

from tab2strategy.workspace import DEFAULT_WORKSPACE

from pathlib import Path
import sys

ROOT = DEFAULT_WORKSPACE

from tab2strategy.application.reconciliation import (
    write_rows,
)  # Imported by qualification tools.
from tab2strategy.interfaces.reconciliation import dashboard_command


def main():
    dashboard_command(ROOT)


if __name__ == "__main__":
    main()

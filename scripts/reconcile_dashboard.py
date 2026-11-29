"""Validate actual persisted native-grid values against SQL and Tableau exports."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from service.reconciliation import write_rows  # Imported by qualification tools.
from service.interfaces.reconciliation import dashboard_command


def main():
    dashboard_command(ROOT)


if __name__ == "__main__":
    main()

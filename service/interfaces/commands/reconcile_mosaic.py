"""Execute a live model and compare it with declarative SQL/Tableau references."""

from service.workspace import DEFAULT_WORKSPACE

from pathlib import Path
import sys

ROOT = DEFAULT_WORKSPACE

from service.application.reconciliation import (
    write_rows,
)  # Imported by qualification tools.
from service.interfaces.reconciliation import mosaic_command


def main():
    mosaic_command(ROOT)


if __name__ == "__main__":
    main()

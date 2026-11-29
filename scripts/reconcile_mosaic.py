"""Execute a live model and compare it with declarative SQL/Tableau references."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from service.reconciliation import write_rows  # Imported by qualification tools.
from service.interfaces.reconciliation import mosaic_command


def main():
    mosaic_command(ROOT)


if __name__ == "__main__":
    main()

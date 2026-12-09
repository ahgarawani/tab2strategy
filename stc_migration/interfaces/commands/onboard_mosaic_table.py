"""Explicitly onboard an unmodeled PostgreSQL table and its physical attributes."""

import argparse
from pathlib import Path

from stc_migration.adapters.strategy.deploy import SERVE_MODES
from stc_migration.adapters.workers.onboard_mosaic_table import (
    onboard_mosaic_table,
    make_plan,
    onboard,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--table", required=True, action="append")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--label",
        help="Model name prefix. Defaults to the first word of the workbook name.",
    )
    parser.add_argument(
        "--serve-mode",
        choices=SERVE_MODES,
        default="in_memory",
        help="in_memory loads the table into Strategy; connect_live queries the warehouse",
    )
    args = parser.parse_args()
    return onboard_mosaic_table(
        source=args.source,
        selected_table=args.table,
        label=args.label,
        selected_output=args.output,
        serve_mode=args.serve_mode,
    )


if __name__ == "__main__":
    main()

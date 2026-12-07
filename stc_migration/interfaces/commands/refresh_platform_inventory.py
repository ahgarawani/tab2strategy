"""Read Strategy objects and rebuild the local index; no vendor object writes.

Tableau sources remain the configured local Desktop workbook files. This does
not enumerate Tableau Server/Cloud or attest that a workbook executed there."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.refresh_platform_inventory import (
    refresh_platform_inventory,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--clear-events",
        action="store_true",
        help="Back up and clear the local sync event log; human decisions and execution evidence survive",
    )
    args = parser.parse_args()
    return refresh_platform_inventory(clear_events=args.clear_events)


if __name__ == "__main__":
    main()

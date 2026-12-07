"""Create a genuine native bar dataset bound to a required Mosaic model; no SQL fallback."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.deploy_mosaic_visual import deploy_mosaic_visual


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--deployment", type=Path, required=True)
    p.add_argument("--worksheet", required=True)
    p.add_argument("--source-dashboard", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--target-name")
    p.add_argument(
        "--source",
        type=Path,
        help="Read the exact source workbook for this model revision",
    )
    p.add_argument(
        "--worksheet-only",
        action="store_true",
        help="Qualify an isolated worksheet from a larger dashboard",
    )
    p.add_argument("--commit", action="store_true")
    args = p.parse_args()
    return deploy_mosaic_visual(
        deployment=args.deployment,
        source=args.source,
        worksheet_only=args.worksheet_only,
        target_name=args.target_name,
        worksheet=args.worksheet,
        source_dashboard=args.source_dashboard,
        output=args.output,
        commit=args.commit,
    )


if __name__ == "__main__":
    main()

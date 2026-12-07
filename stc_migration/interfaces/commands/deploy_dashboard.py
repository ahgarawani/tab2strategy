"""Create a persistent native grid from one bounded Tableau worksheet."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.deploy_dashboard import deploy_dashboard


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--deployment", type=Path, required=True)
    p.add_argument("--worksheet", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--commit", action="store_true")
    p.add_argument(
        "--report-mode", choices=["mosaic", "sql-projection"], default="mosaic"
    )
    args = p.parse_args()
    return deploy_dashboard(
        deployment=args.deployment,
        worksheet=args.worksheet,
        report_mode=args.report_mode,
        output=args.output,
        commit=args.commit,
    )


if __name__ == "__main__":
    main()

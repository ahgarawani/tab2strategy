"""Compile a fixed Tableau dashboard and create a native Mosaic-bound authoring draft."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.deploy_zoned_dashboard import deploy_zoned_dashboard


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("source", "model", "output"):
        p.add_argument("--" + flag, required=True, type=Path)
    p.add_argument("--dashboard", required=True)
    args = p.parse_args()
    return deploy_zoned_dashboard(
        selected_model=args.model,
        source=args.source,
        dashboard=args.dashboard,
        output=args.output,
    )


if __name__ == "__main__":
    main()

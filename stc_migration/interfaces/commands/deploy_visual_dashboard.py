"""Build a two-metric native dataset/dashboard; chart UI authoring is separate."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.deploy_visual_dashboard import deploy_visual_dashboard


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--path", type=Path, required=True)
    p.add_argument("--dashboard", required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--target-name")
    p.add_argument("--commit", action="store_true")
    args = p.parse_args()
    return deploy_visual_dashboard(
        path=args.path,
        dashboard=args.dashboard,
        target_name=args.target_name,
        output=args.output,
        commit=args.commit,
    )


if __name__ == "__main__":
    main()

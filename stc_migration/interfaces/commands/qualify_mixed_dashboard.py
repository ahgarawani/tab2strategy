"""Reconcile the shared Mosaic revision and build its mixed native dashboard."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.qualify_mixed_dashboard import (
    qualify_mixed_dashboard,
    check_frame,
    check_tableau,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["model-check", "build", "chart-check"])
    parser.add_argument("--source", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--dashboard", type=Path, required=True)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--tableau-manifest", type=Path)
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish the qualified dashboard to the current user’s Library",
    )
    parser.add_argument(
        "--grain", action="append", help="Reference grains in SQL statement order"
    )
    parser.add_argument("--target-name")
    parser.add_argument("--name", default="Requests Service Quality")
    args = parser.parse_args()
    if args.publish and (args.operation != "chart-check" or not args.tableau_manifest):
        parser.error("--publish requires chart-check with --tableau-manifest")
    return qualify_mixed_dashboard(
        model=args.model,
        references=args.references,
        operation=args.operation,
        dashboard=args.dashboard,
        grain=args.grain,
        source=args.source,
        name=args.name,
        target_name=args.target_name,
        tableau_manifest=args.tableau_manifest,
        publish=args.publish,
    )


if __name__ == "__main__":
    main()

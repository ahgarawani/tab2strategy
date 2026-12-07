"""Reconcile each saved native visual against the original PostgreSQL grain."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.validate_zoned_dashboard import (
    validate_zoned_dashboard,
    key_for_month,
    chart_values,
    source_values,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--check-actions", action="store_true")
    args = parser.parse_args()
    return validate_zoned_dashboard(
        dashboard=args.dashboard,
        selected_model=args.model,
        check_actions=args.check_actions,
    )


if __name__ == "__main__":
    raise SystemExit(main())

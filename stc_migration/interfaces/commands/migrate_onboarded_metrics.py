"""Migrate supported calculations into one already published physical-table model."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.migrate_onboarded_metrics import migrate_onboarded_metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "base-model", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--group", action="append", required=True)
    args = parser.parse_args()
    return migrate_onboarded_metrics(
        selected_source=args.source,
        base_model=args.base_model,
        group=args.group,
        output=args.output,
    )


if __name__ == "__main__":
    raise SystemExit(main())

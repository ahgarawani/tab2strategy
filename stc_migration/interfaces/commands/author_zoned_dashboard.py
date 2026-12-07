"""Replay the deterministic native zoned dashboard recipe in Strategy Library."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.author_zoned_dashboard import author_zoned_dashboard


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dashboard", type=Path, required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true")
    mode.add_argument("--add-headers", action="store_true")
    mode.add_argument("--wire-actions", action="store_true")
    mode.add_argument("--format-numbers", action="store_true")
    mode.add_argument("--color-marks", action="store_true")
    mode.add_argument("--verify-actions", action="store_true")
    args = p.parse_args()
    return author_zoned_dashboard(
        dashboard=args.dashboard,
        verify_actions=args.verify_actions,
        verify_only=args.verify_only,
        add_headers=args.add_headers,
        wire_actions=args.wire_actions,
        format_numbers=args.format_numbers,
        color_marks=args.color_marks,
    )


if __name__ == "__main__":
    raise SystemExit(main())

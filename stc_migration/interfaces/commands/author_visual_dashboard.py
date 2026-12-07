"""Deterministic headless UI fallback for two native horizontal bar charts.

No AI, browser-internal object mutation, or private HTTP authoring calls. Uses
normal Library controls. UI selectors are release-sensitive and fail closed."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.author_visual_dashboard import (
    author_visual_dashboard,
    author,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dashboard", type=Path, required=True)
    parser.add_argument(
        "--inspect-format",
        action="store_true",
        help="Capture authenticated editor control metadata for adapter development",
    )
    parser.add_argument(
        "--preserve-mark-colors",
        action="store_true",
        help="Apply explicit source constant mark colors; unresolved defaults stop for review",
    )
    args = parser.parse_args()
    return author_visual_dashboard(
        dashboard=args.dashboard,
        preserve_mark_colors=args.preserve_mark_colors,
        inspect_format=args.inspect_format,
    )


if __name__ == "__main__":
    main()

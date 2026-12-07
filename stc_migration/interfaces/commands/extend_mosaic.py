"""Apply a Tableau metric delta to the Mosaic model from an existing deployment."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.extend_mosaic import extend_mosaic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--existing", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-extension", type=Path)
    parser.add_argument("--replace", nargs=2, metavar=("OLD_NAME", "SOURCE_CAPTION"))
    parser.add_argument("--commit", action="store_true")
    args = parser.parse_args()
    return extend_mosaic(
        existing=args.existing,
        previous_extension=args.previous_extension,
        source=args.source,
        replace=args.replace,
        output=args.output,
        commit=args.commit,
    )


if __name__ == "__main__":
    main()

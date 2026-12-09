"""Upload a packaged workbook's extract tables to Strategy and check their totals."""

import argparse
from pathlib import Path

from stc_migration.adapters.workers.upload_extract import upload_extract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="The packaged workbook (.twbx)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", help="Dataset name prefix. Default: the workbook's first word")
    parser.add_argument("--table", action="append", help="Only this extract table; repeat")
    parser.add_argument("--group", action="append", help="A text column to compare totals by")
    args = parser.parse_args()
    upload_extract(
        source=args.source,
        output=args.output,
        label=args.label,
        tables=args.table,
        groups=args.group,
    )


if __name__ == "__main__":
    main()

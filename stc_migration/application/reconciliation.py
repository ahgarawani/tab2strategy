"""Business-key CSV reconciliation independent of vendor adapters."""

import csv
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any

from stc_migration.domain.reconciliation import compare_rows, validate_comparison

MOSAIC_TABLEAU_HEADER_ERROR = "Tableau crosstab header differs from profile"
MOSAIC_TABLEAU_SHAPE_ERROR = "Unexpected Tableau crosstab shape"
DASHBOARD_TABLEAU_HEADER_ERROR = "Unexpected Tableau export header"
DASHBOARD_TABLEAU_SHAPE_ERROR = "Unexpected Tableau export shape"


def write_rows(path: Path | str, columns: list[str], rows) -> None:
    """Write rows to a CSV file with the given header."""
    path = Path(path)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)


def _csv_rows(path: Path, keys: list[str]):
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"{path} missing header")
        if not set(keys).issubset(reader.fieldnames):
            raise ValueError(f"{path} missing key columns")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Duplicate CSV column names")
        rows = {}
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed CSV row")
            if any(not row[k].strip() for k in keys):
                raise ValueError("Empty business key")
            key = tuple(row[k] for k in keys)
            if key in rows:
                raise ValueError(f"Duplicate business key {key} in {path}")
            rows[key] = row
        return reader.fieldnames, rows


def compare(source: Path, target: Path, keys: list[str], tolerance=Decimal("0.0001")):
    """Compare two CSV files row by row on the business key columns.

    Numbers match when they differ by at most `tolerance`; other values must be
    identical. Returns the report from domain.reconciliation.compare_rows.
    """
    validate_comparison(keys, tolerance)
    source_columns, source_rows = _csv_rows(source, keys)
    target_columns, target_rows = _csv_rows(target, keys)
    return compare_rows(source_columns, source_rows, target_columns, target_rows, keys, tolerance)


def reconcile_metric_evidence(
    *,
    out_dir: Path | str,
    key: str,
    frame: Any,
    references: list[dict],
    absolute_tolerances: dict[str, Any],
    tableau_exports: dict[str, dict] | None = None,
    root_dir: Path | str | None = None,
    header_error: str = MOSAIC_TABLEAU_HEADER_ERROR,
    shape_error: str = MOSAIC_TABLEAU_SHAPE_ERROR,
) -> tuple[dict[str, dict], dict[str, dict], bool]:
    """Run the three-way comparison for every metric and keep the evidence files.

    For each metric column in `absolute_tolerances`, writes
    <column>_strategy.csv (from `frame`, Strategy's result) and <column>_sql.csv
    (from `references`, the warehouse result) and compares them. If the profile
    has a Tableau export for that column, it is checked against the expected
    header, normalized into <column>_tableau.csv and compared too.

    Returns (SQL reports, Tableau reports, passed), where passed means at least
    one comparison ran and all of them passed.
    """
    out = Path(out_dir)
    root = Path(root_dir) if root_dir is not None else Path.cwd()
    tableau_exports = tableau_exports or {}
    sql_reports = {}
    tableau_reports = {}

    for column, tolerance in absolute_tolerances.items():
        actual = out / f"{column}_strategy.csv"
        expected = out / f"{column}_sql.csv"

        actual_rows = frame[[key, column]].itertuples(index=False, name=None)
        write_rows(actual, [key, column], actual_rows)
        write_rows(expected, [key, column], ((r[key], r[column]) for r in references))
        sql_reports[column] = compare(actual, expected, [key], Decimal(tolerance))

        if column in tableau_exports:
            export = tableau_exports[column]
            source_path = root / export["path"]
            with source_path.open(newline="", encoding="utf-8-sig") as f:
                reader = csv.reader(f, delimiter="\t")
                header = next(reader)
                if header != export["header"]:
                    raise ValueError(header_error)
                values = []
                for row in reader:
                    if not row:
                        continue
                    if len(row) != 2:
                        raise ValueError(shape_error)
                    values.append((row[0], row[1].replace(",", "")))
            normalized = out / f"{column}_tableau.csv"
            write_rows(normalized, [key, column], values)
            tableau_reports[column] = compare(actual, normalized, [key], Decimal(tolerance))
            tableau_reports[column]["export_sha256"] = sha256(source_path.read_bytes()).hexdigest()

    checks = list(sql_reports.values()) + list(tableau_reports.values())
    passed = bool(checks) and all(c["passed"] for c in checks)
    return sql_reports, tableau_reports, passed

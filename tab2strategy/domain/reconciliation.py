"""Compare migration results by business key and absolute numeric tolerance."""

from decimal import Decimal, InvalidOperation


def validate_comparison(keys, tolerance):
    """Refuse comparisons without unique business keys or with a negative or
    infinite tolerance.
    """
    if not keys or any(not k for k in keys) or len(keys) != len(set(keys)):
        raise ValueError("Unique nonempty business keys required")
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError("Tolerance must be finite and nonnegative")


def compare_rows(source_columns, source, target_columns, target, keys, tolerance):
    """Compare two tables, each a dict of business key -> row.

    Reports columns present on one side only, keys missing on either side and
    values that differ. Values that both parse as numbers match within
    `tolerance`; anything else must be equal as text. Returns a summary with
    `passed`, row counts, the first 200 mismatches and the largest numeric
    difference seen.
    """
    errors = []
    maximum_difference = Decimal(0)
    numeric_pairs = 0
    for col in sorted(set(source_columns) ^ set(target_columns)):
        errors.append({"column": col, "issue": "schema_mismatch"})
    if not source and not target:
        errors.append({"issue": "no_data"})
    for k in sorted(set(source) | set(target)):
        if k not in source or k not in target:
            errors.append(
                {
                    "key": k,
                    "issue": ("missing_in_source" if k not in source else "missing_in_target"),
                }
            )
            continue
        for col in source[k]:
            if col in keys:
                continue
            if col not in target[k]:
                errors.append({"key": k, "column": col, "issue": "missing_column"})
                continue
            x, y = (source[k][col] or "").strip(), (target[k][col] or "").strip()
            try:
                dx, dy = Decimal(x), Decimal(y)
                finite = dx.is_finite() and dy.is_finite()
                if finite:
                    numeric_pairs += 1
                    maximum_difference = max(maximum_difference, abs(dx - dy))
                same = finite and abs(dx - dy) <= tolerance
            except InvalidOperation:
                same = x == y
            if not same:
                errors.append(
                    {
                        "key": k,
                        "column": col,
                        "source": x,
                        "target": y,
                        "issue": "value_mismatch",
                    }
                )
    return {
        "passed": not errors,
        "source_rows": len(source),
        "target_rows": len(target),
        "mismatch_count": len(errors),
        "first_mismatches": errors[:200],
        "tolerance_absolute": str(tolerance),
        "maximum_absolute_difference": (str(maximum_difference) if numeric_pairs else None),
    }


def normalize_null_key(frame, references, key, null_label):
    """Explicit profile policy: target blank means NULL only if SQL has no empty key.

    Strategy's serialized form label for a NULL element can be an empty string.
    Never merge genuine SQL empty-string and NULL business keys silently.
    """
    if not null_label or not isinstance(null_label, str):
        raise ValueError("Explicit nonempty NULL label required")
    if any(r[key] == "" for r in references):
        raise ValueError("SQL contains an empty-string key; NULL/empty labels are ambiguous")
    if any(r[key] == null_label for r in references) or frame[key].eq(null_label).any():
        raise ValueError("NULL label collides with a real business key")
    blank = frame[key].isna() | frame[key].eq("")
    if blank.any() and not any(r[key] is None for r in references):
        raise ValueError("Target blank key has no NULL group in SQL reference")
    frame = frame.copy()
    frame.loc[blank, key] = null_label
    references = [{**r, key: null_label if r[key] is None else r[key]} for r in references]
    return frame, references

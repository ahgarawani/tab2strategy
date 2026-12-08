"""Operator translations: a person's Strategy formula for one exact Tableau calculation.

The built-in rules (onboarded_metrics.rule_name) cover a few formula shapes. For a
calculation they do not cover, an operator can record its translation: the Strategy
formula, the PostgreSQL expression that computes the same number, and values read
from Tableau that the PostgreSQL expression must reproduce. The translation is tied
to the calculation's exact text, so any workbook with the same calculation reuses it,
and a different calculation never does.

Translations are shared through git in rules/metric_translations.json. They change
nothing by themselves: ./migrate models uses them, and a model only counts as checked
when Strategy's numbers then match the warehouse group by group.

In both formulas, {column} stands for a warehouse column the Tableau calculation
reads. Nothing else may name a column, a table or a parameter.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re

from stc_migration.adapters.strategy.mosaic_extension import DECIMAL, INTEGER
from stc_migration.domain.formulas import IDENTIFIER, REFERENCE

PATH = Path(__file__).resolve().parents[3] / "rules/metric_translations.json"
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z_0-9]*)\}")
TYPES = {"decimal": DECIMAL, "integer": INTEGER}
SQL_FORBIDDEN = (
    (";", "a semicolon"),
    ("--", "a comment"),
    ("/*", "a comment"),
    ('"', "a quoted name (write {column} instead)"),
    ("%", "a % sign"),
)


def normalized(formula):
    """The calculation text with runs of white space made single, for matching."""
    return " ".join((formula or "").split())


def key(formula):
    return sha256(normalized(formula).encode()).hexdigest()


def load(path=None):
    """Saved translations by formula key. A missing file means none."""
    path = Path(path or PATH)
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise ValueError(f"{path}: unknown schema_version")
    return {t["formula_sha256"]: t for t in data.get("translations", [])}


def save(translations, path=None):
    path = Path(path or PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    items = sorted(translations.values(), key=lambda t: t["id"])
    text = json.dumps({"schema_version": 1, "translations": items}, indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")


def find(formula, path=None):
    return load(path).get(key(formula))


def columns_of(field, workbook):
    """The warehouse columns a calculation reads, with their Tableau types."""
    if "[Parameters]." in field.formula:
        raise ValueError(
            "it uses a Tableau parameter. Operator translations cannot handle parameters "
            "yet (docs/roadmap.md)."
        )
    physical = {
        f.source_name.strip("[]"): f
        for f in workbook.fields
        if f.datasource_id == field.datasource_id and not f.formula
    }
    calculated = {
        f.source_name.strip("[]")
        for f in workbook.fields
        if f.datasource_id == field.datasource_id and f.formula
    }
    columns = {}
    for name in REFERENCE.findall(field.formula):
        if name in calculated:
            raise ValueError(
                f"it reads another calculation, [{name}]. Translate that one into its "
                "columns, or ask for it to be supported (docs/roadmap.md)."
            )
        if name not in physical or not IDENTIFIER.fullmatch(name):
            raise ValueError(f"[{name}] is not a plain warehouse column of this table.")
        columns[name] = physical[name].datatype
    if not columns:
        raise ValueError("it reads no warehouse column.")
    return columns


def check_text(strategy, sql, columns):
    """Refuse text that could do more than compute one number from these columns."""
    problems = []
    for label, text in (("Strategy formula", strategy), ("SQL", sql)):
        if not text or not text.strip():
            problems.append(f"The {label} is empty.")
            continue
        if len(text) > 2000 or "\n" in text or "\r" in text:
            problems.append(f"The {label} must be one line, at most 2000 characters.")
        unknown = sorted(set(PLACEHOLDER.findall(text)) - set(columns))
        if unknown:
            problems.append(
                f"The {label} names {', '.join('{' + u + '}' for u in unknown)}; the "
                f"calculation reads only {', '.join('{' + c + '}' for c in columns)}."
            )
        if "{" in PLACEHOLDER.sub("", text) or "}" in PLACEHOLDER.sub("", text):
            problems.append(f"The {label} has a brace that is not a {{column}}.")
    if strategy and ";" in strategy:
        problems.append("The Strategy formula has a semicolon.")
    for mark, what in SQL_FORBIDDEN:
        if sql and mark in sql:
            problems.append(f"The SQL has {what}.")
    if sql and re.search(r"\b(select|insert|update|delete|drop|alter|create)\b", sql, re.I):
        problems.append("The SQL must be one expression over the table, not a query.")
    return problems


def render(translation, attributes):
    """The Strategy formula and reference SQL for a model with these attributes."""
    for column, datatype in translation["columns"].items():
        attribute = attributes.get(column)
        if not attribute or attribute["name"] != "src_" + column:
            raise ValueError(f"No verified physical field for {column}")
        if attribute["datatype"] != datatype:
            raise ValueError(
                f"Operator translation {translation['id']} expects {column} as {datatype}, "
                f"the model has {attribute['datatype']}"
            )
    formula = PLACEHOLDER.sub(lambda m: f"[src_{m[1]}]@ID", translation["strategy"])
    reference = PLACEHOLDER.sub(lambda m: f'"{m[1]}"', translation["sql"])
    return formula, reference, TYPES[translation["type"]], ()


def reference_sql(sql):
    return PLACEHOLDER.sub(lambda m: f'"{m[1]}"', sql)


def parse_example(text, columns):
    """ "priority=P1&team=Network:12.5" → ({"priority": "P1", ...}, "12.5")."""
    where_text, sep, expected = text.rpartition(":")
    if not sep:
        raise ValueError(f"Example {text!r}: write COLUMN=VALUE&COLUMN=VALUE:NUMBER, or :NUMBER.")
    try:
        Decimal(expected.strip().replace(",", ""))
    except InvalidOperation:
        raise ValueError(f"Example {text!r}: {expected!r} is not a number.") from None
    where = {}
    for part in filter(None, where_text.split("&")):
        column, eq, value = part.partition("=")
        column = column.strip()
        if not eq or column not in columns:
            raise ValueError(
                f"Example {text!r}: {column!r} is not a column of this table "
                f"({', '.join(sorted(columns))})."
            )
        where[column] = value.strip()
    return {"where": where, "tableau": expected.strip().replace(",", "")}


def matches(actual, expected):
    """Whether the warehouse value shows as the number Tableau showed, at its precision."""
    if actual is None:
        return False
    shown = Decimal(expected)
    places = max(0, -shown.as_tuple().exponent)
    return abs(Decimal(str(actual)) - shown) <= Decimal(5) / Decimal(10) ** (places + 1)


def check_examples(evaluate, table, sql, examples):
    """Compute each example in the warehouse. evaluate(query, params) returns one value."""
    from psycopg import sql as pgsql

    schema, _, name = table.partition(".")
    results = []
    for example in examples:
        conditions = [
            pgsql.SQL("CAST({} AS text) = %s").format(pgsql.Identifier(column))
            for column in example["where"]
        ]
        query = pgsql.SQL("SELECT {} FROM {}").format(
            pgsql.SQL(reference_sql(sql)), pgsql.Identifier(schema, name)
        )
        if conditions:
            query += pgsql.SQL(" WHERE ") + pgsql.SQL(" AND ").join(conditions)
        value = evaluate(query, list(example["where"].values()))
        results.append(
            {
                **example,
                "warehouse": None if value is None else str(value),
                "passed": matches(value, example["tableau"]),
            }
        )
    return results


def entry(
    field, workbook_name, columns, strategy, sql, datatype, results, reviewed_by, reason, ids
):
    base = re.sub(r"[^a-z0-9]+", "_", field.caption.casefold()).strip("_")[:40] or "metric"
    identifier, n = base, 2
    while identifier in ids:
        identifier, n = f"{base}_{n}", n + 1
    return {
        "id": identifier,
        "name": field.caption,
        "tableau_formula": normalized(field.formula),
        "formula_sha256": key(field.formula),
        "columns": columns,
        "strategy": strategy.strip(),
        "sql": sql.strip(),
        "type": datatype,
        "examples": [{k: r[k] for k in ("where", "tableau", "warehouse")} for r in results],
        "reviewed_by": reviewed_by.strip(),
        "reason": reason.strip(),
        "added": date.today().isoformat(),
        "first_workbook": workbook_name,
    }

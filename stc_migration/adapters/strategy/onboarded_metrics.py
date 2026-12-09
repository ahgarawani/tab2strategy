"""Plan and reconcile additive metrics for an explicitly onboarded table."""

from decimal import Decimal
from hashlib import sha256
import json
import re
import xml.etree.ElementTree as ET

from stc_migration.domain.workbook import normalize
from stc_migration.adapters.strategy.mosaic_extension import (
    DECIMAL,
    DISTINCT,
    INTEGER,
    apply_extension,
)
from stc_migration.adapters.evidence.run_store import locked, read, write
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.query import query_model
from stc_migration.adapters.tableau.workbook_xml import _xml_content, parse_workbook

NAME = r"[A-Za-z_][A-Za-z_0-9]*"
AGG = rf"(SUM|AVG|COUNT)\(\[({NAME})\]\)"
PAIR = re.compile(rf"{AGG}\s*([/-])\s*{AGG}", re.I)
SCALE = re.compile(rf"{AGG}\s*/\s*([1-9][0-9]*(?:\.[0-9]+)?)", re.I)
CONDITIONAL = re.compile(
    rf"""(AVG|SUM)\(\s*IF\s+\[({NAME})\]\s*=\s*(['"])([A-Za-z0-9 _-]+)\3\s+THEN\s+1\s+ELSE\s+0\s+END\s*\)""",
    re.I,
)


# Tableau's own aggregations of a column, as a sheet names them ([sum:qty:qk]): the
# Tableau function they mean, and the label Tableau shows for them.
IMPLICIT = {
    "sum": ("SUM", "SUM"),
    "avg": ("AVG", "AVG"),
    "cnt": ("COUNT", "CNT"),
    "ctd": ("COUNTD", "CNTD"),
}
SHEET_AGGREGATE = re.compile(r"\[([^\[\]]+)\]\.\[(sum|avg|cnt|ctd|min|max):([^:\[\]]+):qk\]")


def implicit_metric_id(field_id, derivation):
    """The source ID of a column aggregated on a sheet without a calculation."""
    return f"{field_id}:{derivation}"


def sheet_aggregates(workbook, datasource_id):
    """Columns the datasource's sheets aggregate directly, once each, in sheet order:
    [(field, derivation)]. These are metrics too: Tableau computes SUM(Qty Ordered)
    when a sheet shows the Qty Ordered column, with no calculated field."""
    by_name = {
        f.source_name.strip("[]"): f
        for f in workbook.fields
        if f.datasource_id == datasource_id and not f.formula
    }
    found = {}
    for sheet in workbook.worksheets:
        texts = [sheet.get("rows_expression") or "", sheet.get("columns_expression") or ""]
        texts += [e.get("column") or "" for e in sheet.get("encodings", ())]
        for text in texts:
            for source, derivation, column in SHEET_AGGREGATE.findall(text):
                if source == datasource_id and column in by_name:
                    found.setdefault((column, derivation), by_name[column])
    return [(field, derivation) for (_, derivation), field in found.items()]


def rule_name(formula):
    """The rule lower() applies to a Tableau formula, or None when no rule fits.

    Listed for people in stc_migration/interfaces/supported.py.
    """
    pair = PAIR.fullmatch(formula)
    if pair and pair[1].upper() == pair[4].upper() == "SUM":
        return "sum_ratio" if pair[3] == "/" else "sum_difference"
    scale = SCALE.fullmatch(formula)
    if scale and scale[1].upper() == "SUM":
        return "sum_scaled"
    if DISTINCT.fullmatch(formula):
        return "count_distinct"
    if CONDITIONAL.fullmatch(formula):
        return "conditional_rows"
    simple = re.fullmatch(AGG, formula, re.I)
    if simple:
        return "count" if simple[1].upper() == "COUNT" else "sum_average"
    return None


def lower(formula, attributes):
    """Return the Strategy expression and its independent PostgreSQL reference."""

    def target(column):
        field = attributes.get(column)
        if not field or field["name"] != "src_" + column:
            raise ValueError(f"No verified physical field for {column}")
        return f"[{field['name']}]@ID", field["datatype"]

    def aggregate(operator, column):
        operator = operator.upper()
        field, dtype = target(column)
        if operator in ("SUM", "AVG"):
            if dtype not in ("integer", "real", "decimal"):
                raise ValueError(f"{operator} requires a physical numeric field")
            return f"{operator.title()}({field})", f'{operator}("{column}"::numeric)', DECIMAL
        if dtype not in ("integer", "string", "date", "datetime"):
            raise ValueError(f"COUNT input type requires qualification: {dtype}")
        return f"NullToZero(Count<Distinct=False>({field}))", f'COUNT("{column}")', INTEGER

    rule = rule_name(formula)
    if rule in ("sum_ratio", "sum_difference"):
        pair = PAIR.fullmatch(formula)
        left, left_sql, _ = aggregate(pair[1], pair[2])
        right, right_sql, _ = aggregate(pair[4], pair[5])
        if pair[3] == "/":
            return f"{left} / {right}", f"{left_sql} / NULLIF({right_sql}, 0)", DECIMAL, ()
        return f"{left} - {right}", f"{left_sql} - {right_sql}", DECIMAL, ()
    if rule == "sum_scaled":
        scale = SCALE.fullmatch(formula)
        expr, reference, _ = aggregate(scale[1], scale[2])
        return f"{expr} / {scale[3]}", f"{reference} / {scale[3]}", DECIMAL, ()
    if rule == "count_distinct":
        distinct = DISTINCT.fullmatch(formula)
        field, dtype = target(distinct[1])
        if dtype not in ("string", "integer"):
            raise ValueError(f"COUNTD input type requires qualification: {dtype}")
        return (
            f"NullToZero(Count<Distinct=True>({field}))",
            f'COUNT(DISTINCT "{distinct[1]}")',
            INTEGER,
            (),
        )
    if rule == "conditional_rows":
        op, column, _, value = CONDITIONAL.fullmatch(formula).groups()
        field, dtype = target(column)
        if dtype != "string":
            raise ValueError("Conditional metric requires a physical text field")
        op = op.upper()
        return (
            f'{op.title()}(Case({field} = "{value}", 1, 0))',
            f'{op}(CASE WHEN "{column}" = %s THEN 1.0 ELSE 0.0 END)',
            DECIMAL,
            (value,),
        )
    if rule in ("count", "sum_average"):
        return (*aggregate(*re.fullmatch(AGG, formula, re.I).groups()), ())
    from stc_migration.adapters.strategy import operator_translations

    translation = operator_translations.find(formula)
    if translation:
        return operator_translations.render(translation, attributes)
    raise ValueError("No supported expression rule for this formula")


def plan_metrics(source, base_plan, base_state, groups):
    workbook = normalize(parse_workbook(source))
    if (
        base_plan.get("adapter_revision") != "explicit-postgres-onboarding-v1"
        or not base_state.get("physical_binding_verified")
        or not base_state.get("published")
        or base_state["metrics"]
        or workbook.source_sha256 != base_plan["source_sha256"]
    ):
        raise ValueError(
            "Require a published table-only onboarding journal for this workbook revision"
        )
    table = base_plan["namespace"] + "." + base_plan["table"]
    sources = [s for s in workbook.sources if s.table == table]
    if len(sources) != 1:
        raise ValueError("The onboarded table does not resolve to a unique workbook datasource")
    datasource = sources[0]
    root = ET.fromstring(_xml_content(source))
    node = next(
        d for d in root.findall("./datasources/datasource") if d.get("name") == datasource.id
    )
    if (
        datasource.connection.get("class") != "postgres"
        or datasource.joins
        or datasource.custom_sql
        or node.findall(".//filter")
    ):
        raise ValueError("Datasource joins, filters or custom SQL require separate validation")
    attrs = {a["column"]: a for a in base_state["attributes"]}
    if (
        len(groups) < 2
        or len(groups) != len(set(groups))
        or any(
            group not in attrs or attrs[group]["datatype"] not in ("string", "date")
            for group in groups
        )
    ):
        raise ValueError(
            "Reconciliation requires at least two distinct bound text or date dimensions"
        )
    metrics, exceptions = [], []
    for field in workbook.fields:
        if field.datasource_id != datasource.id or not field.formula:
            continue
        identity = {"name": field.caption, "source_id": field.id, "source_formula": field.formula}
        if field.role == "dimension":
            exceptions.append(
                {
                    **identity,
                    "reason": "A calculated dimension, not a metric; models do not add "
                    "calculated attributes yet",
                    "dimension": True,
                }
            )
            continue
        try:
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _()-]{0,127}", field.caption):
                raise ValueError("Metric caption needs a reviewed target name")
            formula, reference, datatype, params = lower(field.formula.strip(), attrs)
        except ValueError as exc:
            exceptions.append({**identity, "reason": str(exc)})
            continue
        metrics.append(
            {
                **identity,
                "formula": formula,
                "reference_sql": reference,
                "reference_params": params,
                "target_data_type": datatype,
                "action": "add",
                "id": None,
            }
        )
    for field, derivation in sheet_aggregates(workbook, datasource.id):
        identity = {
            "name": f"{IMPLICIT.get(derivation, (derivation.upper(),) * 2)[1]}({field.caption})",
            "source_id": implicit_metric_id(field.id, derivation),
            "source_formula": f"{IMPLICIT.get(derivation, (derivation.upper(),))[0]}"
            f"({field.source_name})",
            "implicit": True,
        }
        try:
            if derivation not in IMPLICIT:
                raise ValueError(f"No rule for Tableau's {derivation.upper()} of a column yet")
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _()-]{0,127}", identity["name"]):
                raise ValueError("Metric caption needs a reviewed target name")
            formula, reference, datatype, params = lower(identity["source_formula"], attrs)
        except ValueError as exc:
            exceptions.append({**identity, "reason": str(exc)})
            continue
        metrics.append(
            {
                **identity,
                "formula": formula,
                "reference_sql": reference,
                "reference_params": params,
                "target_data_type": datatype,
                "action": "add",
                "id": None,
            }
        )
    if not metrics:
        error = ValueError(
            "None of the table's calculations has a supported rule or translation yet"
        )
        error.exceptions = exceptions
        raise error
    if len(metrics) != len({m["name"].casefold() for m in metrics}):
        raise ValueError("Require unique supported metric names")
    plan = {
        **base_plan,
        "adapter_revision": "onboarded-metrics-v1",
        "model_id": base_state["model_id"],
        "base_plan_sha256": base_plan["plan_sha256"],
        "attributes": list(attrs.values()),
        "metrics": metrics,
        "exceptions": exceptions,
        "validation_groups": groups,
    }
    plan["plan_sha256"] = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return plan


def equivalent(target, source, exact):
    import pandas as pd

    if pd.isna(target):
        return source is None
    if source is None:
        return False
    a, b = Decimal(str(target)), Decimal(str(source))
    return a == b if exact else abs(a - b) <= max(Decimal("1e-8"), abs(b) * Decimal("1e-10"))


def compare_group(warehouse, plan, group, frame):
    from psycopg import sql

    expressions = [sql.SQL(metric["reference_sql"]) for metric in plan["metrics"]]
    key = sql.Identifier(group)
    table = sql.Identifier(plan["namespace"], plan["table"])
    rows = warehouse.execute(
        sql.SQL("SELECT {}, {} FROM {} GROUP BY {}").format(
            key, sql.SQL(", ").join(expressions), table, key
        ),
        [value for metric in plan["metrics"] for value in metric["reference_params"]],
    ).fetchall()
    expected = {row[0]: row[1:] for row in rows}
    if any(key is None or key == "" for key in expected):
        raise ValueError("NULL and empty group keys require an explicit normalization policy")
    if next(attr["datatype"] for attr in plan["attributes"] if attr["column"] == group) == "date":
        import pandas as pd

        dates = pd.to_datetime(frame[group], errors="raise", format="mixed")
        if dates.isna().any() or not dates.eq(dates.dt.normalize()).all():
            raise ValueError("Strategy returned a non-date member in a date group")
        frame = frame.assign(**{group: dates.dt.date})
    if frame[group].duplicated().any() or set(expected) != set(frame[group]):
        raise ValueError("Strategy and PostgreSQL group keys differ")
    indexed = frame.set_index(group)
    return {
        metric["name"]: {
            "groups": len(rows),
            "mismatches": [
                key
                for key, values in expected.items()
                if not equivalent(
                    indexed.at[key, metric["name"]],
                    values[index],
                    metric["target_data_type"] == INTEGER,
                )
            ],
        }
        for index, metric in enumerate(plan["metrics"])
    }


def migrate_metrics(conn, warehouse, source, base_dir, groups, output):
    base_plan = read(base_dir / "plan.json")
    base_state = read(base_dir / "deployment.json")
    plan = plan_metrics(source, base_plan, base_state, groups)
    with locked(output):
        if not (output / "deployment.json").exists():
            resource = f"/api/model/dataModels/{plan['model_id']}/metrics"
            actual = require(conn.get(endpoint=resource), {200}).json()
            if actual.get("total") != 0:
                raise ValueError(
                    "Model already contains calculated metrics without this revision journal"
                )
        worker = apply_extension(conn, plan, base_dir, base_plan, base_state, output)
        worker.publish()
        checks, errors = {}, {}
        for group in groups:
            try:
                frame = query_model(conn, worker.state, group, output / group)
                checks[group] = compare_group(warehouse, plan, group, frame)
            except (ValueError, TimeoutError, RuntimeError) as exc:
                errors[group] = str(exc)
        passed = not errors and all(
            not result["mismatches"] for group in checks.values() for result in group.values()
        )
        report = {
            "source_sha256": plan["source_sha256"],
            "table": plan["namespace"] + "." + plan["table"],
            "model_id": plan["model_id"],
            "plan_sha256": plan["plan_sha256"],
            "passed": passed,
            "checks": checks,
            "errors": errors,
            "exceptions": plan["exceptions"],
        }
        write(output / "reconciliation.json", report)
        worker.state["reconciliation_passed"] = passed
        worker.state["query_verified"] = passed
        worker.checkpoint()
        return report

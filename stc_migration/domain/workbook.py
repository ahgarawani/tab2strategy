"""Workbook semantics and supported Tableau calculation conversions."""

from dataclasses import dataclass
from hashlib import sha256
import json

from stc_migration.domain.formulas import (
    IDENTIFIER,
    REFERENCE,
    AGGREGATE,
    CONDITIONAL_RATIO,
    NUMERIC,
)


@dataclass(frozen=True)
class Field:
    """One Tableau field: a physical column or a calculation.

    `id` is stable across runs (see `stable_id`). `formula` is None for physical
    columns. `dependency_ids` are the fields the formula refers to;
    `unresolved_references` are names it uses that the datasource does not have.
    """

    id: str
    datasource_id: str
    source_name: str
    caption: str
    datatype: str
    role: str
    formula: str | None
    dependency_ids: tuple[str, ...]
    unresolved_references: tuple[str, ...]
    default_format: str | None = None
    semantic_role: str | None = None
    hidden: bool = False


@dataclass(frozen=True)
class Source:
    """One Tableau datasource: its physical table ("schema.table", or None when it
    is not a single table), connection class and database, and whether it uses
    joins or custom SQL.
    """

    id: str
    name: str
    table: str | None
    connection: dict
    joins: int
    custom_sql: bool


@dataclass(frozen=True)
class Workbook:
    """The intermediate representation (IR) of a workbook: everything later steps
    need, extracted once and free of XML details.
    """

    ir_version: str
    source_sha256: str
    source_key: str
    sources: tuple[Source, ...]
    fields: tuple[Field, ...]
    worksheets: tuple[dict, ...]
    dashboards: tuple[dict, ...]
    source_risks: tuple[dict, ...]
    parameters: tuple[dict, ...]


def stable_id(workbook_key, kind, source_id, name):
    """Make an ID for a workbook object that stays the same across extractions.

    It hashes the workbook, kind, datasource and name, so two fields with the
    same caption in different datasources get different IDs.
    """
    value = json.dumps([workbook_key, kind, source_id, name], ensure_ascii=False)
    return kind + ":" + sha256(value.encode()).hexdigest()[:24]


def normalize(inventory):
    """Turn the raw extraction from adapters/tableau/workbook_xml.py into a
    Workbook, giving every field a stable ID and resolving which fields each
    formula refers to.
    """
    key = inventory["workbook_key"]
    fields = inventory["fields"]
    scoped = {
        (f["datasource"], f["source_name"].strip("[]")): stable_id(
            key, "field", f["datasource"], f["source_name"]
        )
        for f in fields
    }
    if len(scoped) != len(fields):
        raise ValueError("Duplicate scoped field identifiers")
    normalized = []
    for f in fields:
        references = sorted(set(REFERENCE.findall(f["formula"] or "")))
        dependencies = tuple(
            scoped[(f["datasource"], r)] for r in references if (f["datasource"], r) in scoped
        )
        unresolved = tuple(r for r in references if (f["datasource"], r) not in scoped)
        normalized.append(
            Field(
                scoped[(f["datasource"], f["source_name"].strip("[]"))],
                f["datasource"],
                f["source_name"],
                f["caption"],
                f["datatype"],
                f["role"],
                f["formula"],
                dependencies,
                unresolved,
                f.get("default_format"),
                f.get("semantic_role"),
                f.get("hidden", False),
            )
        )
    return Workbook(
        "1.1",
        inventory["workbook_sha256"],
        key,
        tuple(
            Source(d["id"], d["name"], d["table"], d["connection"], d["joins"], d["custom_sql"])
            for d in inventory["datasources"]
        ),
        tuple(normalized),
        tuple(inventory["worksheets"]),
        tuple(inventory["dashboards"]),
        tuple(inventory["risk_flags"]),
        tuple(inventory["parameters"]),
    )


def sql_identifier(name):
    """Quote a column or table name for SQL, refusing anything that is not a plain
    letters/digits/underscore name.
    """
    if not IDENTIFIER.fullmatch(name):
        raise ValueError("Nonportable physical identifier")
    return '"' + name + '"'


def compile_workbook(workbook: Workbook, target_source: str, validate_candidate):
    """Decide, for each calculated field, whether it can be converted and how.

    Conversion requires a single direct PostgreSQL schema.table source without
    joins or custom SQL. Two rules exist today:
    direct_aggregate_v1: COUNT/SUM/AVG/MIN/MAX of a physical column
        (SUM, AVG, MIN and MAX only on numeric columns).
    conditional_count_ratio_v1: SUM(IF [col] = "value" THEN 1 ELSE 0 END)
        / COUNT([key]).
    Anything else, or a calculation built on other calculations, is left for
    review with a reason. Nothing is guessed.

    Returns (model, mappings, report): an Ossie semantic model with the
    converted metrics (None if nothing converted), one mapping per calculated
    field with its status and reason, and a summary report.
    `validate_candidate` checks the model against the pinned Ossie schema.
    """
    sql_identifier(target_source)
    sources = {s.id: s for s in workbook.sources}
    fields = {f.id: f for f in workbook.fields}
    names = {(f.datasource_id, f.source_name.strip("[]")): f for f in workbook.fields}
    mappings = []
    candidates = []
    for f in workbook.fields:
        if not f.formula:
            continue
        status = "manual_review"
        reason = "Expression has no supported conversion rule"
        expression = None
        rule = None
        source = sources[f.datasource_id]
        table_parts = (source.table or "").split(".")
        safe_source = (
            len(workbook.sources) == 1
            and source.connection.get("class") == "postgres"
            and not source.joins
            and not source.custom_sql
            and len(table_parts) == 2
            and all(IDENTIFIER.fullmatch(p) for p in table_parts)
        )

        def physical(ref):
            field = names.get((f.datasource_id, ref))
            if not field or field.formula or not IDENTIFIER.fullmatch(ref):
                return None
            return field

        if not safe_source:
            reason = "Requires one direct PostgreSQL schema.table source; source modeling is not converted"
        elif f.unresolved_references:
            reason = "Unresolved source references"
        elif any(fields[d].formula for d in f.dependency_ids):
            status = "blocked_dependency"
            reason = "Calculated dependencies require explicit row/aggregate translation rules"
        else:
            aggregate = AGGREGATE.fullmatch(f.formula.strip())
            ratio = CONDITIONAL_RATIO.fullmatch(f.formula.strip())
            if aggregate:
                op, ref = aggregate.groups()
                op = op.upper()
                base = physical(ref)
                if base and (op == "COUNT" or base.datatype in NUMERIC):
                    expression = f"{op}({sql_identifier(ref)})"
                    rule = "direct_aggregate_v1"
                else:
                    reason = "Aggregate requires a verified physical field and compatible datatype"
            elif ratio:
                category, literal, key = ratio.groups()
                if physical(category) and physical(key):
                    literal = literal.replace("'", "''")
                    expression = (
                        f"1.0 * SUM(CASE WHEN {sql_identifier(category)} = '{literal}' THEN 1 ELSE 0 END) / "
                        f"NULLIF(COUNT({sql_identifier(key)}), 0)"
                    )
                    rule = "conditional_count_ratio_v1"
            if expression:
                status = "candidate"
                reason = "Rule translated; vendor import and equivalence remain unverified"
        target_name = "metric_" + f.id.split(":")[1]
        mappings.append(
            {
                "source_id": f.id,
                "source_datasource_id": f.datasource_id,
                "source_name": f.source_name,
                "caption": f.caption,
                "status": status,
                "reason": reason,
                "rule": rule,
                "dependency_ids": list(f.dependency_ids),
                "target_candidate_name": target_name if expression else None,
                "target_platform_id": None,
            }
        )
        if expression:
            candidates.append(
                {
                    "name": target_name,
                    "description": f.caption + "; " + f.id,
                    "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": expression}]},
                }
            )
    model = None
    if candidates:
        s = workbook.sources[0]
        physical_fields = [
            f
            for f in workbook.fields
            if not f.formula and IDENTIFIER.fullmatch(f.source_name.strip("[]"))
        ]
        schema_fields = []
        for f in physical_fields:
            name = f.source_name.strip("[]")
            field = {
                "name": name,
                "expression": {
                    "dialects": [{"dialect": "ANSI_SQL", "expression": sql_identifier(name)}]
                },
            }
            if f.role == "dimension" or f.datatype not in NUMERIC:
                field["dimension"] = {"is_time": f.datatype in {"date", "datetime"}}
            schema_fields.append(field)
        # Dataset-scoped metrics use unqualified physical field names.
        model = {
            "version": "0.3.0.dev0",
            "name": "candidate_" + workbook.source_sha256[:16],
            "description": "Source-derived semantic subset; no persistent Strategy objects created.",
            "datasets": [
                {
                    "name": "source_data",
                    "source": target_source + "." + s.table,
                    "fields": schema_fields,
                    "metrics": candidates,
                }
            ],
        }
        validate_candidate(model)
    # Visual conversion and context are explicitly outside this compiler subset.
    operations = [
        {
            "kind": "worksheet",
            "source_name": s["name"],
            "status": "unsupported",
            "reason": "Visual authoring adapter not implemented; filters/grain/interactions need separate validation",
        }
        for s in workbook.worksheets
    ]
    operations += [
        {
            "kind": "dashboard",
            "source_name": s["name"],
            "status": "unsupported",
            "reason": "Persistent dashboard creation interface not verified",
        }
        for s in workbook.dashboards
    ]
    operations += [
        {
            "kind": "parameter",
            "source_name": s["name"],
            "status": "unsupported",
            "reason": "Parameter conversion not implemented",
        }
        for s in workbook.parameters
    ]
    counts = {
        status: sum(m["status"] == status for m in mappings)
        for status in ["candidate", "manual_review", "blocked_dependency"]
    }
    report = {
        "ir_version": workbook.ir_version,
        "source_sha256": workbook.source_sha256,
        "runtime": "deterministic Python; no AI or desktop automation",
        "scope": "Semantic candidates only; not an end-to-end migrated workbook",
        "calculated_fields": len(mappings),
        "calculation_status_counts": counts,
        "schema_validation": "passed_pinned_upstream_schema" if model else "no_candidate",
        "mosaic_import": "not_verified",
        "deployment": "not_executed_offline",
        "source_risks": list(workbook.source_risks),
        "operations": operations,
    }
    return model, mappings, report

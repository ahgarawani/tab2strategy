"""Creates UNVERIFIED Ossie semantic candidates from the standalone warehouse views.

No credentials and no fake claim of publishing to Strategy. Validate import through
Strategy's real Mosaic Studio source-mapping dialog.
"""

from importlib.resources import files
from pathlib import Path
import json
from jsonschema import Draft202012Validator
import yaml

VIEW_FIELDS = {
    "finance_collections": (
        "finance_vs_target",
        "Finance Collections",
        ["period", "region", "segment"],
        ["invoices", "billed", "collected", "written_off", "target_amount"],
        [
            ("Total Billed", "SUM(billed)"),
            ("Total Collected", "SUM(collected)"),
            ("Collection Rate", "SUM(collected) / NULLIF(SUM(billed), 0)"),
        ],
    ),
    "itops_bau": (
        "it_monthly",
        "IT Service Delivery",
        ["period", "team", "priority"],
        ["opened_count", "resolved_count", "open_count"],
        [
            ("Opened Tickets", "SUM(opened_count)"),
            ("Resolved Tickets", "SUM(resolved_count)"),
            ("Closure Rate", "SUM(resolved_count) / NULLIF(SUM(opened_count), 0)"),
        ],
    ),
    "network_qos": (
        "network_daily",
        "Network Availability",
        ["occurred_on", "region"],
        ["incidents", "total_minutes_down", "subscribers_impacted", "critical_incidents"],
        [
            ("Incidents", "SUM(incidents)"),
            ("Downtime Minutes", "SUM(total_minutes_down)"),
            ("Critical Fraction", "SUM(critical_incidents) / NULLIF(SUM(incidents), 0)"),
        ],
    ),
}


def candidate(model_id):
    if model_id not in VIEW_FIELDS:
        raise ValueError("Unknown model")
    table, caption, dims, measures, metrics = VIEW_FIELDS[model_id]
    field = []
    for dim in dims:
        f = {
            "name": dim,
            "description": f"Grouping attribute: {dim}",
            "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": dim}]},
            "dimension": {"is_time": dim in ("period", "occurred_on")},
        }
        field.append(f)
    for measure in measures:
        field.append(
            {
                "name": measure,
                "description": f"Pre-aggregated view field: {measure}",
                "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": measure}]},
            }
        )
    yaml_obj = {
        "version": "0.3.0.dev0",
        "name": "stc_poc_" + model_id,
        "description": "CANDIDATE for human-reviewed Mosaic Studio import. Not live-tested.",
        "datasets": [
            {
                "name": table,
                "source": f"PG_STC_POC.mart.{table}",
                "description": "Map PG_STC_POC to an existing PostgreSQL data source in Mosaic Studio.",
                "fields": field,
            }
        ],
        "relationships": [],
        "metrics": [
            {
                "name": name,
                "description": "Verify aggregation grain and import semantics",
                "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": expr}]},
            }
            for name, expr in metrics
        ],
    }
    validate_candidate(yaml_obj)
    return yaml.safe_dump(yaml_obj, sort_keys=False, allow_unicode=True)


def validate_candidate(document):
    """Validate pinned upstream structure; does not assert Mosaic compatibility."""
    schema_path = files("stc_migration").joinpath("resources", "ossie", "ossie-schema.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(document)


def build_all(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for model in VIEW_FIELDS:
        (out / f"{model}_candidate_ossie.yaml").write_text(candidate(model), encoding="utf-8")

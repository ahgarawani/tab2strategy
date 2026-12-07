"""Prepare database reference exports for the native-authoring teaching scenario."""

import csv
from hashlib import sha256
import json
from pathlib import Path

# Fixed SQL allowlist: catalog metadata cannot inject executable SQL.
QUERIES = {
    "sales": "SELECT period,revenue FROM mart.learning_sales_revenue ORDER BY period",
    "collections": "SELECT period,revenue FROM mart.learning_collections_revenue ORDER BY period",
    "comparison": "SELECT * FROM mart.learning_metric_comparison ORDER BY period",
}


def prepare(connection, output: Path, config: Path):
    output.mkdir(parents=True, exist_ok=True)
    metrics = json.loads(config.read_text(encoding="utf-8"))
    manifest = {
        "scope": "PostgreSQL references only; no vendor execution",
        "native_workbook_status": "awaiting_authoring",
        "strategy_status": "not_verified",
        "artifacts": {},
    }
    with connection.transaction():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            for name, query in QUERIES.items():
                cursor.execute(query)
                columns = [c.name for c in cursor.description]
                rows = cursor.fetchall()
                path = output / f"{name}_reference.csv"
                with path.open("w", encoding="utf-8", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\n")
                    writer.writerow(columns)
                    writer.writerows(rows)
                manifest["artifacts"][path.name] = {
                    "rows": len(rows),
                    "sha256": sha256(path.read_bytes()).hexdigest(),
                }
    formulas = []
    for metric in metrics["metrics"]:
        formulas.append(
            f"{metric['department']} | {metric['source_table']}\n"
            f"Calculated field name: Revenue\n{metric['tableau_formula']}\n"
        )
    (output / "tableau_formulas.txt").write_text("\n".join(formulas), encoding="utf-8")
    (output / "metric_contracts.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest

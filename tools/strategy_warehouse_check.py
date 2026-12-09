"""Require an explicit cloud-reachable datasource; never substitute a sample model."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tab2strategy.adapters.strategy.binding import check_binding
from tab2strategy.adapters.strategy.settings import worker_settings as load_settings
from tab2strategy.adapters.strategy.sdk import connect as connection


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--path", type=Path, required=True)
    p.add_argument(
        "--preview",
        action="store_true",
        help="Execute cloud table preview/count and compare count with local PostgreSQL",
    )
    args = p.parse_args()
    settings = load_settings()
    datasource = settings.get("STRATEGY_WAREHOUSE_DATASOURCE_ID", "")
    out = ROOT / "outputs/strategy_discovery/warehouse_binding.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not datasource:
        result = {
            "passed": False,
            "status": "blocked_missing_source_binding",
            "reason": "Set STRATEGY_WAREHOUSE_DATASOURCE_ID after configuring an SDS or hosted PostgreSQL connection to the same warehouse",
            "source_workbook": args.path.name,
            "target_writes": False,
        }
    else:
        conn = connection(settings)
        try:
            result = check_binding(conn, args.path, datasource, include_preview=args.preview)
            if result["passed"] and args.preview:
                import psycopg
                from psycopg import sql

                with psycopg.connect(
                    host="127.0.0.1",
                    port=settings.get("PGHOST_PORT", "54329"),
                    dbname=settings.get("PGDATABASE", "tab2strategy"),
                    user="poc_migration_ro",
                    password=settings["POC_READER_PASSWORD"],
                ) as pg:
                    with pg.cursor() as cur:
                        cur.execute("SET TRANSACTION READ ONLY")
                        cur.execute(
                            sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                                sql.Identifier(result["namespace"]), sql.Identifier(result["table"])
                            )
                        )
                        local_count = cur.fetchone()[0]
                matches = local_count == result["strategy_preview"]["total_rows"]
                result["row_count_reconciliation"] = {
                    "local_sql_count": local_count,
                    "passed": matches,
                }
                result["passed"] = matches
        except Exception as exc:
            result = {
                "passed": False,
                "status": "source_binding_check_failed",
                "error_type": type(exc).__name__,
                "datasource_id": datasource,
                "target_writes": False,
            }
            out.write_text(json.dumps(result, indent=2) + "\n")
            raise
        finally:
            conn.close()
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

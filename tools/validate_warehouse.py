"""Local integration check. Set PG* and reader passwords through the environment."""

import json
import os
from pathlib import Path
import psycopg

EXPECTED = {
    "crm.accounts": 7000,
    "billing.invoice_payments": 95000,
    "planning.collection_targets": 345,
    "itops.service_tickets": 9500,
    "networkops.cell_incidents": 42000,
}


def main():
    evidence = {"platform": "PostgreSQL", "synthetic_data_only": True, "readers": {}}
    for role, password_var in [
        ("poc_tableau_ro", "TABLEAU_READER_PASSWORD"),
        ("poc_strategy_ro", "STRATEGY_READER_PASSWORD"),
        ("poc_migration_ro", "POC_READER_PASSWORD"),
    ]:
        with psycopg.connect(
            host=os.getenv("PGHOST", "127.0.0.1"),
            port=os.getenv("PGPORT", "54329"),
            dbname=os.getenv("PGDATABASE", "tab2strategy"),
            user=role,
            password=os.environ[password_var],
            connect_timeout=10,
        ) as conn:
            counts = {}
            with conn.cursor() as cur:
                for table, expected in EXPECTED.items():
                    # Identifiers are fixed repository constants, never user input.
                    cur.execute(f"SELECT count(*) FROM {table}")
                    counts[table] = cur.fetchone()[0]
                    assert counts[table] == expected, (table, counts[table], expected)
                    cur.execute(
                        "SELECT has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE')",
                        (table,),
                    )
                    assert not cur.fetchone()[0], f"{role} has writes on {table}"
                cur.execute(
                    "SELECT count(*),count(DISTINCT (period,region,segment)),count(*) FILTER (WHERE target_amount IS NULL) FROM mart.finance_vs_target"
                )
                rows, unique, missing = cur.fetchone()
                assert rows == unique and missing == 0
                cur.execute("SELECT sum(collected) FROM mart.finance_monthly")
                monthly = cur.fetchone()[0]
                cur.execute("SELECT sum(collected_amount) FROM billing.invoice_payments")
                assert cur.fetchone()[0] == monthly
                cur.execute("SELECT has_schema_privilege(current_user,'mart','CREATE')")
                assert not cur.fetchone()[0]
                cur.execute(
                    "SELECT has_database_privilege(current_user,current_database(),'CREATE')"
                )
                assert not cur.fetchone()[0]
            evidence["readers"][role] = {
                "counts": counts,
                "finance_rows": rows,
                "unique_finance_grain": True,
                "missing_actual_targets": missing,
                "raw_monthly_collected_equal": True,
                "table_writes": False,
                "schema_create": False,
                "database_create": False,
            }
    out = Path("outputs/warehouse_validation.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2) + "\n")
    print("Warehouse integration checks passed for all three readers.")


if __name__ == "__main__":
    main()

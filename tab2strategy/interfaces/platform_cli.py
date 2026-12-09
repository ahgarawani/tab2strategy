"""Create the warehouse's read-only users (`./dev warehouse` runs this in Docker).

Reads the passwords from the environment and grants SELECT only; never stores them.
"""

from __future__ import annotations

import argparse
import os


def pg_connection(admin=False):
    try:
        import psycopg
    except ImportError as e:
        raise SystemExit("Install the project with ./dev setup or run using Docker") from e
    params = {
        "host": os.getenv("PGHOST", "localhost"),
        "port": int(os.getenv("PGPORT", "54329")),
        "dbname": os.getenv("PGDATABASE", "tab2strategy"),
        "user": os.getenv("PGUSER", "poc_migration_ro"),
        "password": os.getenv("PGPASSWORD", ""),
        "connect_timeout": 10,
        "options": "-c statement_timeout=15000",
    }
    if not params["password"]:
        raise RuntimeError("PGPASSWORD required")
    return psycopg.connect(**params)


def provision():
    import psycopg
    from psycopg import sql

    with pg_connection(admin=True) as conn:
        with conn.cursor() as cur:
            for role, env in [
                ("poc_tableau_ro", "TABLEAU_READER_PASSWORD"),
                ("poc_strategy_ro", "STRATEGY_READER_PASSWORD"),
                ("poc_migration_ro", "POC_READER_PASSWORD"),
            ]:
                secret = os.getenv(env)
                if not secret or secret.startswith("REPLACE_"):
                    raise RuntimeError(f"Set a strong {env} in .env before provisioning")
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,))
                if not cur.fetchone():
                    cur.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
                cur.execute(
                    sql.SQL("ALTER ROLE {} WITH PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(secret)
                    )
                )
                cur.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(os.getenv("PGDATABASE", "tab2strategy")),
                        sql.Identifier(role),
                    )
                )
                for schema in [
                    "crm",
                    "billing",
                    "planning",
                    "itops",
                    "networkops",
                    "mart",
                    "migration_contract",
                ]:
                    cur.execute(
                        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                            sql.Identifier(schema), sql.Identifier(role)
                        )
                    )
                    cur.execute(
                        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(
                            sql.Identifier(schema), sql.Identifier(role)
                        )
                    )
    print("Provisioned 3 read-only users. No source-table write privileges granted.")


def main():
    parser = argparse.ArgumentParser(description="Warehouse provisioning (run by ./dev warehouse)")
    parser.add_subparsers(dest="cmd", required=True).add_parser(
        "provision", help="Create or update the three read-only users"
    )
    parser.parse_args()
    provision()


if __name__ == "__main__":
    main()

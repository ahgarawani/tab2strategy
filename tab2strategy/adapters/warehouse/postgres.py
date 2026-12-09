"""PostgreSQL warehouse adapter for reconciliation reference queries."""

import psycopg


def query_warehouse_reference(settings, query):
    with psycopg.connect(
        host="127.0.0.1",
        port=settings.get("PGHOST_PORT", "54329"),
        dbname=settings.get("PGDATABASE", "tab2strategy"),
        user="poc_migration_ro",
        password=settings["POC_READER_PASSWORD"],
    ) as pg:
        with pg.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            cur.execute(query)
            columns = [c.name for c in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]

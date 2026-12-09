"""Workbook databases: one PostgreSQL database per imported workbook.

The configured warehouse (PGDATABASE, reached by Strategy through the datasource in
STRATEGY_WAREHOUSE_DATASOURCE_ID) holds the demo and Telecom data. A workbook whose
data came packaged in a .twbx gets a database of its own, created by
./migrate import-extract, and a Strategy datasource of its own. Each copy of the tool
keeps its list in outputs/warehouse/databases.json: databases are local, like
everything under outputs/.

activate() switches PGDATABASE and STRATEGY_WAREHOUSE_DATASOURCE_ID to a workbook's
database for one command. Settings are read with environment variables first, and
workers inherit the environment, so every step of that command uses the workbook's
database and datasource without being told.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path

REGISTRY = Path("outputs/warehouse/databases.json")
SWITCHED = ("PGDATABASE", "STRATEGY_WAREHOUSE_DATASOURCE_ID")
READERS = ("poc_tableau_ro", "poc_strategy_ro", "poc_migration_ro")
# Strategy's live (connect_live) queries stage results in session temporary tables.
STRATEGY_READER = "poc_strategy_ro"


def allow_live_queries(conn, database, roles):
    """Let Strategy's reader create session temporary tables in one database. Revoking
    PUBLIC's rights on a new database removes that, and live Mosaic models need it."""
    from psycopg import sql

    if STRATEGY_READER in roles:
        conn.execute(
            sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}").format(
                sql.Identifier(database), sql.Identifier(STRATEGY_READER)
            )
        )


def registry(root):
    path = Path(root) / REGISTRY
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def record(root, database, **values):
    path = Path(root) / REGISTRY
    data = registry(root)
    data[database] = {
        **data.get(database, {}),
        **values,
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def fingerprint(path):
    """SHA-256 of a file, to tell whether a workbook changed since it was imported."""
    from hashlib import sha256

    digest = sha256()
    with open(path, "rb") as data:
        for chunk in iter(lambda: data.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def datasource_ids(root):
    """Strategy datasource IDs of the imported databases."""
    return {e["datasource_id"] for e in registry(root).values() if e.get("datasource_id")}


def workbook_databases(source):
    """PostgreSQL databases a workbook reads."""
    from tab2strategy.adapters.tableau.workbook_xml import parse_workbook

    return {
        s["connection"].get("dbname")
        for s in parse_workbook(source)["datasources"]
        if s["connection"].get("class") == "postgres" and s["connection"].get("dbname")
    }


def activate(root, source, settings):
    """For this command, use the imported database the workbook reads, if any.

    Returns the database name, or None when the workbook reads the configured warehouse
    (or several databases, which the pipeline refuses on its own).
    """
    try:
        databases = workbook_databases(source)
    except (OSError, ValueError):
        return None
    default = settings.get("PGDATABASE") or "tab2strategy"
    if len(databases) != 1 or databases == {default}:
        return None
    (database,) = databases
    entry = registry(root).get(database)
    if entry is None:
        return None
    os.environ["PGDATABASE"] = database
    os.environ["STRATEGY_WAREHOUSE_DATASOURCE_ID"] = entry.get("datasource_id") or ""
    return database


def _admin(settings, database):
    import psycopg

    return psycopg.connect(
        host="127.0.0.1",
        port=settings.get("PGHOST_PORT") or "54329",
        dbname=database,
        user=settings.get("PGADMIN_USER") or "poc_owner",
        password=settings.get("PGADMIN_PASSWORD", ""),
        connect_timeout=5,
        autocommit=True,
    )


def exists(settings, database):
    with _admin(settings, settings.get("PGDATABASE") or "tab2strategy") as conn:
        return bool(
            conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,)).fetchone()
        )


def create(settings, planned, get, progress, replace=False):
    """Create the database, copy every table and grant the read-only users."""
    from psycopg import sql

    from tab2strategy.adapters.tableau import extract_import

    database = planned["database"]
    with _admin(settings, settings.get("PGDATABASE") or "tab2strategy") as conn:
        if exists(settings, database):
            if not replace:
                raise ValueError(f"The database {database} already exists.")
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        conn.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
        )
        roles = {
            r[0]
            for r in conn.execute(
                "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", (list(READERS),)
            )
        }
        for role in sorted(roles):
            conn.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(database), sql.Identifier(role)
                )
            )
        allow_live_queries(conn, database, roles)
    checks = []
    with _admin(settings, database) as conn:
        conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        for table in planned["tables"]:
            name = sql.Identifier(table["schema"], table["table"])
            conn.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(table["schema"]))
            )
            conn.execute(
                sql.SQL("CREATE TABLE {} ({})").format(
                    name,
                    sql.SQL(", ").join(
                        sql.SQL("{} {}").format(sql.Identifier(c["name"]), sql.SQL(c["pg_type"]))
                        for c in table["columns"]
                    ),
                )
            )
            columns = sql.SQL(", ").join(sql.Identifier(c["name"]) for c in table["columns"])
            copied = 0
            with conn.cursor() as cursor:
                with cursor.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(name, columns)) as copy:
                    for row in extract_import.rows(get, table):
                        copy.write_row(row)
                        copied += 1
                        if copied % 50000 == 0:
                            progress(f"{table['table']}: {copied:,} of {table['rows']:,} rows")
            conn.execute(sql.SQL("ANALYZE {}").format(name))
            for role in sorted(roles):
                conn.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                        sql.Identifier(table["schema"]), sql.Identifier(role)
                    )
                )
                conn.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(name, sql.Identifier(role)))
            expected = extract_import.counts(get, table)
            actual = list(
                conn.execute(
                    sql.SQL("SELECT {} FROM {}").format(
                        sql.SQL(", ").join(
                            [sql.SQL("COUNT(*)")]
                            + [
                                sql.SQL("COUNT({})").format(sql.Identifier(c["name"]))
                                for c in table["columns"]
                            ]
                        ),
                        name,
                    )
                ).fetchone()
            )
            checks.append(
                {
                    "table": f"{table['schema']}.{table['table']}",
                    "rows": actual[0],
                    "matches_extract": actual == expected,
                    "differences": [
                        c["name"]
                        for c, a, e in zip(table["columns"], actual[1:], expected[1:])
                        if a != e
                    ],
                }
            )
    return {"database": database, "readers": sorted(roles), "tables": checks}

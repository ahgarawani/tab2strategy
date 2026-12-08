"""Tableau's readings from Tableau Desktop's own log, without a Tableau Server.

When Tableau Desktop draws a sheet from a live PostgreSQL connection, it writes the
SQL it sends to its log (Documents/My Tableau Repository/Logs/log.txt, one JSON event
per line). That SQL is Tableau's own compilation of the workbook: its calculations,
filters and date rules. Running the same SQL again on the same database, read-only,
gives the numbers Tableau showed, and the row count Tableau logged for each query
confirms the replay saw the same result.

Not covered: table calculations (running totals, percent of total, ranks) and other
work Tableau does after the query; those still need values read from Tableau.

The log format is Tableau's and is not documented; this reader accepts the events
seen in Tableau Desktop logs ("begin-query", "end-query" with a "query" text) and
ignores everything else.
"""

from hashlib import sha256
import json
import re

QUERY_EVENTS = ("end-query", "begin-query", "query-end", "end-protocol.query")
STATEMENT = re.compile(r"\s*(SELECT|WITH)\b", re.I)


def _mentions(query, tables):
    text = query.casefold()
    for table in tables:
        schema, _, name = table.casefold().partition(".")
        if (
            f'"{schema}"."{name}"' in text
            or f"{schema}.{name}" in text
            or f'{schema}."{name}"' in text
            or f'"{schema}".{name}' in text
        ):
            return True
    return False


def queries(lines, tables):
    """SELECT statements Tableau sent for these tables, once each, with logged rows."""
    found = {}
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("k") not in QUERY_EVENTS:
            continue
        value = event.get("v")
        if not isinstance(value, dict):
            continue
        query = value.get("query")
        if not isinstance(query, str) or not STATEMENT.match(query):
            continue
        if not _mentions(query, tables):
            continue
        key = " ".join(query.split())
        item = found.setdefault(
            key,
            {"sql": query.strip().rstrip(";"), "logged_rows": None, "logged_at": event.get("ts")},
        )
        if event.get("k") != "begin-query" and isinstance(value.get("rows"), int):
            item["logged_rows"] = value["rows"]
            item["logged_at"] = event.get("ts")
    return list(found.values())


def safe(query):
    """Whether a logged statement is a single read-only query."""
    body = query.strip().rstrip(";")
    if ";" in body or not STATEMENT.match(body):
        return False
    return not re.search(
        r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|copy|call|do|"
        r"set|set_config|reset|lock|vacuum|listen|notify|pg_sleep|pg_read_file|lo_import|lo_export|dblink)\b",
        body,
        re.I,
    )


def replay(run, items, limit=500):
    """Run each query again. run(sql, limit) returns (columns, rows, total rows)."""
    readings = []
    for item in items:
        reading = {**item, "replayed_rows": None, "matches_log": None, "columns": [], "rows": []}
        if not safe(item["sql"]):
            reading["skipped"] = "not a single read-only query"
            readings.append(reading)
            continue
        try:
            columns, rows, total = run(item["sql"], limit)
        except OSError as error:
            reading["error"] = str(error)
            readings.append(reading)
            continue
        reading.update(
            columns=columns,
            rows=[[None if v is None else str(v) for v in row] for row in rows],
            replayed_rows=total,
            matches_log=None if item["logged_rows"] is None else total == item["logged_rows"],
        )
        readings.append(reading)
    return readings


def runner(settings):
    """run(sql, limit) against the configured database, read-only, as the Tableau reader."""
    import psycopg

    def run(query, limit):
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=settings.get("PGHOST_PORT") or "54329",
                dbname=settings.get("PGDATABASE") or "stc_poc",
                user="poc_tableau_ro",
                password=settings.get("TABLEAU_READER_PASSWORD", ""),
                connect_timeout=5,
                options="-c statement_timeout=60000",
            ) as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                cursor = conn.execute(query)
                columns = [c.name for c in cursor.description or ()]
                rows = cursor.fetchall()
                return columns, rows[:limit], len(rows)
        except psycopg.Error as error:
            raise OSError(str(error).strip().splitlines()[0]) from error

    return run


def digest(path):
    return sha256(open(path, "rb").read()).hexdigest()

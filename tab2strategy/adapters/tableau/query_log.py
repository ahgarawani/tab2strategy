"""Tableau's readings from Tableau Desktop's own log, without a Tableau Server.

Tableau Desktop writes one JSON event per line to Documents/My Tableau Repository/Logs/
log.txt (older logs: log_1.txt, ...). For every query it sends to a data source it logs
a "begin-protocol.query" event, with the full SQL, the connection class ("hyper" for an
extract, "postgres", ...) and the workbook's name, and a matching "end-protocol.query"
event, with the same activity id ("a"."id") and the number of rows that came back.

That SQL is Tableau's own compilation of the workbook: its calculations, filters and date
rules. Running it again on the same data gives the numbers Tableau showed:
- an extract's queries run on the extract itself, with the Hyper API: the same engine,
  the same functions (TABLEAU.*, UPPER_FULL, COLLATE "binary"), so nothing is translated;
- a PostgreSQL connection's queries run on the same database, read-only.
The logged row count confirms each replay saw the same result.

Not covered: table calculations (running totals, percent of total, ranks) and other
work Tableau does after the query; those still need values read from Tableau.
"""

from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re

BEGIN = ("begin-protocol.query",)
END = ("end-protocol.query",)
# Query categories that are Tableau's own housekeeping, not what a sheet shows.
HOUSEKEEPING = {"Setup", "Metadata", "TempTable", "TempTableCapability", "Geocoding"}
STATEMENT = re.compile(r"\s*(SELECT|WITH)\b", re.I)
TODAY = re.compile(r"\b(CURRENT_DATE|CURRENT_TIMESTAMP|NOW\s*\(|LOCALTIMESTAMP)", re.I)
ALIAS = re.compile(r"^(?:[a-z]+:)?(.+?)(?::[a-z]+)?$")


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


def _extract_path(dbname):
    """The extract's path inside the .twbx, from the temporary path Tableau opened."""
    path = PurePosixPath((dbname or "").replace("\\", "/"))
    parts = path.parts
    for k, part in enumerate(parts):
        if part.casefold() == "tableautemp" and k + 2 < len(parts):
            return "/".join(parts[k + 2 :])
    return path.name


REPOSITORY_LOGS = ("My Tableau Repository/Logs", "My Tableau Repository (Beta)/Logs")


def desktop_log_folders(home=None, windows_users=Path("/mnt/c/Users")):
    """Where Tableau Desktop keeps its logs on this machine, most likely first: the
    Documents folder on macOS and Linux, and from WSL the Windows users' Documents
    folders, including those OneDrive keeps. Folders this user cannot read are skipped."""

    def readable_dir(path):
        try:
            return path.is_dir()
        except OSError:
            return False

    home = Path(home) if home else Path.home()
    documents = [home / "Documents"]
    if readable_dir(windows_users):
        try:
            for user in sorted(windows_users.iterdir()):
                documents.append(user / "Documents")
                documents.extend(sorted(user.glob("OneDrive*/Documents")))
        except OSError:
            pass
    return [d / logs for d in documents for logs in REPOSITORY_LOGS if readable_dir(d / logs)]


def log_files(path):
    """The Tableau Desktop logs at a path: one file, or log*.txt in a folder."""
    path = Path(path)
    if path.is_file():
        return [path]
    return sorted(p for p in path.glob("log*.txt") if p.is_file())


def queries(lines, *, tables=(), workbook=None):
    """Data queries Tableau ran for a workbook, once each, with the rows it logged.

    PostgreSQL queries count when they read one of tables; extract (hyper) queries when
    Tableau logged them for the workbook named workbook, since every extract's table is
    called "Extract"."Extract"."""
    wanted = {w.casefold() for w in ([workbook] if isinstance(workbook, str) else workbook or [])}
    protocols, open_queries, found = {}, {}, {}
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or not isinstance(event.get("v"), dict):
            continue
        kind, value, pid = event.get("k"), event["v"], event.get("pid")
        activity = (event.get("a") or {}).get("id") if isinstance(event.get("a"), dict) else None
        if kind == "construct-protocol":
            attributes = value.get("attributes") or {}
            protocols[(pid, value.get("id"))] = attributes.get("dbname")
        elif kind in BEGIN:
            query = value.get("query")
            protocol = value.get("protocol-class")
            if (
                not isinstance(query, str)
                or not STATEMENT.match(query)
                or value.get("is-command")
                or value.get("query-category") in HOUSEKEEPING
            ):
                continue
            name = (event.get("ctx") or {}).get("wb")
            if protocol == "hyper":
                if not wanted or (name or "").casefold() not in wanted:
                    continue
            elif not _mentions(query, tables):
                continue
            key = (protocol, " ".join(query.split()))
            item = found.setdefault(
                key,
                {
                    "sql": query.strip().rstrip(";"),
                    "protocol": protocol,
                    "category": value.get("query-category"),
                    "workbook": name,
                    "extract": _extract_path(protocols.get((pid, value.get("protocol-id"))))
                    if protocol == "hyper"
                    else None,
                    "depends_on_today": bool(TODAY.search(query)),
                    "logged_rows": None,
                    "logged_at": event.get("ts"),
                },
            )
            if activity:
                open_queries[(pid, activity)] = item
        elif kind in END and activity:
            item = open_queries.pop((pid, activity), None)
            if item is not None and isinstance(value.get("rows"), int):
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
        r"into|set|set_config|reset|lock|vacuum|listen|notify|pg_sleep|pg_read_file|"
        r"lo_import|lo_export|dblink)\b",
        _without_literals(body),
        re.I,
    )


def _without_literals(sql):
    """The SQL with quoted names and strings blanked, so words inside them do not count."""
    return re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", "''", sql)


def field_of(alias):
    """The workbook field a result column belongs to: "usr:Calculation_1:ok" →
    "Calculation_1", "TEMP(name)(123)(0)" → "name", "Region" → "Region"."""
    temp = re.match(r"^TEMP\((.+)\)\(\d+\)\(\d+\)$", alias)
    if temp:
        return temp.group(1)
    return ALIAS.match(alias).group(1)


def replay(runners, items, limit=500):
    """Run each query again. runners maps a connection class ("hyper", "postgres") to
    run(item, limit), which returns (columns, rows, total rows)."""
    readings = []
    for item in items:
        reading = {**item, "replayed_rows": None, "matches_log": None, "columns": [], "rows": []}
        run = runners.get(item.get("protocol") or "postgres")
        if not safe(item["sql"]):
            reading["skipped"] = "not a single read-only query"
        elif run is None:
            reading["skipped"] = f"no {item.get('protocol')} source to replay it on"
        else:
            try:
                columns, rows, total = run(item, limit)
            except OSError as error:
                reading["error"] = str(error)
            else:
                reading.update(
                    columns=columns,
                    rows=[[None if v is None else str(v) for v in row] for row in rows],
                    replayed_rows=total,
                    matches_log=None
                    if item["logged_rows"] is None
                    else total == item["logged_rows"],
                )
        readings.append(reading)
    return readings


def runner(settings):
    """run(item, limit) on the configured PostgreSQL database, read-only."""
    import psycopg

    def run(item, limit):
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=settings.get("PGHOST_PORT") or "54329",
                dbname=settings.get("PGDATABASE") or "tab2strategy",
                user="poc_tableau_ro",
                password=settings.get("TABLEAU_READER_PASSWORD", ""),
                connect_timeout=5,
                options="-c statement_timeout=60000",
            ) as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                cursor = conn.execute(item["sql"])
                columns = [c.name for c in cursor.description or ()]
                rows = cursor.fetchall()
                return columns, rows[:limit], len(rows)
        except psycopg.Error as error:
            raise OSError(str(error).strip().splitlines()[0]) from error

    return run


def hyper_runner(get, members):
    """run(item, limit) on the workbook's own extract, with Tableau's engine.

    get(member) opens an extract of the workbook (extract_import.opened_extracts), a
    temporary copy, so the workbook itself is never touched."""
    from tableauhyperapi import HyperException

    hypers = [m for m in members if m.lower().endswith(".hyper")]

    def member_for(path):
        if path in hypers:
            return path
        same = [m for m in hypers if PurePosixPath(m).name == PurePosixPath(path or "").name]
        if len(same) == 1:
            return same[0]
        if len(hypers) == 1:
            return hypers[0]
        raise OSError(f"cannot tell which extract {path} is")

    def run(item, limit):
        try:
            with get(member_for(item.get("extract"))).execute_query(item["sql"]) as result:
                columns = [c.name.unescaped for c in result.schema.columns]
                rows, total = [], 0
                for row in result:
                    total += 1
                    if total <= limit:
                        rows.append(list(row))
                return columns, rows, total
        except HyperException as error:
            raise OSError(str(error).strip().splitlines()[0]) from error

    return run


def digest(path):
    return sha256(open(path, "rb").read()).hexdigest()

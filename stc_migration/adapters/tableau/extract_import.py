"""Plan the import of a packaged workbook's extract data into PostgreSQL.

A .twbx can carry its data as Tableau extracts (.hyper files). This module reads
them with Tableau's Hyper API and plans one PostgreSQL database per workbook:
each extract table becomes a table with plain column names (request_id rather than
"Request ID"), which the migration rules require. It also rewrites a copy of the
workbook so that it reads that database instead of the extract: the same fields,
renamed to the new columns, with the original names kept as captions, so Tableau
Desktop shows the workbook as before.

The plan and the rewrite are pure functions, tested without a database. Loading the
data is adapters/warehouse/databases.py.
"""

from contextlib import contextmanager
import html
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile

# PostgreSQL reserved words that cannot be column names without quotes.
RESERVED = set(
    """all analyse analyze and any array as asc asymmetric both case cast check collate
    column constraint create current_catalog current_date current_role current_time
    current_timestamp current_user default deferrable desc distinct do else end except
    false fetch for foreign from grant group having in initially intersect into lateral
    leading limit localtime localtimestamp not null offset on only or order placing
    primary references returning select session_user some symmetric table then to
    trailing true union unique user using variadic when where window with""".split()
)
# Hyper column types and their PostgreSQL types. Data is copied as text, which
# PostgreSQL parses into these types.
PG_TYPES = {
    "BOOL": "boolean",
    "BIG_INT": "bigint",
    "SMALL_INT": "smallint",
    "INT": "integer",
    "DOUBLE": "double precision",
    "FLOAT": "double precision",
    "OID": "bigint",
    "TEXT": "text",
    "VARCHAR": "text",
    "CHAR": "text",
    "JSON": "text",
    "DATE": "date",
    "TIME": "time",
    "TIMESTAMP": "timestamp",
    "TIMESTAMP_TZ": "timestamptz",
    "INTERVAL": "interval",
    "GEOGRAPHY": "text",
}
TABLE_REF = re.compile(r"\[((?:[^\]]|\]\])*)\]\.\[((?:[^\]]|\]\])*)\]")


def identifier(text, prefix="c"):
    """A plain lower-case PostgreSQL name for a Tableau name."""
    name = re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")
    if not name or name[0].isdigit():
        name = f"{prefix}_{name}".rstrip("_")
    if name in RESERVED:
        name += "_value"
    return name[:63]


def database_name(source):
    return ("wb_" + identifier(Path(source).stem, "w"))[:48].rstrip("_")


def workbook_member(path):
    """The .twb inside a .twbx: its member name and text."""
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.endswith(".twb") and "/" not in n.strip("/")]
        if len(names) != 1:
            raise ValueError("A packaged workbook must hold exactly one top-level .twb")
        return names[0], archive.read(names[0]).decode("utf-8")


def _relations(node, connection):
    found = {}
    for element in node.iter():
        if not (element.tag == "relation" or element.tag.endswith("...relation")):
            continue
        if element.get("connection") != connection:
            continue
        key = (element.get("type"), element.get("table"), element.get("name"))
        found.setdefault(key, element)
    return list(found.values())


def extract_sources(text):
    """Each datasource that reads an extract: its connection, file and tables."""
    root = ET.fromstring(text.encode("utf-8"))
    sources = []
    for datasource in root.findall("./datasources/datasource"):
        connection = datasource.find("./connection")
        if connection is None or connection.get("class") != "federated":
            continue
        for named in connection.findall("./named-connections/named-connection"):
            inner = named.find("./connection")
            if inner is None or inner.get("class") != "hyper":
                continue
            name = named.get("name")
            relations = _relations(connection, name)
            tables, notes = [], []
            for relation in relations:
                if relation.get("type") != "table":
                    if relation.get("type") == "join":
                        notes.append("joins its tables; the pipeline reads one table at a time")
                    continue
                match = TABLE_REF.fullmatch(relation.get("table") or "")
                if not match:
                    continue
                schema, table = (part.replace("]]", "]") for part in match.groups())
                tables.append(
                    {"relation": relation.get("name") or table, "schema": schema, "table": table}
                )
            records = [
                {
                    "remote": record.findtext("remote-name"),
                    "local": record.findtext("local-name"),
                    "parent": (record.findtext("parent-name") or "").strip("[]"),
                    "datatype": record.findtext("local-type"),
                }
                for record in connection.iter("metadata-record")
                if record.get("class") == "column"
            ]
            declared = {c.get("name") for c in datasource.findall("./column")}
            sources.append(
                {
                    "datasource": datasource.get("name"),
                    "caption": datasource.get("caption") or named.get("caption") or name,
                    "connection": name,
                    "connection_caption": named.get("caption") or name,
                    "file": inner.get("dbname"),
                    "tables": tables,
                    "records": records,
                    "declared": sorted(n for n in declared if n),
                    "notes": sorted(set(notes)),
                }
            )
    return sources


def plan(source, describe, database=None):
    """What importing would create. describe(file, schema, table) gives the extract's
    columns as (name, type tag, precision, scale) and its row count."""
    member, text = workbook_member(source)
    sources = extract_sources(text)
    if not sources:
        raise ValueError("This workbook has no extract data to import.")
    database = database or database_name(source)
    tables, used = [], set()
    for item in sources:
        for entry in item["tables"]:
            columns, rows = describe(item["file"], entry["schema"], entry["table"])
            base = identifier(
                entry["table"]
                if entry["table"].casefold() not in ("extract", "data")
                else item["connection_caption"],
                "t",
            )
            name, n = base, 2
            while name in used:
                name, n = f"{base}_{n}", n + 1
            used.add(name)
            records = {
                r["remote"]: r
                for r in item["records"]
                if r["parent"] in (entry["relation"], entry["table"]) or len(item["tables"]) == 1
            }
            planned, taken = [], set()
            for column, tag, precision, scale in columns:
                new = identifier(column)
                candidate, k = new, 2
                while candidate in taken:
                    candidate, k = f"{new}_{k}", k + 1
                taken.add(candidate)
                pg = PG_TYPES.get(tag)
                if tag == "NUMERIC":
                    pg = f"numeric({precision},{scale})" if precision else "numeric"
                if pg is None:
                    raise ValueError(f"Column {column!r} has a type the import cannot copy: {tag}")
                record = records.get(column, {})
                planned.append(
                    {
                        "remote": column,
                        "local": (record.get("local") or f"[{column}]").strip("[]"),
                        "name": candidate,
                        "hyper_type": tag,
                        "pg_type": pg,
                        "datatype": record.get("datatype"),
                    }
                )
            tables.append(
                {
                    "datasource": item["datasource"],
                    "connection": item["connection"],
                    "file": item["file"],
                    "hyper_schema": entry["schema"],
                    "hyper_table": entry["table"],
                    "relation": entry["relation"],
                    "schema": "extract_data",
                    "table": name,
                    "rows": rows,
                    "columns": planned,
                    "notes": item["notes"]
                    + (
                        ["holds geography values, copied as text"]
                        if any(c["hyper_type"] == "GEOGRAPHY" for c in planned)
                        else []
                    ),
                }
            )
    stem = Path(source).stem
    return {
        "source": str(source),
        "member": member,
        "database": database,
        "tables": tables,
        "workbook_copy": str(Path(source).with_name(f"{stem} (PostgreSQL).twbx")),
    }


def _attr(value):
    return html.escape(value, quote=False).replace("'", "&apos;")


def _rename_tokens(text, renames):
    """Rename field references: [Name], [prefix:Name:suffix] and nested prefixes."""

    def swap(match):
        start = match.start()
        if text[max(0, start - 13) : start] == "[Parameters].":
            return match.group(0)
        inner = html.unescape(match.group(1))
        if inner in renames:
            return "[" + renames[inner] + "]"
        parts = inner.split(":")
        for k in range(1, len(parts) - 1):
            name = ":".join(parts[k:-1])
            if name in renames:
                return "[" + _attr(":".join([*parts[:k], renames[name], parts[-1]])) + "]"
        return match.group(0)

    return re.sub(r"\[([^\[\]]+)\]", swap, text)


def _datasource_block(text, name):
    """Start and end of the workbook-level <datasource> with this name."""
    pattern = re.compile(r"<datasource\b[^>]*\bname='" + re.escape(_attr(name)) + r"'[^>]*>")
    for match in pattern.finditer(text):
        if match.group(0).endswith("/>"):
            continue
        end = text.index("</datasource>", match.end())
        return match.start(), end + len("</datasource>")
    raise ValueError(f"No datasource {name} in the workbook")


def _role(datatype):
    if datatype in ("integer", "real"):
        return "measure", "quantitative"
    if datatype in ("date", "datetime"):
        return "dimension", "ordinal"
    return "dimension", "nominal"


def rewrite(text, planned, settings):
    """The workbook text, reading planned["database"] instead of its extracts."""
    port = settings.get("PGHOST_PORT") or "54329"
    connection_tag = (
        "<connection authentication='username-password' class='postgres' "
        f"dbname='{_attr(planned['database'])}' odbc-native-protocol='' one-time-sql='' "
        f"port='{_attr(str(port))}' server='localhost' sslmode='' username='poc_tableau_ro' />"
    )
    renames = {}
    for table in planned["tables"]:
        for column in table["columns"]:
            if column["local"] != column["name"]:
                renames[column["local"]] = column["name"]
    for table in planned["tables"]:
        start, end = _datasource_block(text, table["datasource"])
        block = text[start:end]
        # The extract connection becomes the database connection.
        block = re.sub(
            r"(<named-connection\b[^>]*\bname='"
            + re.escape(_attr(table["connection"]))
            + r"'[^>]*>\s*)<connection\b[^>]*/>",
            lambda m: m.group(1) + connection_tag,
            block,
        )
        old_ref = (
            "["
            + table["hyper_schema"].replace("]", "]]")
            + "].["
            + table["hyper_table"].replace("]", "]]")
            + "]"
        )
        new_ref = f"[{table['schema']}].[{table['table']}]"
        block = block.replace(f"table='{_attr(old_ref)}'", f"table='{new_ref}'")
        # Extract definitions would make Tableau read the .hyper file again.
        block = re.sub(r"<extract\b[^>]*/>", "", block)
        block = re.sub(r"<extract\b.*?</extract>", "", block, flags=re.S)
        by_remote = {c["remote"]: c["name"] for c in table["columns"]}
        block = re.sub(
            r"<remote-name>([^<]*)</remote-name>",
            lambda m: (
                "<remote-name>"
                + _attr(by_remote.get(html.unescape(m.group(1)), html.unescape(m.group(1))))
                + "</remote-name>"
            ),
            block,
        )
        # Columns listed inside a relation use the plain extract name, without brackets.
        block = re.sub(
            r"(<column\b[^>]*\bname=')([^'\[][^']*)(')",
            lambda m: (
                m.group(1)
                + _attr(by_remote.get(html.unescape(m.group(2)), html.unescape(m.group(2))))
                + m.group(3)
            ),
            block,
        )
        # Keep the original names visible: a caption on every renamed column.
        local = {c["local"]: c for c in table["columns"]}

        def caption(match):
            tag = match.group(0)
            name = re.search(r"\bname='([^']*)'", tag)
            if not name or " caption=" in tag or not name.group(1).startswith("["):
                return tag
            original = html.unescape(name.group(1)).strip("[]")
            if original not in local or local[original]["name"] == original:
                return tag
            return tag.replace("<column ", f"<column caption='{_attr(original)}' ", 1)

        block = re.sub(r"<column\b[^>]*>", caption, block)
        declared = set(re.findall(r"<column\b[^>]*\bname='\[([^']*)\]'", block))
        missing = [
            c for c in table["columns"] if _attr(c["local"]) not in declared and c["datatype"]
        ]
        if missing:
            added = "".join(
                f"\n      <column caption='{_attr(c['local'])}' datatype='{c['datatype']}' "
                f"name='[{_attr(c['local'])}]' role='{_role(c['datatype'])[0]}' "
                f"type='{_role(c['datatype'])[1]}' />"
                for c in missing
            )
            at = block.index("</connection>") + len("</connection>")
            block = block[:at] + added + block[at:]
        text = text[:start] + block + text[end:]
    return _rename_tokens(text, renames)


def write_copy(source, member, text, destination, extract_files):
    """A .twbx with the rewritten workbook and every file except the extracts."""
    destination = Path(destination)
    skip = {str(PurePosixPath(f)) for f in extract_files}
    with (
        zipfile.ZipFile(source) as original,
        zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as copy,
    ):
        for info in original.infolist():
            if info.filename == member:
                copy.writestr(member, text.encode("utf-8"))
            elif info.filename not in skip:
                copy.writestr(info, original.read(info.filename))


@contextmanager
def opened_extracts(source):
    """Hyper connections for the workbook's extract files, inside a temporary folder."""
    from tableauhyperapi import Connection, HyperProcess, Telemetry

    folder = Path(tempfile.mkdtemp(prefix="stc-extract-"))
    connections = {}
    try:
        with (
            zipfile.ZipFile(source) as archive,
            HyperProcess(
                telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU,
                parameters={"log_dir": str(folder)},
            ) as hyper,
        ):

            def get(member):
                if member not in connections:
                    path = PurePosixPath(member)
                    if path.is_absolute() or ".." in path.parts or member not in archive.namelist():
                        raise ValueError(f"The extract {member} is not inside the workbook")
                    target = folder / f"{len(connections)}.hyper"
                    with archive.open(member) as data, open(target, "wb") as out:
                        shutil.copyfileobj(data, out)
                    connections[member] = Connection(hyper.endpoint, str(target))
                return connections[member]

            try:
                yield get
            finally:
                for connection in connections.values():
                    connection.close()
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def describer(get):
    """describe(file, schema, table) for plan(), from opened extracts."""
    from tableauhyperapi import TableName

    def describe(member, schema, table):
        connection = get(member)
        definition = connection.catalog.get_table_definition(TableName(schema, table))
        columns = [
            (
                column.name.unescaped,
                column.type.tag.name,
                getattr(column.type, "precision", None),
                getattr(column.type, "scale", None),
            )
            for column in definition.columns
        ]
        rows = connection.execute_scalar_query(f"SELECT COUNT(*) FROM {TableName(schema, table)}")
        return columns, rows

    return describe


def rows(get, table):
    """Each extract row as text values, in the planned column order."""
    from tableauhyperapi import Name, TableName

    names = ", ".join(f"CAST({Name(c['remote'])} AS TEXT)" for c in table["columns"])
    query = f"SELECT {names} FROM {TableName(table['hyper_schema'], table['hyper_table'])}"
    with get(table["file"]).execute_query(query) as result:
        for row in result:
            yield row


def counts(get, table):
    """Rows and non-empty values per column, to compare with the copy."""
    from tableauhyperapi import Name, TableName

    parts = ["COUNT(*)"] + [f"COUNT({Name(c['remote'])})" for c in table["columns"]]
    query = (
        f"SELECT {', '.join(parts)} FROM {TableName(table['hyper_schema'], table['hyper_table'])}"
    )
    with get(table["file"]).execute_query(query) as result:
        return [int(v) for v in next(iter(result))]

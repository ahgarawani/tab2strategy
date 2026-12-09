"""Create the Mosaic models a workbook's dashboards need: preview first, then apply.

For each warehouse table the workbook reads directly, a model is created with the
table's columns as attributes, the workbook's supported calculations are added as
metrics, and every metric's numbers are compared with the warehouse, grouped by two
of the columns the dashboards use as categories. Records go under
outputs/mosaic/<name>_onboarding/<table> (the model with its attributes) and
outputs/mosaic/<name>/<table> (the metrics and their check), where dashboard runs
find them.

The preview reads the workbook, .env and, when it answers, the local warehouse. It
never contacts Strategy. Applying runs the two existing workers per table:
onboard_mosaic_table, then migrate_onboarded_metrics. Both keep a record per table and
continue from it when run again, and onboarding refuses a table that already has a
model on the configured datasource.
"""

from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import re

ONBOARDING_SUFFIX = "_onboarding"
SERVE_MODE_NAMES = {"in_memory": "in-memory", "connect_live": "live"}
SERVE_MODE_EXPLAINED = {
    "in_memory": "Loaded into Strategy's memory: dashboards are fast and work while the "
    "warehouse is off, but the load takes long for big tables (about 200 rows a second "
    "through SDS).",
    "connect_live": "Queried live: ready in minutes, but every dashboard query goes to the "
    "warehouse, which must be reachable.",
}


def recorded_serve_mode(root, name, table):
    """The mode this table's model was planned with, if it was started."""
    return _read(
        Path(root) / "outputs/mosaic" / (name + ONBOARDING_SUFFIX) / table / "plan.json"
    ).get("serve_mode")


def default_name(source):
    """outputs/mosaic folder name for a workbook, from its file name."""
    slug = re.sub(r"[^a-z0-9]+", "_", Path(source).stem.casefold()).strip("_")
    return slug[:40] or "workbook"


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def category_columns(ir, datasource_id):
    """Columns the workbook's charts on this datasource group by, most used first."""
    from tab2strategy.adapters.translation.zoned_dashboard import chart_shape

    used = Counter()
    for sheet in ir["worksheets"]:
        try:
            _, attribute, _ = chart_shape(sheet)
        except ValueError:
            continue
        if attribute and attribute[1] == datasource_id:
            used[attribute[3]] += 1
    return [column for column, _ in used.most_common()]


def ranked_groups(ir, datasource_id, attributes):
    """Text or date columns to compare numbers by: the charts' categories first."""
    allowed = [a["column"] for a in attributes if a["datatype"] in ("string", "date")]
    ranked = [c for c in category_columns(ir, datasource_id) if c in allowed]
    return ranked + [c for c in allowed if c not in ranked]


def _state(root, name, table):
    base = Path(root) / "outputs/mosaic"
    onboarded = _read(base / (name + ONBOARDING_SUFFIX) / table / "deployment.json")
    checked = _read(base / name / table / "deployment.json")
    if checked.get("reconciliation_passed") and checked.get("published"):
        return "checked"
    if checked:
        return "metrics started"
    if onboarded.get("published"):
        return "model created"
    if onboarded:
        return "model started"
    return "new"


def _covered_elsewhere(root, name, table, datasource):
    """Another folder's checked model for this table on this datasource, if any."""
    for path in (Path(root) / "outputs/mosaic").glob("*/*/deployment.json"):
        if path.parent.parent.name in (name, name + ONBOARDING_SUFFIX):
            continue
        plan = _read(path.with_name("plan.json"))
        state = _read(path)
        if (
            state.get("reconciliation_passed")
            and plan.get("datasource_id") == datasource
            and plan.get("namespace", "") + "." + plan.get("table", "") == table
        ):
            return path.parent.parent.name
    return None


def preview(
    root,
    source,
    *,
    tables=None,
    groups=None,
    name=None,
    settings=None,
    warehouse=None,
    serve_mode=None,
):
    """What applying would create, table by table, without contacting Strategy.

    serve_mode chooses how new models serve data (default in_memory); a model already
    started keeps the mode it was planned with.

    warehouse(table, column) returns how many rows have an empty or missing value in
    that column, or raises OSError when the warehouse cannot be reached.
    """
    from tab2strategy.adapters.strategy.onboarded_metrics import plan_metrics, rule_name
    from tab2strategy.adapters.strategy.operator_translations import find
    from tab2strategy.adapters.tableau.workbook_xml import parse_workbook
    from tab2strategy.adapters.warehouse.databases import registry
    from tab2strategy.adapters.workers.onboard_mosaic_table import make_plan
    from tab2strategy.domain.workbook import normalize

    root, source = Path(root), Path(source)
    settings = settings or {}
    name = name or default_name(source)
    datasource = settings.get("STRATEGY_WAREHOUSE_DATASOURCE_ID") or ""
    database = settings.get("PGDATABASE") or "tab2strategy"
    workbook = normalize(parse_workbook(source))
    ir = asdict(workbook)
    direct = [s for s in workbook.sources if s.table]
    if not direct:
        kinds = sorted({s.connection.get("class") or "unknown" for s in workbook.sources})
        raise ValueError(
            "This workbook reads no warehouse table directly (its data: "
            + ", ".join(kinds)
            + "). Models can be created only from direct PostgreSQL tables."
        )
    wanted = tables or sorted({s.table for s in direct})
    unknown = [t for t in wanted if t not in {s.table for s in direct}]
    if unknown:
        raise ValueError("The workbook does not read " + ", ".join(unknown) + " directly.")
    if groups and len(wanted) != 1:
        raise ValueError("--group applies to one table; add --table to choose it.")
    result = {
        "name": name,
        "source": str(source),
        "datasource_id": datasource,
        "warehouse_checked": warehouse is not None,
        "database": database,
        "imported": database in registry(root),
        "tables": [],
    }
    for table in wanted:
        entry = {
            "table": table,
            "state": _state(root, name, table),
            "folder": f"outputs/mosaic/{name}/{table}",
            "elsewhere": _covered_elsewhere(root, name, table, datasource) if datasource else None,
            "attributes": 0,
            "groups": [],
            "metrics": [],
            "review": [],
            "problem": None,
            "attributes_only": None,
            "notes": [],
        }
        result["tables"].append(entry)
        recorded = recorded_serve_mode(root, name, table)
        entry["serve_mode"] = recorded or serve_mode or "in_memory"
        if recorded and serve_mode and recorded != serve_mode:
            entry["problem"] = (
                f"Its model was started {SERVE_MODE_NAMES[recorded]}; to serve it "
                f"{SERVE_MODE_NAMES[serve_mode]}, use another --folder for a new model."
            )
            continue
        try:
            base = make_plan(
                workbook,
                table,
                datasource or "NOT_SET",
                "My Objects",
                database,
                source.stem.split()[0],
                entry["serve_mode"],
            )
        except ValueError as error:
            entry["problem"] = str(error)
            continue
        entry["attributes"] = len(base["attributes"])
        source_id = next(s.id for s in direct if s.table == table)
        if groups:
            chosen = list(groups)
        else:
            # A column with empty values cannot be compared group by group: skip it.
            chosen, blocked = [], []
            for column in ranked_groups(ir, source_id, base["attributes"]):
                if len(chosen) == 2:
                    break
                if warehouse is not None and result["warehouse_checked"]:
                    try:
                        if warehouse(table, column):
                            blocked.append(column)
                            continue
                    except OSError:
                        result["warehouse_checked"] = False
                chosen.append(column)
            if blocked:
                entry["notes"].append(
                    "Not compared by " + ", ".join(blocked) + ": it has empty values."
                )
        entry["groups"] = chosen
        fake_state = {
            "physical_binding_verified": True,
            "published": True,
            "metrics": [],
            "model_id": None,
            "attributes": base["attributes"],
        }
        try:
            plan = plan_metrics(source, base, fake_state, chosen)
        except ValueError as error:
            # The table and its columns can still be modelled: the metrics wait.
            entry["attributes_only"] = str(error)
            entry["review"] = [
                {
                    "name": e["name"],
                    "tableau": e["source_formula"],
                    "reason": e["reason"],
                    "dimension": e.get("dimension", False),
                }
                for e in getattr(error, "exceptions", ())
            ]
            continue
        entry["metrics"] = [
            {
                "name": m["name"],
                "tableau": m["source_formula"],
                "strategy": m["formula"],
                "rule": rule_name(m["source_formula"].strip())
                or (
                    (
                        "provisional translation "
                        if find(m["source_formula"]).get("provisional")
                        else "translation "
                    )
                    + find(m["source_formula"])["id"]
                ),
            }
            for m in plan["metrics"]
        ]
        entry["review"] = [
            {
                "name": e["name"],
                "tableau": e["source_formula"],
                "reason": e["reason"],
                "dimension": e.get("dimension", False),
            }
            for e in plan["exceptions"]
        ]
    return result


def warehouse_probe(settings):
    """A function telling how many rows have an empty value in a column, or None."""
    try:
        import psycopg
        from psycopg import sql
    except ImportError:
        return None

    def empty_rows(table, column):
        schema, _, name = table.partition(".")
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=settings.get("PGHOST_PORT") or "54329",
                dbname=settings.get("PGDATABASE") or "tab2strategy",
                user="poc_tableau_ro",
                password=settings.get("TABLEAU_READER_PASSWORD", ""),
                connect_timeout=3,
            ) as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                query = sql.SQL(
                    "SELECT COUNT(*) FROM {} WHERE {} IS NULL OR CAST({} AS text) = ''"
                ).format(
                    sql.Identifier(schema, name), sql.Identifier(column), sql.Identifier(column)
                )
                return conn.execute(query).fetchone()[0]
        except psycopg.Error as error:
            raise OSError(str(error)) from error

    return empty_rows


def warehouse_evaluator(settings):
    """A function running one read-only query that returns one value."""
    try:
        import psycopg
    except ImportError as error:
        raise OSError("psycopg is not installed (./dev setup)") from error

    def evaluate(query, params):
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=settings.get("PGHOST_PORT") or "54329",
                dbname=settings.get("PGDATABASE") or "tab2strategy",
                user="poc_tableau_ro",
                password=settings.get("TABLEAU_READER_PASSWORD", ""),
                connect_timeout=3,
            ) as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                return conn.execute(query, params).fetchone()[0]
        except psycopg.Error as error:
            raise OSError(str(error).strip().splitlines()[0]) from error

    return evaluate


def steps(result, source):
    """The worker commands applying runs, per table that still needs them."""
    name = result["name"]
    for entry in result["tables"]:
        if entry["problem"] or entry["state"] == "checked" or entry["elsewhere"]:
            continue
        if entry["attributes_only"] and entry["state"] == "model created":
            continue
        table = entry["table"]
        onboarding = Path("outputs/mosaic") / (name + ONBOARDING_SUFFIX)
        commands = []
        if entry["state"] in ("new", "model started"):
            mode = entry.get("serve_mode", "in_memory")
            commands.append(
                (
                    "onboard_mosaic_table",
                    ["--source", source, "--table", table, "--output", onboarding]
                    + (["--serve-mode", mode] if mode != "in_memory" else []),
                )
            )
        if entry["attributes_only"]:
            yield entry, commands
            continue
        group_args = [x for g in entry["groups"] for x in ("--group", g)]
        commands.append(
            (
                "migrate_onboarded_metrics",
                [
                    "--source",
                    source,
                    "--base-model",
                    onboarding / table,
                    "--output",
                    Path("outputs/mosaic") / name / table,
                    *group_args,
                ],
            )
        )
        yield entry, commands


def _short(formula, limit=110):
    text = " ".join((formula or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _review_lines(entry):
    lines = []
    dimensions = [r for r in entry["review"] if r.get("dimension")]
    for r in entry["review"]:
        if not r.get("dimension"):
            lines.append(f"  ! {r['name']}: {_short(r['tableau'])} — {r['reason']}")
    if [r for r in entry["review"] if not r.get("dimension")]:
        lines.append(
            "  To convert one yourself: ./migrate translate --source WORKBOOK --metric NAME"
        )
    if dimensions:
        lines.append(
            f"  {len(dimensions)} calculated dimension(s), such as labels and buckets, are not "
            "added yet: "
            + ", ".join(r["name"] for r in dimensions[:6])
            + (" …" if len(dimensions) > 6 else "")
        )
    return lines


def preview_lines(result, apply=False):
    """Plain text for the terminal."""
    lines = [
        f"Mosaic models for {Path(result['source']).name} → outputs/mosaic/{result['name']}/",
        "",
    ]
    for entry in result["tables"]:
        state = {
            "new": "to create",
            "model started": "model partly created; applying continues it",
            "model created": "model created; metrics still to add",
            "metrics started": "metrics partly added; applying continues",
            "checked": "done: created and checked",
        }[entry["state"]]
        if entry["elsewhere"] and entry["state"] != "checked":
            lines.append(
                f"{entry['table']}: already in a checked model "
                f"(outputs/mosaic/{entry['elsewhere']}); nothing to create."
            )
            continue
        if entry["attributes_only"] and entry["state"] == "model created":
            state = "done: model created with attributes only; no metric converts yet"
        lines.append(f"{entry['table']}: {state}")
        if entry["problem"]:
            lines.append(f"  ✗ Cannot create: {entry['problem']}")
            lines += _review_lines(entry)
            continue
        if entry["attributes_only"]:
            lines.append(
                f"  {entry['attributes']} columns become attributes. No metrics yet: "
                + entry["attributes_only"][0].lower()
                + entry["attributes_only"][1:].rstrip(".")
                + "."
            )
            lines += _review_lines(entry)
            lines.append("")
            continue
        lines.append(
            f"  {entry['attributes']} columns become attributes. Numbers are compared by "
            + " and ".join(entry["groups"])
            + "."
        )
        mode = entry.get("serve_mode", "in_memory")
        lines.append(f"  Served {SERVE_MODE_NAMES[mode]}. {SERVE_MODE_EXPLAINED[mode]}")
        lines += ["  " + n for n in entry["notes"]]
        for m in entry["metrics"]:
            mine = f" (your {m['rule']})" if "translation " in m["rule"] else ""
            lines.append(f"  ✓ {m['name']}: {_short(m['tableau'])}{mine}")
        lines += _review_lines(entry)
        lines.append("")
    if not result["warehouse_checked"]:
        lines.append(
            "The warehouse did not answer, so the columns were not checked for empty values."
        )
    if not result["datasource_id"] and result.get("imported"):
        lines.append(
            f"The database {result['database']} has no Strategy datasource yet: run "
            "./migrate import-extract --source ORIGINAL.twbx --datasource first."
        )
    elif not result["datasource_id"]:
        lines.append("STRATEGY_WAREHOUSE_DATASOURCE_ID is not set; set it before applying.")
    todo = [
        e
        for e in result["tables"]
        if not e["problem"]
        and e["state"] != "checked"
        and not e["elsewhere"]
        and not (e["attributes_only"] and e["state"] == "model created")
    ]
    if apply:
        return lines
    if todo:
        lines.append(
            "This was a preview; nothing was created. Add --apply to create these models in "
            "the configured Strategy project (it writes to Strategy)."
        )
    else:
        lines.append("Nothing to create.")
    return lines

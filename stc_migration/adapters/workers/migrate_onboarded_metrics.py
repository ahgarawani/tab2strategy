"""Migrate supported calculations into one already published physical-table model."""

import json

from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection
from stc_migration.adapters.strategy.onboarded_metrics import migrate_metrics


def migrate_onboarded_metrics(*, selected_source, base_model, group, output):
    import psycopg

    settings = load_settings()
    conn = connection(settings)
    try:
        with psycopg.connect(
            host="127.0.0.1",
            port=settings.get("PGHOST_PORT", "54329"),
            dbname=settings.get("PGDATABASE", "stc_poc"),
            user="poc_tableau_ro",
            password=settings["TABLEAU_READER_PASSWORD"],
        ) as source:
            source.execute("SET TRANSACTION READ ONLY, ISOLATION LEVEL REPEATABLE READ")
            result = migrate_metrics(
                conn, source, selected_source, base_model, group, output
            )
            print(json.dumps(result, indent=2))
            return 0 if result["passed"] else 1
    finally:
        conn.close()

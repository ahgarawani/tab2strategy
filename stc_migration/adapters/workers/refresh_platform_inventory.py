"""Read Strategy objects and rebuild the local index; no vendor object writes.

Tableau sources remain the configured local Desktop workbook files. This does
not enumerate Tableau Server/Cloud or attest that a workbook executed there.
"""

from stc_migration.adapters.evidence.inventory import DEFAULT_STRATEGY_SNAPSHOT
from stc_migration.workspace import DEFAULT_WORKSPACE
from datetime import datetime, timezone
import json
import sqlite3

ROOT = DEFAULT_WORKSPACE
from stc_migration.adapters.evidence.inventory import Control
from stc_migration.adapters.evidence.run_store import write
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def refresh_platform_inventory(*, clear_events):
    from mstrio.project_objects.dashboard import list_dashboards
    from mstrio.project_objects.mosaic_model import list_mosaic_models

    settings = load_settings()
    conn = connection(settings)
    try:
        dashboards = list_dashboards(conn, to_dictionary=True, limit=None)
        models = list_mosaic_models(conn, to_dictionary=True, limit=None)
    finally:
        conn.close()
    snapshot = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "project_id": settings["STRATEGY_PROJECT_ID"],
        "scope": "Objects visible to the configured Strategy account in its configured project; existence only, no migration acceptance inferred",
        "dashboards": [{"id": x["id"], "name": x["name"]} for x in dashboards],
        "models": [{"id": x["id"], "name": x["name"]} for x in models],
    }
    config_path = ROOT / "config/migration_inventory.json"
    config = json.loads(config_path.read_text())
    control = Control(ROOT)
    try:
        backup = (
            ROOT
            / "outputs/control/backups"
            / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        )
        backup.mkdir(parents=True)
        with sqlite3.connect(backup / "state.sqlite") as destination:
            control.db.backup(destination)
        write(backup / "migration_inventory.json", config)
        snapshot_path = ROOT / config.get("strategy_snapshot", DEFAULT_STRATEGY_SNAPSHOT)
        if snapshot_path.exists():
            write(
                backup / "strategy-live-inventory.json",
                json.loads(snapshot_path.read_text()),
            )
        write(snapshot_path, snapshot)
        # The tracked config is left alone: sync finds the snapshot at its default path.
        # Clear only the rebuildable event log. Sync itself adds one new event.
        with control.db:
            if clear_events:
                control.db.execute("DELETE FROM events")
            summary = control.sync()
        print(
            json.dumps(
                {
                    "strategy_dashboards": len(dashboards),
                    "strategy_models": len(models),
                    "checked_at": snapshot["checked_at"],
                    "backup": str(backup),
                    "tableau_scope": "Configured local Desktop workbook files; no Server/Cloud discovery",
                    "inventory": summary,
                },
                indent=2,
            )
        )
    finally:
        control.close()

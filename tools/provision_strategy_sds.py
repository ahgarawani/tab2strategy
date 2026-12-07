"""Provision the POC cloud datasource; actual warehouse secrets remain in SDS."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stc_migration.adapters.strategy.datasource import SDSPostgres, provision
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def main():
    settings = load_settings()
    config = SDSPostgres(
        agent_id=settings["STRATEGY_SDS_AGENT_ID"],
        agent_name=settings["STRATEGY_SDS_AGENT_NAME"],
        database=settings.get("PGDATABASE", "stc_poc"),
    )
    out = ROOT / "outputs/sds"
    out.mkdir(parents=True, exist_ok=True)
    (out / "datasource_plan.json").write_text(json.dumps(config.datasource_body(), indent=2) + "\n")
    conn = connection(settings)
    try:
        result = provision(conn, config)
        require_id = result["datasource_id"]
        from stc_migration.adapters.strategy.model import GUID

        if not GUID.fullmatch(require_id):
            raise ValueError("Unexpected datasource ID")
        (out / "datasource_provision.json").write_text(json.dumps(result, indent=2) + "\n")
        # Keep this generated binding in ignored local settings for subsequent steps.
        env = ROOT / ".env"
        lines = env.read_text().splitlines()
        key = "STRATEGY_WAREHOUSE_DATASOURCE_ID"
        matches = [i for i, line in enumerate(lines) if line.startswith(key + "=")]
        if len(matches) > 1:
            raise ValueError("Duplicate datasource binding keys in .env")
        if matches:
            lines[matches[0]] = key + "=" + require_id
        else:
            lines.append(key + "=" + require_id)
        env.write_text("\n".join(lines) + "\n")
        env.chmod(0o600)
        print(json.dumps(result, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()

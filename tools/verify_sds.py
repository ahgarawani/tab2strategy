"""Read-only local SDS deployment checks; not a cloud-to-warehouse query test."""

import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tab2strategy.adapters.strategy.settings import worker_settings as load_settings
from tab2strategy.adapters.strategy.sdk import library_base
from tab2strategy.adapters.strategy.settings import credentials

# The agent's container: SDS_DOCKER_PROJECT plus -agent, as docker-compose.sds.yml names it.
AGENT = (credentials(ROOT).get("SDS_DOCKER_PROJECT") or "t2s-sds") + "-agent"


def docker(*args, env=None):
    result = subprocess.run(["docker", *args], env=env, capture_output=True, text=True)
    if result.returncode:
        # Omit output: SDK/database errors can include connection details.
        raise RuntimeError("Docker check failed")
    return result.stdout


def main():
    settings = load_settings()
    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Local SDS service and network checks; no vendor query execution claim",
        "checks": {},
        "cloud_registration_verified": False,
        "strategy_warehouse_query_verified": False,
    }
    checks = report["checks"]
    info = json.loads(docker("inspect", AGENT))[0]
    checks["container"] = {
        k: info["State"][k] for k in ("Status", "Running", "OOMKilled", "ExitCode")
    }
    checks["container"]["image_id"] = info["Image"]
    bindings = info["HostConfig"]["PortBindings"] or {}
    checks["loopback_bindings_only"] = all(
        p["HostIp"] == "127.0.0.1" for values in bindings.values() for p in values
    )
    response = requests.get("http://127.0.0.1:8080/", timeout=15)
    checks["web_http_status"] = response.status_code
    libraries = requests.get("http://127.0.0.1:8080/api/libraries", timeout=15)
    libraries.raise_for_status()
    target_url = library_base(settings["STRATEGY_LIBRARY_URL"])
    matching = [lib for lib in libraries.json() if lib.get("url", "").rstrip("/") == target_url]
    checks["target_registration"] = [
        {
            "id": lib["id"],
            "name": lib["name"],
            "command_channel_status": lib.get("commandSocket", {}).get("status"),
        }
        for lib in matching
    ]
    report["cloud_registration_verified"] = any(
        lib.get("commandSocket", {}).get("status") == "CONNECTED" for lib in matching
    )
    sql = (
        "SELECT current_user, count(*), "
        "has_table_privilege(current_user,'public_data.nyc311','INSERT'), "
        "has_table_privilege(current_user,'public_data.nyc311','UPDATE'), "
        "has_table_privilege(current_user,'public_data.nyc311','DELETE') "
        "FROM public_data.nyc311"
    )
    env = dict(settings)
    env["PGPASSWORD"] = settings["STRATEGY_READER_PASSWORD"]
    # The temporary psql client shares SDS's network namespace. This tests
    # connectivity/reader permissions, not execution through SDS's own driver.
    value = (
        docker(
            "run",
            "--rm",
            "--network",
            "container:" + AGENT,
            "-e",
            "PGPASSWORD",
            "postgres:16-alpine",
            "psql",
            "-h",
            "warehouse",
            "-U",
            "poc_strategy_ro",
            "-d",
            settings.get("PGDATABASE", "tab2strategy"),
            "-v",
            "ON_ERROR_STOP=1",
            "-tAc",
            sql,
            env=env,
        )
        .strip()
        .split("|")
    )
    checks["warehouse_from_sds_network"] = {
        "reader": value[0],
        "rows": int(value[1]),
        "insert_allowed": value[2] == "t",
        "update_allowed": value[3] == "t",
        "delete_allowed": value[4] == "t",
    }
    url = library_base(settings["STRATEGY_LIBRARY_URL"]) + "/api/status"
    status = docker(
        "exec",
        AGENT,
        "curl",
        "--silent",
        "--show-error",
        "--fail",
        "--max-time",
        "30",
        url,
    )
    checks["cloud_status_from_sds"] = json.loads(status)
    report["local_checks_passed"] = (
        checks["container"]["Running"]
        and not checks["container"]["OOMKilled"]
        and checks["loopback_bindings_only"]
        and response.status_code == 200
        and value == ["poc_strategy_ro", "1000000", "f", "f", "f"]
    )
    out = ROOT / "outputs/sds"
    out.mkdir(parents=True, exist_ok=True)
    (out / "local_checks.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not report["local_checks_passed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

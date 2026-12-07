"""Read deployed Strategy capabilities without persisting secrets or object changes."""

from stc_migration.workspace import DEFAULT_WORKSPACE
import json
import re

ROOT = DEFAULT_WORKSPACE
from stc_migration.adapters.strategy.settings import load_settings as load_worker_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def load_settings():
    return load_worker_settings(ROOT)


def relevant_flags(data, path=""):
    flags = []
    if isinstance(data, dict):
        for key, value in data.items():
            here = path + "." + key
            if re.search("gateway|dgs|sds", key, re.I):
                flags.append(
                    {
                        "key": here,
                        "value": (
                            value
                            if isinstance(value, bool)
                            else "<" + type(value).__name__ + ">"
                        ),
                    }
                )
            flags += relevant_flags(value, here)
    elif isinstance(data, list):
        for value in data:
            flags += relevant_flags(value, path + "[]")
    return flags


def summarize(endpoint, data):
    if endpoint == "/api/admin/restServerSettings":
        return {"gateway_related_settings": relevant_flags(data)}
    if endpoint == "/api/gateways":
        items = list(data.get("gateways", {}).values())
    elif isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = next((v for k, v in data.items() if isinstance(v, list)), [])
    else:
        items = []
    result = {
        "response_shape": type(data).__name__,
        "top_level_keys": list(data) if isinstance(data, dict) else None,
        "items": [
            {
                "id": x.get("id"),
                "name": x.get("name"),
                "type": x.get("type"),
                "database_type": x.get("dbType"),
            }
            for x in items
            if isinstance(x, dict)
        ],
    }
    # Folder ID is needed for a controlled model-authoring probe, but no user details.
    if isinstance(data, dict):
        result["id"] = data.get("id")
    return result


def strategy_preflight():
    settings = load_settings()
    conn = connection(settings)
    endpoints = [
        "/api/datasources",
        "/api/gateways",
        "/api/sessions/privileges",
        "/api/folders/myPersonalObjects",
        "/api/admin/restServerSettings",
    ]
    report = {"scope": "read-only preflight; no target object writes", "results": {}}
    try:
        for endpoint in endpoints:
            response = conn.get(endpoint=endpoint)
            item = {"status": response.status_code}
            if response.ok:
                item.update(summarize(endpoint, response.json()))
            else:
                try:
                    item["error_code"] = response.json().get("code")
                except ValueError:
                    pass
            report["results"][endpoint] = item
    finally:
        conn.close()
    out = ROOT / "outputs/strategy_discovery/preflight.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))

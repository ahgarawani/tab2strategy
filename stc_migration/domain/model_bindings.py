"""Match complete physical table sets within a single configured datasource."""

import re

GUID = re.compile(r"[0-9A-Fa-f]{32}\Z")


def matching_models(inventory, datasource_id, tables):
    if not datasource_id or not GUID.fullmatch(datasource_id) or not tables:
        return []
    candidates = {}
    for item in inventory:
        if item["datasource_id"] == datasource_id.upper():
            candidates.setdefault(item["model_id"], set()).add(item["physical_table"])
    return sorted(
        model for model, physical_tables in candidates.items() if set(tables) <= physical_tables
    )

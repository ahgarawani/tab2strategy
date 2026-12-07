"""Read existing Mosaic physical bindings without creating a changeset."""

import json

from stc_migration.domain.model_bindings import matching_models
from stc_migration.adapters.strategy.model import GUID, require


def direct_table_binding(table):
    physical = table.get("physicalTable") or {}
    pipeline = physical.get("pipeline")
    if isinstance(pipeline, str):
        pipeline = json.loads(pipeline)
    children = (pipeline or {}).get("rootTable", {}).get("children", [])
    if len(children) != 1:
        return None
    source = children[0].get("importSource") or {}
    if source.get("type") != "single_table" or source.get("filterString") or source.get("sql"):
        return None
    datasource, namespace, name = (
        source.get(key) for key in ("dataSourceId", "namespace", "tableName")
    )
    return (
        (datasource.upper(), f"{namespace}.{name}") if datasource and namespace and name else None
    )


def inventory_bindings(connection, models):
    """Return model tables and whether an exact direct physical binding is visible."""
    inventory = []
    for model in models:
        model_id = model["id"]
        if not GUID.fullmatch(model_id):
            raise ValueError("Invalid Mosaic model ID in project inventory")
        endpoint = "/api/model/dataModels/" + model_id + "/tables"
        listing = require(
            connection.get(endpoint=endpoint, params={"offset": 0, "limit": -1}), {200}
        ).json()
        if len(listing["tables"]) != listing["total"]:
            raise ValueError("Mosaic table inventory is incomplete")
        for item in listing["tables"]:
            table_id = item.get("information", {}).get("objectId")
            if not table_id or not GUID.fullmatch(table_id):
                raise ValueError("Mosaic table inventory omitted its object ID")
            detail = require(connection.get(endpoint=endpoint + "/" + table_id), {200}).json()
            binding = direct_table_binding(detail)
            inventory.append(
                {
                    "model_id": model_id,
                    "model_name": model["name"],
                    "table_id": table_id,
                    "logical_name": item["information"].get("name"),
                    "datasource_id": binding[0] if binding else None,
                    "physical_table": binding[1] if binding else None,
                }
            )
    return inventory


def discover(settings):
    from stc_migration.adapters.strategy.sdk import connect
    from mstrio.project_objects.mosaic_model import list_mosaic_models

    connection = connect(settings)
    try:
        models = list_mosaic_models(connection, to_dictionary=True, limit=None)
        return len(models), inventory_bindings(connection, models)
    finally:
        connection.close()

"""Evidence checks for public dashboard template experiments.

Cloning a chart definition is not field rebinding or de novo chart authoring.
Keep these claims separate and reject definitions retaining another dataset.
"""

from collections import Counter


def visual_signature(definition):
    return [
        (ci, pi, v["name"], v["visualizationType"])
        for ci, chapter in enumerate(definition["chapters"])
        for pi, page in enumerate(chapter["pages"])
        for v in page.get("visualizations", [])
    ]


def verify_template_structure(source, target, expected_datasets):
    expected = set(expected_datasets)
    actual = [d["id"] for d in target["datasets"]]
    if not expected or len(actual) != len(set(actual)) or set(actual) != expected:
        raise ValueError("Template retains unexpected datasets or omits requested datasets")
    source_signature, target_signature = visual_signature(source), visual_signature(target)
    if not source_signature or Counter(source_signature) != Counter(target_signature):
        raise ValueError("Template chart types, names or chapter/page placement changed")
    if any(c.get("filters") for c in source["chapters"] + target["chapters"]):
        raise ValueError("Template filters require a separate semantic contract")
    return {
        "chart_count": len(target_signature),
        "chart_structure_preserved": True,
        "dataset_ids_verified": sorted(expected),
        "field_rebinding_verified": False,
        "coordinates_verified": False,
        "de_novo_authoring_verified": False,
    }


def audit_public_contract(spec):
    schemas = spec["components"]["schemas"]
    report = schemas["ms-ReportForPOST"]["properties"]
    grid = schemas["ms-Grid"]["properties"]
    return {
        "public_path_count": len(spec["paths"]),
        "report_create_properties": sorted(report),
        "report_grid_properties": sorted(grid),
        "draft_template_properties": sorted(schemas["DraftDossierCreationInfo"]["properties"]),
        "dataset_patch_operations": schemas["DatasetPatchOperation"]["properties"]["op"]["enum"],
        "dataset_patch_value_schema": schemas["DatasetPatchOperation"]["properties"]["value"],
        "graph_authoring_in_report_create_contract": any(
            "graph" in key.lower() or "chart" in key.lower() for key in (*report, *grid)
        ),
        "conclusion_scope": "Inspected release contract only; other SDKs are not ruled out",
    }

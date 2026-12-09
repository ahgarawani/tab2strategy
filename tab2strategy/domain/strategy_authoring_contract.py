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

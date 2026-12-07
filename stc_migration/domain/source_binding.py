"""Find the physical table a Mosaic dashboard's numbers can be checked against."""


def reference_source(ir, plan):
    """Physical comparison source, never a replacement for the bound model."""
    if (
        plan.get("target_mode") != "mosaic"
        or plan.get("consumes_mosaic_model") is not True
        or ir["source_sha256"] != plan["source_sha256"]
        or len(ir["sources"]) != 1
    ):
        raise ValueError("A matching single-source Mosaic visual IR is required")
    namespace, table = ir["sources"][0]["table"].split(".")
    return {"namespace": namespace, "table": table}

"""Connect the qualified shared-model authoring route to the run workspace."""

from hashlib import sha256
import json
from pathlib import Path
import shutil

from stc_migration.adapters.translation.mixed_dashboard import plan_mixed_dashboard
from stc_migration.adapters.strategy.mosaic_extension import plan_extension


def read_json(path):
    return json.loads(Path(path).read_text())


def fingerprint(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def preview_mixed(pipeline, source, ir, dashboard, name, profile_path):
    profile = read_json(profile_path)
    base = pipeline.path(profile["base_model"])
    prior = pipeline.path(profile["previous_extension"])
    semantic, _ = plan_extension(
        source,
        read_json(base / "plan.json"),
        read_json(base / "deployment.json"),
        read_json(prior / "deployment.json"),
    )
    planned_state = dict(
        semantic,
        published=True,
        reconciliation_passed=True,
        metrics=[dict(metric, id=metric["id"] or "0" * 32) for metric in semantic["metrics"]],
    )
    visual = plan_mixed_dashboard(source, ir, planned_state, dashboard, "0" * 32, name)
    manifest = read_json(pipeline.path(profile["tableau_manifest"]))
    if manifest["source_sha256"] != ir["source_sha256"] or set(manifest["exports"]) != {
        m["name"] for m in visual["metrics"]
    }:
        raise ValueError(
            "Mixed Tableau exports must match the exact source revision and all chart metrics"
        )
    grains = profile["grains"]
    if (
        len(grains) < 2
        or len(set(grains)) != len(grains)
        or grains[0] != visual["attribute"]["column"]
        or not set(grains) <= {a["column"] for a in semantic["attributes"]}
    ):
        raise ValueError(
            "Mixed profile requires distinct mapped validation grains with the chart grain first"
        )
    queries = pipeline.path(profile["reference_sql_file"]).read_text().split(";")
    if sum(bool(query.strip()) for query in queries) != len(grains):
        raise ValueError("Mixed profile requires one SQL statement per validation grain")
    return semantic, visual


def attach_mixed_profile(pipeline, folder, spec, path):
    profile = read_json(path)
    directory = folder / "source"
    inputs = []

    def pin(original, snapshot=None):
        if snapshot:
            shutil.copyfile(original, snapshot)
        else:
            snapshot = original
        inputs.append(
            {"original": str(original), "snapshot": str(snapshot), "sha256": fingerprint(snapshot)}
        )
        return str(snapshot)

    for field in ("base_model", "previous_extension"):
        original = pipeline.path(profile[field])
        profile[field] = str(original)
        for filename in ("plan.json", "deployment.json"):
            pin(original / filename)
        for definition in original.glob("*.json"):
            if definition.name not in ("plan.json", "deployment.json"):
                pin(definition)
    profile["reference_sql_file"] = pin(
        pipeline.path(profile["reference_sql_file"]), directory / "reference.sql"
    )
    manifest_path = pipeline.path(profile["tableau_manifest"])
    manifest = read_json(manifest_path)
    for index, entry in enumerate(manifest["exports"].values()):
        original = manifest_path.parent / entry["path"]
        if fingerprint(original) != entry["sha256"]:
            raise ValueError("A Tableau reference differs from its manifest fingerprint")
        entry["path"] = pin(original, directory / f"tableau_reference_{index}.tsv")
    snapshot = directory / "tableau_manifest.json"
    snapshot.write_text(json.dumps(manifest, indent=2) + "\n")
    pin(snapshot)
    profile["tableau_manifest"] = str(snapshot)
    target = directory / "validation.json"
    target.write_text(json.dumps(profile, indent=2) + "\n")
    spec.update(
        validation=str(target), validation_sha256=fingerprint(target), validation_inputs=inputs
    )


def mixed_commands(folder, spec, script):
    profile = read_json(spec["validation"])
    model, target = folder / "model", folder / "dashboard"
    source = spec["source_snapshot"]
    common = [
        "--model",
        model,
        "--dashboard",
        target,
        "--references",
        profile["reference_sql_file"],
    ]
    grains = [value for grain in profile["grains"] for value in ("--grain", grain)]
    return {
        "model": script(
            "extend_mosaic.py",
            "--source",
            source,
            "--existing",
            profile["base_model"],
            "--previous-extension",
            profile["previous_extension"],
            "--output",
            model,
            "--commit",
        ),
        "model-check": script("qualify_mixed_dashboard.py", "model-check", *common, *grains),
        "dashboard": script(
            "qualify_mixed_dashboard.py",
            "build",
            *common,
            "--source",
            source,
            "--name",
            spec["dashboard"],
            "--target-name",
            spec["target_name"],
        ),
        "visual": script("author_visual_dashboard.py", "--dashboard", target),
        "dashboard-check": script(
            "qualify_mixed_dashboard.py",
            "chart-check",
            *common,
            "--tableau-manifest",
            profile["tableau_manifest"],
            *(["--publish"] if spec["publish_to_library"] else []),
        ),
    }

"""Compile source previews and build worker commands for supported routes."""

from hashlib import sha256
import json
import sys
from stc_migration.adapters.translation.dashboard_translation import (
    plan_dashboard,
    plan_visual_dashboard,
)
from stc_migration.adapters.strategy.deploy import plan_model
from stc_migration.domain.errors import PipelineError


def preview_dashboard(source, dashboard, route, target_name, worksheet=None):
    """Compile an executable route's offline preview with unresolved target IDs."""
    if route == "sql":
        visual, _ = plan_dashboard(source, dashboard, "0" * 32, "0" * 32, target_name)
        return visual, None, worksheet
    if route != "mosaic":
        raise PipelineError("Choose mosaic or sql for a preview without a validation profile.")

    visual, _ = plan_visual_dashboard(source, dashboard, "0" * 32, "0" * 32, target_name)
    if len(visual["charts"]) != 1 or visual.get("fixed_filters"):
        raise PipelineError(
            "The Mosaic route currently supports one unfiltered native bar. Select a supported dashboard; there is no automatic SQL fallback."
        )
    chart = visual["charts"][0]
    if chart["visualization"] != "horizontal_bar":
        raise PipelineError("The current Mosaic consumer requires a horizontal bar.")
    if worksheet is not None and worksheet != chart["source_worksheet"]:
        raise PipelineError("The worksheet must be the selected dashboard's single chart.")

    semantic = plan_model(source, "0" * 32, "0" * 32, serve_mode="in_memory")
    if chart["metric_source_id"] not in {m["source_id"] for m in semantic["metrics"]}:
        raise PipelineError(
            "This visual has no qualified cached Mosaic metric. Cached physical text-key COUNT is supported; unsupported rules require review."
        )
    visual.update(
        target_mode="mosaic",
        consumes_mosaic_model=True,
        required_binding="published_mosaic_model",
        model_id=None,
        source_sql=None,
    )
    visual["limitations"] = [
        "Offline source contract only; target IDs are resolved during deployment.",
        "Qualified cached Mosaic single bar; no SQL fallback. Full visual/functional/security parity is not established.",
    ]
    visual.pop("plan_sha256", None)
    visual.pop("name", None)
    visual["plan_sha256"] = sha256(json.dumps(visual, sort_keys=True).encode()).hexdigest()
    visual["name"] = target_name + " " + visual["plan_sha256"][:8]
    return visual, semantic, chart["source_worksheet"]


def worker_command(name, *arguments, unbuffered=False):
    """Build the command line that runs a stage worker in a new Python process.

    Workers live in stc_migration/interfaces/commands/. `name` may keep a
    historical .py suffix; it is removed.
    """
    module = "stc_migration.interfaces.commands." + name.removesuffix(".py")
    return [sys.executable, *(["-u"] if unbuffered else []), "-m", module, *map(str, arguments)]


def stage_commands(root, folder, spec):
    """Return {stage key: worker command} for a run, based on its frozen spec.

    The mosaic route reuses the model and builds the dashboard on it; the sql
    route builds the dashboard from report SQL; the mixed route has its own
    commands in mixed_workflow.py.
    """
    script = worker_command
    model = folder / "model"
    target = folder / "dashboard"
    source = spec["source_snapshot"]
    if spec["route"] == "mixed":
        from stc_migration.adapters.execution.mixed_workflow import mixed_commands

        return mixed_commands(folder, spec, script)
    commands = {
        "model": script(
            "deploy_mosaic.py",
            "--path",
            source,
            "--output",
            model,
            "--serve-mode",
            "in_memory",
            "--commit",
            "--require-existing-model",
        ),
        "model-check": script(
            "reconcile_mosaic.py", "--deployment", model, "--config", spec["validation"]
        ),
        "visual": script("author_visual_dashboard.py", "--dashboard", target),
        "dashboard-check": script(
            "reconcile_dashboard.py",
            "--dashboard",
            target,
            "--config",
            spec["validation"],
            "--charts",
        ),
    }
    if spec["publish_to_library"]:
        commands["dashboard-check"].append("--publish-to-own-library")
    if spec["preserve_colors"]:
        commands["visual"].append("--preserve-mark-colors")
    if spec["route"] == "mosaic":
        commands["dashboard"] = script(
            "deploy_mosaic_visual.py",
            "--deployment",
            model,
            "--worksheet",
            spec["worksheet"],
            "--source-dashboard",
            spec["dashboard"],
            "--target-name",
            spec["target_name"],
            "--output",
            target,
            "--commit",
        )
    else:
        commands["dashboard"] = script(
            "deploy_visual_dashboard.py",
            "--path",
            source,
            "--dashboard",
            spec["dashboard"],
            "--target-name",
            spec["target_name"],
            "--output",
            target,
            "--commit",
        )
    return commands

"""Composition root for a migration run in a local workspace."""

from stc_migration.application.pipeline import MigrationPipeline
from stc_migration.application.ports import MigrationPorts
from stc_migration.adapters.evidence import run_store
from stc_migration.adapters.strategy.settings import credentials
from stc_migration.adapters.execution.stage_plans import preview_dashboard, stage_commands
from stc_migration.adapters.execution.process import run_process
from stc_migration.adapters.strategy.sdk import library_base
from stc_migration.adapters.translation.semantic_compiler import run as extract
from stc_migration.adapters.strategy.deploy import plan_model
from stc_migration.adapters.execution.mixed_workflow import preview_mixed, attach_mixed_profile
from stc_migration.application.pipeline_debug import Debugger as PipelineDebugger
from stc_migration.adapters.evidence.inventory import Control


class Pipeline(MigrationPipeline):
    """The migration workflow wired to the real adapters: run files on disk,
    settings from .env, the Tableau extractor, Strategy planning and stage
    workers started as separate processes.
    """

    def __init__(self, root, console, runner=None):
        ports = MigrationPorts(
            store=run_store,
            credentials=credentials,
            library_base=library_base,
            extract=extract,
            plan_model=plan_model,
            preview_dashboard=preview_dashboard,
            preview_mixed=preview_mixed,
            attach_mixed_profile=attach_mixed_profile,
            stage_commands=stage_commands,
            execute=run_process,
        )
        super().__init__(root, console, ports, runner)


class Debugger(PipelineDebugger):
    """The stage debugger wired to the real estate inventory."""

    def __init__(self, pipeline):
        super().__init__(pipeline, Control)

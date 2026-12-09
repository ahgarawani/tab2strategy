"""Composition root for a migration run in a local workspace."""

from tab2strategy.application.pipeline import MigrationPipeline
from tab2strategy.application.ports import MigrationPorts
from tab2strategy.adapters.evidence import run_store
from tab2strategy.adapters.strategy.settings import credentials
from tab2strategy.adapters.execution.stage_plans import preview_dashboard, stage_commands
from tab2strategy.adapters.execution.process import run_process
from tab2strategy.adapters.strategy.sdk import library_base
from tab2strategy.adapters.translation.semantic_compiler import run as extract
from tab2strategy.adapters.strategy.deploy import plan_model
from tab2strategy.adapters.execution.mixed_workflow import preview_mixed, attach_mixed_profile
from tab2strategy.application.pipeline_debug import Debugger as PipelineDebugger
from tab2strategy.adapters.evidence.inventory import Control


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

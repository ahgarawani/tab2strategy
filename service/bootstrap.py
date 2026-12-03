"""Composition root for a migration run in a local workspace."""

from .application.pipeline import MigrationPipeline
from .application.ports import MigrationPorts
from .adapters import run_store
from .adapters.settings import credentials
from .adapters.stage_plans import preview_dashboard, stage_commands
from .adapters.process import run_process
from service.adapters.strategy_sdk import library_base
from service.adapters.migration import run as extract
from service.adapters.strategy_deploy import plan_model
from service.adapters.mixed_workflow import preview_mixed, attach_mixed_profile
from service.application.pipeline_debug import Debugger as PipelineDebugger
from service.adapters.migration_control import Control


class Pipeline(MigrationPipeline):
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
    def __init__(self, pipeline):
        super().__init__(pipeline, Control)

"""Wire the zoned dashboard workflow to the local workspace and Strategy."""

from tab2strategy.adapters.execution.stage_plans import worker_command
from tab2strategy.adapters.strategy.library_ui import check_browser
from tab2strategy.adapters.tableau.workbook_xml import parse_workbook
from tab2strategy.adapters.execution.zoned_target import (
    create_verified_dashboard,
    model_bindings,
    compile_zones,
)
from tab2strategy.application.zoned_workflow import STEPS, STAGE_SECONDS, plan_objects, folder_for
from tab2strategy.application import zoned_workflow


def plan_zoned(pipeline, source, dashboard, name, *, worksheet=None, partial=False):
    return zoned_workflow.plan_zoned(
        pipeline,
        source,
        dashboard,
        name,
        parse_workbook=parse_workbook,
        model_bindings=model_bindings,
        compile_zones=compile_zones,
        worksheet=worksheet,
        partial=partial,
    )


def run_zoned(pipeline, name):
    return zoned_workflow.run_zoned(
        pipeline,
        name,
        check_browser=check_browser,
        create_verified_dashboard=create_verified_dashboard,
        worker_command=worker_command,
    )

"""Configure offline workbook inspection."""

from stc_migration.adapters.execution.stage_plans import preview_dashboard
from stc_migration.adapters.tableau.workbook_xml import (
    MAX_TWB_BYTES,
    MAX_TWBX_BYTES,
    parse_workbook,
)
from stc_migration.adapters.evidence.run_store import digest
from stc_migration.application import workbook_assessment as assessment
from stc_migration.application.workbook_assessment import desktop_worksheet_names


def assess_route(source, dashboard, route):
    return assessment.assess_route(source, dashboard, route, preview_dashboard)


def assess_workbook(source, dashboard=None):
    return assessment.assess_workbook(
        source,
        dashboard,
        parse_workbook=parse_workbook,
        digest=digest,
        preview_dashboard=preview_dashboard,
        max_twb=MAX_TWB_BYTES,
        max_twbx=MAX_TWBX_BYTES,
    )

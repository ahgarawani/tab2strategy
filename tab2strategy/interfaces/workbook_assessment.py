"""Configure offline workbook inspection."""

from tab2strategy.adapters.execution.stage_plans import preview_dashboard
from tab2strategy.adapters.tableau.workbook_xml import (
    MAX_TWB_BYTES,
    MAX_TWBX_BYTES,
    parse_workbook,
)
from tab2strategy.adapters.evidence.run_store import digest
from tab2strategy.application import workbook_assessment as assessment
from tab2strategy.application.workbook_assessment import desktop_worksheet_names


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

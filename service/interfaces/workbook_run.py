"""Configure workbook migration with local Tableau input and live model discovery."""
from service.adapters.mosaic_bindings import discover
from service.adapters.settings import credentials
from service.adapters.tableau_xml import parse_workbook
from service.application.workbook_run import (
    dashboard_sources, prepare_dashboard, execute_dashboard, record_visual_limits,
    record_semantic_evidence, run_workbook as migrate_workbook,
)


def run_workbook(pipeline, source, name, profiles=None, semantic_evidence=None):
    return migrate_workbook(pipeline, source, name, profiles, semantic_evidence,
                            parse_workbook=parse_workbook, credentials=credentials, discover=discover)

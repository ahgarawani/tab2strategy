"""Configure workbook migration with local Tableau input and live model discovery."""

from stc_migration.adapters.strategy.mosaic_bindings import discover
from stc_migration.adapters.strategy.settings import credentials
from stc_migration.adapters.tableau.workbook_xml import parse_workbook
from stc_migration.application.workbook_run import (
    dashboard_sources,
    prepare_dashboard,
    execute_dashboard,
    record_visual_limits,
    record_semantic_evidence,
    run_workbook as migrate_workbook,
)


def run_workbook(pipeline, source, name, profiles=None, semantic_evidence=None):
    return migrate_workbook(
        pipeline,
        source,
        name,
        profiles,
        semantic_evidence,
        parse_workbook=parse_workbook,
        credentials=credentials,
        discover=discover,
    )

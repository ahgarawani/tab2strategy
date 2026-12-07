"""Concrete Strategy IO adapters for model and dashboard reconciliation."""

from pathlib import Path
from typing import Any, Callable, Mapping


def fetch_model(conn, state, key, out_dir):
    from stc_migration.adapters.strategy.query import query_model

    try:
        return query_model(conn, state, key, out_dir)
    finally:
        conn.close()


class DashboardStrategyAdapter:
    """Strategy adapter for querying and publishing native grid/bar dashboards."""

    def __init__(
        self,
        connection_factory: Callable[[], Any],
        settings: Mapping[str, str] | None = None,
    ):
        self.connection_factory = connection_factory
        self.settings = settings or {}

    def query_dashboard(
        self,
        dashboard_dir: Path | str,
        plan: dict,
        key: str,
        charts: bool = False,
    ) -> tuple[Any, Any]:
        from stc_migration.adapters.strategy.dashboard import GridDeployment

        conn = self.connection_factory()
        try:
            worker = GridDeployment(conn, plan, Path(dashboard_dir))
            if charts:
                from stc_migration.adapters.strategy.visual_validation import query_charts

                frame = query_charts(worker, key)
            else:
                from stc_migration.adapters.strategy.query import canonical_frame

                result = worker.verify()
                frame = canonical_frame(
                    result,
                    worker.state["report_attribute"],
                    worker.state["report_metrics"],
                    key,
                )
            return frame, worker
        finally:
            conn.close()

    def publish(self, worker):
        from mstrio.project_objects.dashboard import Dashboard
        from stc_migration.adapters.strategy.sdk import library_base

        conn = self.connection_factory()
        try:
            dashboard_id = worker.state["dashboard_id"]
            Dashboard(conn, id=dashboard_id).publish()
            worker.state["own_library_published"] = True
            library_url = (
                library_base(self.settings["STRATEGY_LIBRARY_URL"])
                + "/app/"
                + self.settings["STRATEGY_PROJECT_ID"]
                + "/"
                + dashboard_id
            )
            worker.state["library_url"] = library_url
            worker.checkpoint()
        finally:
            conn.close()

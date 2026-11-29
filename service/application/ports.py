"""External operations required by the reconciliation use cases."""

from pathlib import Path
from typing import Any, Callable, Protocol

WarehouseQuery = Callable[[str], list[dict]]
ModelQuery = Callable[[dict, str, Path], Any]


class DashboardJournal(Protocol):
    state: dict

    def save(self, path: str, value: dict) -> None: ...
    def checkpoint(self) -> None: ...


class DashboardGateway(Protocol):
    def query_dashboard(
        self, dashboard_dir: Path, plan: dict, key: str, charts: bool
    ) -> tuple[Any, DashboardJournal]: ...

    def publish(self, worker: DashboardJournal) -> None: ...

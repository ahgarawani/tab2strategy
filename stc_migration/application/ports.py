"""External operations used by migration and reconciliation."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, ContextManager, Protocol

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


class RunStore(Protocol):
    def read(self, path: Path) -> Any: ...
    def write(self, path: Path, value: Any) -> None: ...
    def digest(self, path: Path) -> str: ...
    def locked(self, folder: Path) -> ContextManager: ...
    def now(self) -> str: ...


class ModelPlanner(Protocol):
    def __call__(
        self, source_path, datasource_id, folder_id, *, serve_mode: str
    ) -> dict: ...


class WorkspacePaths(Protocol):
    def path(self, value: Path | str) -> Path: ...


class StageExecutor(Protocol):
    def __call__(
        self,
        command: list[str],
        log: Path,
        progress: Callable[[str], None],
        *,
        cwd: Path,
        redact: Callable[[str], str],
    ) -> int: ...


@dataclass(frozen=True)
class MigrationPorts:
    store: RunStore
    credentials: Callable[[Path], dict]
    library_base: Callable[[str], str]
    extract: Callable[[Path, Path, str], dict]
    plan_model: ModelPlanner
    preview_dashboard: Callable[[Path, str, str, str, str | None], tuple]
    preview_mixed: Callable[[WorkspacePaths, Path, dict, str, str, Path], tuple]
    attach_mixed_profile: Callable[[WorkspacePaths, Path, dict, Path], None]
    stage_commands: Callable[[Path, Path, dict], dict[str, list[str]]]
    execute: StageExecutor

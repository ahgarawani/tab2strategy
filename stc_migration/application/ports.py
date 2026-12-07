"""External operations used by migration and reconciliation."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, ContextManager, Protocol

WarehouseQuery = Callable[[str], list[dict]]
ModelQuery = Callable[[dict, str, Path], Any]


class DashboardJournal(Protocol):
    """The record a dashboard worker keeps: `state` is saved by `checkpoint()`, and
    `save()` writes an extra evidence file next to it.
    """

    state: dict

    def save(self, path: str, value: dict) -> None: ...
    def checkpoint(self) -> None: ...


class DashboardGateway(Protocol):
    """Strategy operations the dashboard reconciliation needs: query the saved
    dashboard's values, and publish it to the user's Library.
    """

    def query_dashboard(
        self, dashboard_dir: Path, plan: dict, key: str, charts: bool
    ) -> tuple[Any, DashboardJournal]: ...

    def publish(self, worker: DashboardJournal) -> None: ...


class RunStore(Protocol):
    """File storage for run folders: JSON read/write, file digests, a per-run lock
    and timestamps.
    """

    def read(self, path: Path) -> Any: ...
    def write(self, path: Path, value: Any) -> None: ...
    def digest(self, path: Path) -> str: ...
    def locked(self, folder: Path) -> ContextManager: ...
    def now(self) -> str: ...


class ModelPlanner(Protocol):
    """Builds the Mosaic model plan for a workbook (see adapters/strategy/deploy.py)."""

    def __call__(self, source_path, datasource_id, folder_id, *, serve_mode: str) -> dict: ...


class WorkspacePaths(Protocol):
    """Anything that can resolve a user-supplied path inside the workspace."""

    def path(self, value: Path | str) -> Path: ...


class StageExecutor(Protocol):
    """Runs one stage worker command, streams its output to a log file and returns
    its exit code.
    """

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
    """Everything the migration workflow needs from the outside world.

    bootstrap.py fills this with the real adapters; tests fill it with stand-ins.
    Adding a new outside operation means adding a field here and supplying it
    in bootstrap.py.
    """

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

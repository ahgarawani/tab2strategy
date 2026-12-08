"""Keep the domain and application independent of the runtime wiring."""

import ast
from importlib.util import resolve_name
from pathlib import Path
import unittest


class ArchitectureTests(unittest.TestCase):
    def test_import_direction(self):
        root = Path(__file__).resolve().parents[1]
        allowed = {
            "domain": {"domain"},
            "application": {"application", "domain"},
            "adapters": {"adapters", "application", "domain", "workspace"},
        }
        external = {
            "mstrio",
            "psycopg",
            "playwright",
            "tableauserverclient",
            "subprocess",
            "sqlite3",
        }
        for path in (root / "stc_migration").rglob("*.py"):
            layer = path.relative_to(root / "stc_migration").parts[0]
            dependencies = allowed.get(layer)
            package = ".".join(path.parent.relative_to(root).parts)
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    module = resolve_name("." * node.level + (node.module or ""), package)
                    names = [module + "." + alias.name for alias in node.names]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                else:
                    continue
                for name in names:
                    parts = name.split(".")
                    with self.subTest(file=path.relative_to(root), dependency=name):
                        self.assertNotIn(parts[0], {"tools", "scripts"})
                        if dependencies and parts[0] == "stc_migration":
                            self.assertIn(parts[1], dependencies)
                        if layer in {"application", "domain"}:
                            self.assertNotIn(parts[0], external)

    def test_worker_runs_from_another_folder(self):
        from tempfile import TemporaryDirectory
        from stc_migration.adapters.execution.process import run_process
        from stc_migration.adapters.execution.stage_plans import worker_command

        with TemporaryDirectory() as directory:
            workspace = Path(directory)
            log = workspace / "worker.log"
            command = worker_command("deploy_mosaic", "--help")
            self.assertEqual(
                run_process(command, log, lambda _: None, cwd=workspace, redact=str), 0
            )
            self.assertIn("--require-existing-model", log.read_text())


class FreshCloneTests(unittest.TestCase):
    """Run records, logs and workbooks are local: every clone starts empty."""

    def test_nothing_under_outputs_or_inputs_is_committed(self):
        import subprocess

        root = Path(__file__).resolve().parents[1]
        try:
            tracked = subprocess.run(
                ["git", "ls-files", "outputs", "inputs"],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("not a git checkout")
        self.assertEqual(sorted(tracked), ["inputs/.gitkeep", "outputs/.gitkeep"])

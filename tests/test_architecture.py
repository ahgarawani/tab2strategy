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
        for path in (root / "service").rglob("*.py"):
            layer = path.relative_to(root / "service").parts[0]
            dependencies = allowed.get(layer)
            package = ".".join(path.parent.relative_to(root).parts)
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    module = resolve_name(
                        "." * node.level + (node.module or ""), package
                    )
                    names = [module + "." + alias.name for alias in node.names]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                else:
                    continue
                for name in names:
                    parts = name.split(".")
                    with self.subTest(file=path.relative_to(root), dependency=name):
                        self.assertNotIn(parts[0], {"tools", "scripts"})
                        if dependencies and parts[0] == "service":
                            self.assertIn(parts[1], dependencies)
                        if layer in {"application", "domain"}:
                            self.assertNotIn(parts[0], external)

    def test_worker_loads_from_an_operator_workspace(self):
        from tempfile import TemporaryDirectory
        from service.adapters.process import run_process
        from service.adapters.stage_plans import worker_command

        with TemporaryDirectory() as directory:
            workspace = Path(directory)
            log = workspace / 'worker.log'
            command = worker_command('deploy_mosaic', '--help')
            self.assertEqual(run_process(command, log, lambda _: None,
                                         cwd=workspace, redact=str), 0)
            self.assertIn('--require-existing-model', log.read_text())

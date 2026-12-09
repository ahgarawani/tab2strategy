"""Tableau Desktop's own log folders are found without copying them."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from stc_migration.adapters.tableau.query_log import desktop_log_folders


class DesktopLogFolderTests(TestCase):
    def test_finds_documents_windows_and_onedrive_folders(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            mine = root / "home/Documents/My Tableau Repository/Logs"
            windows = root / "Users/ana/Documents/My Tableau Repository/Logs"
            onedrive = root / "Users/ana/OneDrive - Org/Documents/My Tableau Repository/Logs"
            for path in (mine, windows, onedrive):
                path.mkdir(parents=True)
            (root / "Users/bob/Documents").mkdir(parents=True)
            found = desktop_log_folders(root / "home", root / "Users")
            self.assertEqual(found, [mine, windows, onedrive])

    def test_nothing_when_tableau_never_ran(self):
        with TemporaryDirectory() as folder:
            self.assertEqual(desktop_log_folders(Path(folder), Path(folder) / "none"), [])

import unittest
from stc_migration.domain.visual_presentation import requirements


class PresentationTests(unittest.TestCase):
    def fixture(self):
        return {
            "source_dashboard": "D",
            "plan_sha256": "p",
            "charts": [{"source_worksheet": "S", "title": "S"}],
        }, {
            "source_sha256": "s",
            "worksheets": [
                {
                    "name": "S",
                    "styles": [
                        {"element": "mark", "formats": [{"attr": "mark-color", "value": "#2563eb"}]}
                    ],
                    "encodings": [],
                }
            ],
            "dashboards": [{"name": "D", "size": {"minwidth": "1000"}, "desktop_zones": []}],
        }

    def test_explicit_source_style_and_geometry_are_preserved_without_guessing_defaults(self):
        p, ir = self.fixture()
        r = requirements(p, ir)
        self.assertEqual(r["charts"][0]["mark_color"], "#2563eb")
        self.assertEqual(r["source_canvas"]["minwidth"], "1000")
        ir["worksheets"][0]["styles"] = []
        self.assertEqual(requirements(p, ir)["charts"][0]["status"], "source_default_unresolved")

    def test_data_driven_color_is_not_replaced_by_a_constant(self):
        p, ir = self.fixture()
        ir["worksheets"][0]["encodings"] = [{"channel": "color", "column": "category"}]
        with self.assertRaises(ValueError):
            requirements(p, ir)

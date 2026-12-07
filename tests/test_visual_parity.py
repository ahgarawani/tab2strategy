import importlib.util
from pathlib import Path
import sys, tempfile, unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/visual_deps"))
from stc_migration.adapters.evidence.visual_parity import compare_images


@unittest.skipUnless(importlib.util.find_spec("PIL"), "Optional image comparison dependency")
class ParityTests(unittest.TestCase):
    def test_default_is_strict_and_never_resizes_or_claims_functional_parity(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            a = p / "a.png"
            b = p / "b.png"
            o = p / "parity.json"
            Image.new("RGB", (10, 10), "white").save(a)
            Image.new("RGB", (10, 10), "white").save(b)
            result = compare_images(a, b, "source", "plan", o)
            self.assertTrue(result["passed"])
            self.assertFalse(result["functional_passed"])
            image = Image.open(b)
            image.putpixel((0, 0), (255, 254, 255))
            image.save(b)
            result = compare_images(a, b, "source", "plan", o)
            self.assertFalse(result["passed"])
            self.assertEqual(result["changed_pixels"], 1)
            Image.new("RGB", (20, 20), "white").save(b)
            result = compare_images(a, b, "source", "plan", o)
            self.assertFalse(result["passed"])
            self.assertNotIn("rmse_rgb", result)

    def test_tolerance_is_explicit_and_bounded(self):
        with self.assertRaises(ValueError):
            compare_images("missing", "missing", "s", "p", "out", 1.1)

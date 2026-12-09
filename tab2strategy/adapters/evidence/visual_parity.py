"""Strict, same-size rendered-image comparison; never substitutes for data checks."""

from hashlib import sha256
import json
import math
from pathlib import Path


def compare_images(
    source, target, source_sha256, plan_sha256, output, max_changed_fraction=0.0, pixel_tolerance=0
):
    from PIL import Image, ImageChops, ImageStat

    if (
        not 0 <= max_changed_fraction <= 1
        or not isinstance(pixel_tolerance, int)
        or not 0 <= pixel_tolerance <= 255
    ):
        raise ValueError("Invalid explicit visual tolerances")
    a, b = Image.open(source).convert("RGB"), Image.open(target).convert("RGB")
    report = {
        "source_sha256": source_sha256,
        "plan_sha256": plan_sha256,
        "source_image_sha256": sha256(Path(source).read_bytes()).hexdigest(),
        "target_image_sha256": sha256(Path(target).read_bytes()).hexdigest(),
        "source_size": list(a.size),
        "target_size": list(b.size),
        "pixel_tolerance": pixel_tolerance,
        "max_changed_fraction": max_changed_fraction,
        "functional_passed": False,
        "scope": "Provided rendered images only; no resizing, masks, semantic/data or source-platform attestation inferred",
    }
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if a.size != b.size:
        report.update(
            passed=False,
            reason="Different canvas sizes; capture equivalent views before comparison",
        )
    else:
        diff = ImageChops.difference(a, b)
        bands = [c.point(lambda value: 255 if value > pixel_tolerance else 0) for c in diff.split()]
        changed = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2]).histogram()[
            255
        ]
        fraction = changed / (a.width * a.height)
        report.update(
            changed_pixels=changed,
            changed_fraction=fraction,
            rmse_rgb=math.sqrt(sum(v * v for v in ImageStat.Stat(diff).rms) / 3),
            passed=fraction <= max_changed_fraction,
        )
        diff.save(output.with_suffix(".difference.png"))
    output.write_text(json.dumps(report, indent=2) + "\n")
    return report

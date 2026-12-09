"""Deterministic visual contract and instruction compiler; no inference at runtime."""

from dataclasses import asdict, dataclass

GALLERY = {
    "horizontal_bar": ("Bar", "Horizontal Bar Chart", "Horizontal Bar Chart"),
    "vertical_bar": ("Bar", "Vertical Bar Chart", "Vertical Bar Chart"),
    "pie": ("Pie", "Pie Chart", "Pie Chart"),
    "grid": ("Grid", "Grid", "Grid"),
}


@dataclass(frozen=True)
class Visual:
    source_worksheet: str
    title: str
    metric_source_id: str
    metric_name: str
    group_name: str
    visualization: str
    source_zone: dict

    def to_dict(self):
        if self.visualization not in GALLERY:
            raise ValueError("Visual type has no qualified UI instruction rule")
        return asdict(self)


def instructions(plan):
    charts = plan["charts"]
    names = [m["name"] for m in plan["metrics"]]
    if not 1 <= len(charts) <= 4 or len(set(names)) != len(names):
        raise ValueError("One to four charts and unique metric names required")
    if len({c["title"] for c in charts}) != len(charts):
        raise ValueError("Unique visualization titles required")
    if len(charts) != len(names) or {c["metric_source_id"] for c in charts} != {
        m["source_id"] for m in plan["metrics"]
    }:
        raise ValueError("This UI rule requires one unique metric per visualization")
    mixed = plan.get("revision") == "visual-mixed-v1"
    result = []
    for index, chart in enumerate(charts):
        if chart["visualization"] not in GALLERY or (
            not mixed and chart["visualization"] in ("pie", "grid")
        ):
            raise ValueError("Visual type has no qualified UI instruction rule")
        tab, button, role = GALLERY[chart["visualization"]]
        if mixed:
            result.append(
                {
                    "operation": "configure_from_grid",
                    "index": index,
                    "gallery_tab": tab,
                    "gallery_button": button,
                    "expected_role": role,
                    "retain_metric": chart["metric_name"],
                    "title": chart["title"],
                    "remove_metrics": [n for n in names if n != chart["metric_name"]],
                }
            )
            continue
        result.append(
            {
                "operation": "configure_chart",
                "index": index,
                "duplicate_previous": index > 0,
                "gallery_tab": tab,
                "gallery_button": button,
                "expected_role": role,
                "retain_metric": chart["metric_name"],
                "title": chart["title"],
                "replace_metric": charts[index - 1]["metric_name"] if index else None,
                "remove_metrics": [n for n in names if n != chart["metric_name"]]
                if not index
                else [],
            }
        )
    return result

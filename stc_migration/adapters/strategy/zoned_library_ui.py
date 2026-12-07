"""Public Library editor controls for a fixed Tableau dashboard recipe."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import re

from stc_migration.adapters.evidence.run_store import write

ROOTS = ".mstrmojo-UnitContainer-root:visible"
GALLERY = {
    "kpi": ("KPI", "KPI"),
    "line": ("Line", "Line Chart"),
    "area": ("Line", "Absolute Area Chart"),
    "horizontal_bar": ("Bar", "Horizontal Bar Chart"),
    "vertical_bar": ("Bar", "Vertical Bar Chart"),
    "grid": ("Grid", "Grid"),
    "pie": ("Pie", "Pie Chart"),
}


class ZonedEditor:
    def __init__(self, page, plan, output):
        from playwright.sync_api import expect

        self.page, self.plan, self.output = page, plan, Path(output)
        self.expect = expect
        self.roots = page.locator(ROOTS)
        self.operations = []
        self.month_fields = {}

    def step(self, operation, **fields):
        event = {"operation": operation, **fields}
        self.operations.append(event)
        write(
            self.output / "zoned-ui-progress.json", {"last": event, "operations": self.operations}
        )
        print("UI step:", operation, fields, flush=True)

    def text(self, value):
        return self.page.get_by_text(value, exact=True).filter(visible=True).last

    def dataset(self, name):
        return self.page.locator(".item.unit:visible").filter(
            has=self.page.get_by_text(name, exact=True)
        )

    def named(self, name):
        return self.roots.and_(self.page.get_by_role("group", name=name, exact=True))

    def select(self, root):
        root.locator(".title-text .mstrmojo-EditableLabel:visible").first.click()

    def rename(self, root, name):
        self.select(root)
        self.page.locator(".mstrmojo-VITitleToolbar .item.mnu:visible").last.click()
        self.text("Rename").click()
        field = self.page.locator("[contenteditable=true]:visible")
        self.expect(field).to_have_count(1)
        field.fill(name)
        field.press("Enter")
        self.expect(self.named(name)).to_have_count(1)

    def create_month(self, field):
        self.step("create_calendar_month", date_field=field)
        items = self.page.locator(".item.unit:visible")
        before = set(items.all_inner_texts())
        self.dataset(field).click(button="right")
        self.text("Create Time Attributes").hover()
        self.text("Month").click()
        self.text("OK").click()
        month = re.compile(re.escape(field) + ".*month|month.*" + re.escape(field), re.IGNORECASE)
        entry = items.filter(has_text=month)
        self.expect(entry).to_have_count(1)
        name = " ".join(entry.inner_text().split())
        if name in before:
            raise ValueError("Month attribute was already in the dataset")
        self.month_fields[field] = name
        return name

    def position(self, root, name, zone, *, current=False):
        self.step("position_container", title=name, position=zone)
        if not current:
            self.select(root)
        self.text("Format").click()
        self.page.locator('[aria-label="Title and Container"]:visible').click()
        fields = self.page.locator('input[role="spinbutton"][aria-valuemin="-100"]:visible')
        self.expect(fields).to_have_count(4)
        for key in ("w", "h", "x", "y"):
            field = fields.nth(("x", "y", "w", "h").index(key))
            value = f"{zone[key] / 1000:g}"
            field.fill(value)
            field.press("Enter")
            self.expect(field).to_have_attribute("aria-valuenow", value)

    def convert(self, root, visual):
        if visual == "grid":
            return root
        name = root.get_attribute("aria-label")
        tab, button = GALLERY[visual]
        root.locator(".title-text .mstrmojo-EditableLabel:visible").first.click(button="right")
        self.text("Change Visualization").click()
        gallery = self.page.get_by_role("dialog", name="Visualization Gallery")
        gallery.get_by_role("tab", name=tab, exact=True).click()
        gallery.get_by_role("button", name=button, exact=True).click()
        runtime_role = {"kpi": re.compile("KPI", re.I), "area": re.compile("Area Chart", re.I)}.get(
            visual, button
        )
        updated = self.named(name)
        self.expect(updated).to_have_attribute("aria-roledescription", runtime_role, timeout=25000)
        return updated

    def add_visual(self, chart, index):
        self.step(
            "add_native_visual",
            title=chart["title"],
            visual=chart["visualization"],
            metric=chart["metric_id"],
            grain=chart["grain"],
        )
        if index == 0:
            self.select(self.roots.first)
        else:
            self.page.locator(".insertVI:visible").click()
            gallery = self.page.get_by_role("dialog", name="Visualization Gallery")
            gallery.get_by_role("tab", name="Grid", exact=True).click()
            gallery.get_by_role("button", name="Grid", exact=True).click()
            self.expect(self.roots).to_have_count(index + 1)
            tip = self.page.get_by_role("checkbox", name=re.compile("show me again"))
            if tip.is_visible():
                tip.check()
        root = self.roots.and_(
            self.page.get_by_role("group", name=re.compile(r"^Visualization \d+$"))
        )
        self.expect(root).to_have_count(1)
        self.expect(root).to_have_attribute("aria-roledescription", "Grid")
        if chart["attribute"]:
            name = chart["attribute"]["name"]
            if chart["grain"] == "month":
                name = self.month_fields[name]
            self.dataset(name).dblclick()
            self.expect(root.get_by_text(name, exact=True).first).to_be_visible(timeout=25000)
        name = chart["metric_name"]
        self.dataset(name).dblclick()
        self.expect(root.get_by_text(name, exact=True).first).to_be_visible(timeout=25000)
        root = self.convert(root, chart["visualization"])
        self.rename(root, chart["title"])
        self.position(self.named(chart["title"]), chart["title"], chart["source_zone"])

    def run(self):
        self.expect(self.roots).to_have_count(1)
        self.expect(
            self.roots.first.get_by_text(
                "Add 1 or more attributes and/or 1 or more metrics", exact=True
            )
        ).to_be_visible()
        self.step("enable_free_form_layout")
        self.page.locator(".toggleManualMode:visible").click()
        self.expect(self.text("Layers")).to_be_visible()
        for name in sorted(
            {
                chart["attribute"]["name"]
                for chart in self.plan["charts"]
                if chart["grain"] == "month"
            }
        ):
            self.create_month(name)
        for index, chart in enumerate(self.plan["charts"]):
            self.add_visual(chart, index)
        self.step("save_native_visuals")
        self.page.locator(".save-button:visible").click()
        self.expect(self.text("Saved Successfully")).to_be_visible()
        self.page.screenshot(path=str(self.output / "zoned-editor.png"))
        return {
            "adapter_revision": self.plan["revision"],
            "plan_sha256": self.plan["plan_sha256"],
            "operations": self.operations,
            "month_fields": self.month_fields,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }

    def add_headers(self):
        for block in self.plan["text"]:
            value = "".join(run["text"] for run in block["runs"])
            self.step("insert_source_text", value=value, zone=block["zone"])
            self.page.locator(".insertText:visible").click()
            self.text("Text").click()
            field = self.page.locator(".vi-doc-tf-value-text[contenteditable=true]:visible")
            self.expect(field).to_have_count(1)
            field.fill(value)
            root = self.roots.filter(has=field)
            name = root.get_attribute("aria-label")
            field.press("Tab")
            self.position(self.named(name), name, block["zone"], current=True)

    def wire_actions(self):
        titles = {c["source_worksheet"]: c["title"] for c in self.plan["charts"]}
        for action in self.plan["filters"]:
            controller = titles[action["source_worksheet"]]
            targets = [titles[sheet] for sheet in action["targets"]]
            self.step(
                "select_filter_targets", source=controller, targets=targets, clear=action["clear"]
            )
            controller_root = self.named(controller)
            controller_root.hover()
            controller_root.get_by_role("button", name="Visualization Options", exact=True).click()
            self.text("Select Target Visualizations").click()
            for title in targets:
                self.named(title).click(position={"x": 20, "y": 20})
            self.text("Apply").click()

    def save(self):
        self.step("save_dashboard")
        self.page.locator(".save-button:visible").click()
        self.expect(self.text("Saved Successfully")).to_be_visible()

    def format_numbers(self):
        sources = {chart["metric_name"]: chart["number_format"] for chart in self.plan["charts"]}
        for name, pattern in sources.items():
            shortcut = {"n#,##0": "fixed", "n#,##0.0": "fixed", "p0.0%": "percentage"}.get(pattern)
            if not shortcut:
                continue
            self.step("number_format", metric=name, source_pattern=pattern, shortcut=shortcut)
            self.dataset(name).click(button="right")
            self.text("Number Format").click()
            self.page.locator(f".nf-shortcut-{shortcut}:visible").click()
            if shortcut == "percentage":
                decrease = self.page.get_by_role(
                    "button", name="Decrease Decimal", exact=True
                ).filter(visible=True)
                if decrease.count() == 1:
                    decrease.click()
            self.text("Apply").click()

    def color_marks(self):
        from stc_migration.adapters.strategy.library_ui import set_graph_mark_color

        for chart in self.plan["charts"]:
            if (
                chart["visualization"] not in ("horizontal_bar", "vertical_bar", "line", "area")
                or not chart["color"]
            ):
                continue
            color = chart["color"]
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                raise ValueError("Expected an explicit RGB mark color")
            self.step("source_mark_color", title=chart["title"], color=color)
            set_graph_mark_color(self.page, self.named(chart["title"]), color)

    def measure_layout(self):
        titles = [chart["title"] for chart in self.plan["charts"]]
        for title in titles:
            self.expect(self.named(title)).to_have_count(1, timeout=120000)
        boxes = self.roots.evaluate_all(
            """(roots, titles) => {
            const elements = titles.map(title => roots.find(e => e.getAttribute('aria-label') === title));
            const canvas = elements[0].closest('.mstrmojo-DocSubPanel-content');
            if (!canvas || !elements.every(e => canvas.contains(e))) throw Error('Expected one free-form page');
            const {x, y, width, height} = canvas.getBoundingClientRect();
            if (!width || !height) throw Error('Dashboard canvas has no visible geometry');
            return elements.map((e, i) => {
                const r = e.getBoundingClientRect();
                return {title: titles[i], role: e.getAttribute('aria-roledescription'),
                        x: (r.x - x) / width, y: (r.y - y) / height,
                        w: r.width / width, h: r.height / height};
            });
        }""",
            titles,
        )
        for box, chart in zip(boxes, self.plan["charts"], strict=True):
            target = chart["source_zone"]
            box["max_delta"] = max(
                abs(box[key] - target[key] / 100000) for key in ("x", "y", "w", "h")
            )
            box["type_matches"] = box["role"] == GALLERY[chart["visualization"]][1]
        return {
            "passed": all(box["type_matches"] and box["max_delta"] <= 0.01 for box in boxes),
            "charts": boxes,
            "tolerance": 0.01,
        }

    def verify_click_action(self, report):
        if (
            report["plan_sha256"] != self.plan["plan_sha256"]
            or not report.get("action_checks_passed")
            or len(self.plan["filters"]) != 1
        ):
            raise ValueError("Require reconciled saved data for exactly one filter action")
        by_sheet = {chart["source_worksheet"]: chart for chart in self.plan["charts"]}
        action = self.plan["filters"][0]
        source = by_sheet[action["source_worksheet"]]
        if source["visualization"] != "horizontal_bar":
            raise ValueError("This browser action rule requires a horizontal chart source")
        eligible = [
            by_sheet[name]
            for name in action["targets"]
            if by_sheet[name]["grain"] == "total" and by_sheet[name]["number_format"] == "n#,##0"
        ]
        target = max(
            eligible,
            key=lambda chart: len(
                {
                    case["visuals"][chart["title"]]["reference_total"]
                    for label, case in report["actions"].items()
                    if label != "all_members"
                }
            ),
        )
        root = self.named(source["title"])
        card = self.named(target["title"])
        cases = {
            channel: data["visuals"][target["title"]]["reference_total"]
            for channel, data in report["actions"].items()
            if channel != "all_members"
        }

        def visible_amount(amount):
            values = {f"{amount:,.2f}", f"{amount:.2f}"}
            if amount == amount.to_integral_value():
                values.update((f"{amount:,.0f}", f"{amount:.0f}"))
            return re.compile(
                r"(?<![\d.,])(?:" + "|".join(map(re.escape, sorted(values))) + r")(?![\d.,])"
            )

        def click_mark(channel):
            label = root.get_by_text(channel, exact=True).first
            self.expect(label).to_be_visible()
            label_box = label.bounding_box()
            bars = root.locator("rect.gm-shape-bar:visible")
            self.expect(bars).to_have_count(len(cases))
            label_mid = label_box["y"] + label_box["height"] / 2
            mark = min(
                (bar.bounding_box() for bar in bars.all()),
                key=lambda box: abs(box["y"] + box["height"] / 2 - label_mid),
            )
            self.page.mouse.click(mark["x"] + mark["width"] / 2, mark["y"] + mark["height"] / 2)

        baseline = report["visuals"][target["title"]]["reference_total"]
        default_pattern = visible_amount(Decimal(baseline))
        initial_values = [Decimal(baseline), *(Decimal(value) for value in cases.values())]
        self.expect(card).to_contain_text(
            re.compile("|".join(visible_amount(amount).pattern for amount in initial_values)),
            timeout=60000,
        )
        opening = card.inner_text()
        if not default_pattern.search(opening):
            active = [
                name
                for name, value in cases.items()
                if visible_amount(Decimal(value)).search(opening)
            ]
            if len(active) != 1:
                raise ValueError("The browser opened with an ambiguous saved chart selection")
            click_mark(active[0])
        self.expect(card).to_contain_text(default_pattern, timeout=20000)
        observed = {}
        for channel, expected in cases.items():
            click_mark(channel)
            self.expect(card).to_contain_text(visible_amount(Decimal(expected)), timeout=20000)
            observed[channel] = card.inner_text().splitlines()[-1]
        click_mark(next(reversed(cases)))
        self.expect(card).to_contain_text(default_pattern, timeout=20000)
        observed["clear"] = card.inner_text().splitlines()[-1]
        return {
            "passed": True,
            "source_sha256": self.plan["source_sha256"],
            "plan_sha256": self.plan["plan_sha256"],
            "controller": source["title"],
            "observed_kpi": target["title"],
            "reset_cached_selection": not bool(default_pattern.search(opening)),
            "values": observed,
        }

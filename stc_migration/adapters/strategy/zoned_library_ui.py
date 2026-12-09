"""Public Library editor controls for a fixed Tableau dashboard recipe."""

from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from pathlib import Path
import re

from stc_migration.adapters.evidence.run_store import write
from stc_migration.adapters.translation.zoned_dashboard import (
    NUMBER_FORMATS,
    READABLE_KPI_FORMATS,
)

ROOTS = ".mstrmojo-UnitContainer-root:visible"
EMPTY_GRID = "Add 1 or more attributes and/or 1 or more metrics"
DATA_LOAD_TIMEOUT = 90000
GALLERY = {
    "kpi": ("KPI", "KPI"),
    "line": ("Line", "Line Chart"),
    "area": ("Line", "Absolute Area Chart"),
    "horizontal_bar": ("Bar", "Horizontal Bar Chart"),
    "vertical_bar": ("Bar", "Vertical Bar Chart"),
    "grid": ("Grid", "Grid"),
    "pie": ("Pie", "Pie Chart"),
}


def runtime_roles(visual):
    """Names the saved dashboard gives a visual made with its gallery button. Some
    Library builds call bar charts "Clustered": Vertical Clustered Bar Chart."""
    name = GALLERY[visual][1]
    return {name, name.replace(" Bar Chart", " Clustered Bar Chart")}


# A chart whose query failed shows this in place of its marks.
QUERY_ERROR = re.compile("QueryEngine encountered error")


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

    def wait_for_data(self):
        self.expect(self.text("Loading Data...")).to_be_hidden(timeout=DATA_LOAD_TIMEOUT)
        # The viewer shows its own progress: "Loading (78%): Rendering dashboard...".
        self.expect(
            self.page.get_by_text(re.compile(r"^Loading \(\d+%\)")).filter(visible=True)
        ).to_have_count(0, timeout=DATA_LOAD_TIMEOUT)

    def chart_with_data(self, root, attempts=3, marks=None):
        """Refresh until the chart shows data. Live models query through the SDS agent,
        which holds a few tunnels; when the editor runs every chart at once, some get
        "Failed to create tunnel" and show the error in place of the chart."""
        for _ in range(attempts):
            self.wait_for_data()
            if marks is not None:
                # Drawn: its marks, or the error a refresh deals with.
                self.expect(
                    marks.or_(root.get_by_text(QUERY_ERROR).filter(visible=True)).first
                ).to_be_visible(timeout=DATA_LOAD_TIMEOUT)
            # Only what is shown: the editor keeps an earlier failure's message, hidden.
            if not root.get_by_text(QUERY_ERROR).filter(visible=True).count():
                return
            self.step("refresh_failed_chart", error=QUERY_ERROR.pattern)
            refresh = self.page.locator(".item.btn.refresh:visible")
            if refresh.count():
                refresh.click()
            else:
                # The viewer has no refresh button: open the page again.
                self.page.reload()
            self.page.wait_for_timeout(2000)
        raise AssertionError("A chart still shows a query error after refreshing")

    def panel_names(self, title, panel):
        """Whether the editor panel heading, in the column above the Color By zone, names this visual."""
        names = self.page.get_by_text(title, exact=True).filter(visible=True)
        for i in range(names.count()):
            box = names.nth(i).bounding_box()
            if box and panel["x"] - 10 <= box["x"] <= panel["x"] + panel["width"]:
                if panel["y"] - 400 <= box["y"] < panel["y"]:
                    return True
        return False

    def dataset(self, name):
        return self.page.locator(".item.unit:visible").filter(
            has=self.page.get_by_text(name, exact=True)
        )

    def named(self, name):
        # Library can hide the dashboard from the accessibility tree while a guide is open.
        return self.roots.and_(
            self.page.get_by_role("group", name=name, exact=True, include_hidden=True)
        )

    def select(self, root):
        # The middle of the title's visible part: a title wider than its visual is cut
        # off on screen, and the centre of the whole label can fall on the visual to its
        # right. (Its left corner holds the Filter Summary button when filtered.)
        label = root.locator(".title-text .mstrmojo-EditableLabel:visible").first
        text, box = label.bounding_box(), root.bounding_box()
        shown = min(text["x"] + text["width"], box["x"] + box["width"]) - text["x"]
        label.click(position={"x": shown / 2, "y": text["height"] / 2})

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

    def keep_members(self, root, attribute, members):
        """A chart-level filter that keeps only some members of one attribute: the
        Advanced Filter Editor's In List qualification."""
        self.step("keep_members", attribute=attribute, members=members)
        self.wait_for_data()
        root.hover()
        root.get_by_role("button", name="Visualization Options", exact=True).click()
        self.text("Edit Filter...").click()
        editor = self.page.locator(".mstrmojo-FE:visible")
        self.expect(editor).to_have_count(1)
        editor.get_by_text("Add New Qualification", exact=True).click()
        choices = self.page.locator(".mstrmojo-PopupList:visible")
        choices.get_by_text(attribute, exact=True).click()
        condition = self.page.locator(".mstrmojo-vi-ui-ConditionEditor:visible")
        self.expect(condition).to_have_count(1)
        self.expect(condition.get_by_text("In List", exact=True).first).to_be_visible()
        for member in members:
            condition.get_by_text(member, exact=True).click()
        condition.get_by_text("OK", exact=True).click()
        self.expect(condition).to_have_count(0)
        self.expect(editor).to_contain_text(attribute)
        editor.get_by_text("Save", exact=True).click()
        self.expect(editor).to_have_count(0)

    def color_by_value(self):
        """Marks shaded by the chart's own measure: the measure on Color By."""
        for chart in self.plan["charts"]:
            if not chart.get("color_by_value"):
                continue
            self.chart_with_data(self.named(chart["title"]))
            self.step("color_by_value", title=chart["title"], metric=chart["metric_name"])
            self.select(self.named(chart["title"]))
            zone = self.page.locator(".mstrmojo-VIPanel:visible").filter(
                has=self.page.locator('[aria-label="Color By"]')
            )
            if not zone.count():
                # The editor tab: the pencil at the left of the panel's tab strip.
                self.page.mouse.click(281, 96)
            self.expect(zone).to_have_count(1)
            # The editor panel names the selected visual; drop only on the one intended.
            panel = zone.bounding_box()
            if not self.panel_names(chart["title"], panel):
                raise AssertionError(f"The editor panel does not show {chart['title']}")
            # The measure also sits in the chart's own drop zones; drag the dataset's copy.
            item = self.dataset(chart["metric_name"]).filter(
                has_not=self.page.locator(".mstrmojo-VIPanel")
            )
            item = min(
                (item.nth(i) for i in range(item.count())),
                key=lambda each: each.bounding_box()["x"],
            )
            start, end = item.bounding_box(), zone.bounding_box()
            self.page.mouse.move(start["x"] + 30, start["y"] + start["height"] / 2)
            self.page.mouse.down()
            self.page.mouse.move(end["x"] + 20, end["y"] + 20, steps=10)
            self.page.mouse.move(end["x"] + 40, end["y"] + 30, steps=10)
            self.page.mouse.up()
            self.expect(zone).to_contain_text(chart["metric_name"])

    def show_labels(self):
        """Value labels on the marks, as Tableau draws them when the measure is on Label."""
        for chart in self.plan["charts"]:
            if not chart.get("labels"):
                continue
            self.chart_with_data(self.named(chart["title"]))
            self.step("show_data_labels", title=chart["title"])
            self.select(self.named(chart["title"]))
            self.text("Format").click()
            # The chart's own properties: the first of the format panel's sub-tabs, which
            # stays on whichever sub-tab was used last (often Title and Container).
            tabs = self.page.locator(".ant-radio-group:visible").filter(
                has=self.page.locator('[aria-label="Title and Container"]')
            )
            tabs.locator(".ant-radio-button-wrapper").first.click()
            switch = self.page.locator('[aria-label="Data Labels"]:visible')
            self.expect(switch).to_have_count(1)
            if switch.get_attribute("aria-checked") != "true":
                switch.click()
            self.expect(switch).to_have_attribute("aria-checked", "true")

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
            # Some Library builds report position percentages to two decimal places,
            # rounding halves up (1.125 -> 1.13).
            exact = Decimal(zone[key]) / 1000
            accepted = {value} | {
                format(exact.quantize(Decimal("0.01"), rounding=mode).normalize(), "f")
                for mode in (ROUND_HALF_UP, ROUND_HALF_EVEN)
            }
            recorded_value = re.compile(
                "^(?:" + "|".join(re.escape(v) for v in sorted(accepted)) + ")$"
            )
            self.expect(field).to_have_attribute("aria-valuenow", recorded_value)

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
        self.wait_for_data()
        if index:
            self.page.locator(".insertVI:visible").click()
            gallery = self.page.get_by_role("dialog", name="Visualization Gallery")
            gallery.get_by_role("tab", name="Grid", exact=True).click()
            gallery.get_by_role("button", name="Grid", exact=True).click()
            self.expect(self.roots).to_have_count(index + 1, timeout=DATA_LOAD_TIMEOUT)
            tip = self.page.get_by_role("checkbox", name=re.compile("show me again"))
            if tip.is_visible():
                tip.check()
        # The container can appear before the Grid finishes loading or gets a title.
        root = self.roots.filter(has=self.page.get_by_text(EMPTY_GRID))
        self.expect(root).to_have_count(1, timeout=DATA_LOAD_TIMEOUT)
        self.expect(root).to_have_attribute("aria-roledescription", "Grid")
        self.expect(root).to_have_attribute(
            "aria-label", re.compile(r".+"), timeout=DATA_LOAD_TIMEOUT
        )
        self.select(root)
        # Binding data removes the empty-state text, so use the loaded title from here on.
        root = self.named(root.get_attribute("aria-label"))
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
        for kept in chart.get("fixed_filters", ()):
            self.keep_members(root, kept["attribute"]["name"], kept["members"])
        self.rename(root, chart["title"])
        self.position(self.named(chart["title"]), chart["title"], chart["source_zone"])

    def run(self):
        self.expect(self.roots).to_have_count(1)
        self.expect(self.roots.first.get_by_text(EMPTY_GRID, exact=True)).to_be_visible(
            timeout=DATA_LOAD_TIMEOUT
        )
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
        self.wait_for_data()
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
            self.wait_for_data()
            value = "".join(run["text"] for run in block["runs"])
            self.step("insert_source_text", value=value, zone=block["zone"])
            self.page.locator(".insertText:visible").click()
            self.text("Text").click()
            field = self.page.locator(".vi-doc-tf-value-text[contenteditable=true]:visible")
            self.expect(field).to_have_count(1, timeout=DATA_LOAD_TIMEOUT)
            field.fill(value)
            root = self.roots.filter(has=field)
            name = root.get_attribute("aria-label")
            field.press("Tab")
            self.position(self.named(name), name, block["zone"], current=True)

    def wire_actions(self):
        titles = {c["source_worksheet"]: c["title"] for c in self.plan["charts"]}
        for action in self.plan["filters"]:
            self.wait_for_data()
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
            if (member := action.get("initial_member")) is not None:
                self.step("select_opening_member", source=controller, member=member)
                self.click_bar(controller_root, member)

    def member_label(self, root, member):
        """A category's axis label. Strategy cuts a long one short ("Daisy ..."), keeping
        the whole name in the label's SVG title, or wraps it over lines."""
        exact = root.get_by_text(member, exact=True).filter(visible=True)
        if exact.count():
            return exact.first
        literal = f"'{member}'" if "'" not in member else f'"{member}"'
        cut = root.locator(
            "xpath=.//*[local-name()='tspan']"
            f"[*[local-name()='title' and normalize-space(.)={literal}]]"
        )
        # Or wrapped over lines, one tspan each: "Daisy" / "Store".
        wrapped = [
            label
            for label in root.locator("xpath=.//*[local-name()='text']").all()
            if label.evaluate(
                """e => [...e.children].filter(c => c.tagName === 'tspan')
                .map(c => c.textContent.trim()).join(' ')"""
            )
            == member
        ]
        # Playwright does not count an SVG tspan as visible; keep those drawn on screen.
        drawn = [
            label
            for label in [*cut.all(), *wrapped]
            if (box := label.bounding_box()) and box["width"] > 0
        ]
        if not drawn:
            self.page.screenshot(path=str(self.output / "zoned-label-failure.png"))
            shown = root.evaluate(
                """e => [...e.querySelectorAll('title, tspan, text')].slice(0, 12)
                .map(n => n.tagName + ':' + (n.textContent || '').trim().slice(0, 30))"""
            )
            raise ValueError(
                f"Expected an axis label for filter member {member!r}; "
                f"{cut.count()} titled labels, chart shows {shown}"
            )
        # The name can also sit on a data label; the axis label is the leftmost.
        return min(drawn, key=lambda label: label.bounding_box()["x"])

    def click_bar(self, root, member, *, expected_count=None):
        self.chart_with_data(root, marks=root.locator("rect.gm-shape-bar:visible"))
        label = self.member_label(root, member)
        label_box = label.bounding_box()
        bars = root.locator("rect.gm-shape-bar:visible")
        if expected_count is None:
            self.expect(bars.first).to_be_visible()
        else:
            self.expect(bars).to_have_count(expected_count)
        label_mid = label_box["y"] + label_box["height"] / 2
        matches = [
            box
            for bar in bars.all()
            if (box := bar.bounding_box()) and box["y"] <= label_mid <= box["y"] + box["height"]
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected one visible bar for filter member {member!r}")
        mark = matches[0]
        self.step(
            "click_bar",
            member=member,
            label={k: round(v) for k, v in label_box.items()},
            bar={k: round(v) for k, v in mark.items()},
            bars=len(bars.all()),
        )
        self.page.mouse.click(mark["x"] + mark["width"] / 2, mark["y"] + mark["height"] / 2)

    def save(self):
        self.wait_for_data()
        self.step("save_dashboard")
        self.page.locator(".save-button:visible").click()
        self.expect(self.text("Saved Successfully")).to_be_visible()

    def format_numbers(self):
        sources = {chart["metric_name"]: chart["number_format"] for chart in self.plan["charts"]}
        for name, pattern in sources.items():
            shortcut = NUMBER_FORMATS.get(pattern)
            if not shortcut:
                continue
            self.wait_for_data()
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

        self.show_labels()
        self.color_by_value()
        for chart in self.plan["charts"]:
            if (
                chart["visualization"] not in ("horizontal_bar", "vertical_bar", "line", "area")
                or not chart["color"]
                or chart.get("color_by_value")
            ):
                continue
            color = chart["color"]
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                raise ValueError("Expected an explicit RGB mark color")
            self.chart_with_data(self.named(chart["title"]))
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
            box["type_matches"] = box["role"] in runtime_roles(chart["visualization"])
        return {
            "passed": all(box["type_matches"] and box["max_delta"] <= 0.01 for box in boxes),
            "charts": boxes,
            "tolerance": 0.01,
        }

    def verify_click_action(self, report):
        by_sheet = {chart["source_worksheet"]: chart for chart in self.plan["charts"]}
        several = len(self.plan["filters"]) > 1
        if (
            report["plan_sha256"] != self.plan["plan_sha256"]
            or not report.get("action_checks_passed")
            or not self.plan["filters"]
            or (len(self.plan["filters"]) != 1 and not self.plan.get("partial"))
        ):
            raise ValueError("Require reconciled saved data for exactly one filter action")
        # With several controllers, click through the first horizontal bar chart that
        # filters a whole-number KPI; the API check covered every controller.
        action = next(
            (
                a
                for a in self.plan["filters"]
                if by_sheet[a["source_worksheet"]]["visualization"] == "horizontal_bar"
                and any(
                    by_sheet[n]["grain"] == "total"
                    and by_sheet[n]["number_format"] in READABLE_KPI_FORMATS
                    for n in a["targets"]
                )
            ),
            self.plan["filters"][0],
        )
        source = by_sheet[action["source_worksheet"]]
        if source["visualization"] != "horizontal_bar":
            raise ValueError("This browser action rule requires a horizontal chart source")
        if several:
            prefix = source["title"] + ": "
            report = {
                **report,
                "actions": {
                    case[len(prefix) :]: data
                    for case, data in report["actions"].items()
                    if case.startswith(prefix)
                },
            }
        eligible = [
            by_sheet[name]
            for name in action["targets"]
            if by_sheet[name]["grain"] == "total"
            and by_sheet[name]["number_format"] in READABLE_KPI_FORMATS
        ]
        initial_member = action.get("initial_member")

        def score(chart):
            values = [
                Decimal(case["visuals"][chart["title"]]["reference_total"])
                for case in report["actions"].values()
            ]
            opening = (
                Decimal(
                    report["actions"][initial_member]["visuals"][chart["title"]]["reference_total"]
                )
                if initial_member is not None
                else None
            )
            return values.count(opening) == 1, len(set(values))

        target = max(eligible, key=score)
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

        baseline = report["actions"]["all_members"]["visuals"][target["title"]]["reference_total"]
        clear_pattern = visible_amount(Decimal(baseline))
        initial_value = baseline if initial_member is None else cases[initial_member]
        opening_pattern = visible_amount(Decimal(initial_value))
        initial_values = [Decimal(baseline), *(Decimal(value) for value in cases.values())]
        self.expect(card).to_contain_text(
            re.compile("|".join(visible_amount(amount).pattern for amount in initial_values)),
            timeout=60000,
        )
        opening = card.inner_text()
        if initial_member is not None:
            if (
                Decimal(initial_value) == Decimal(baseline)
                or sum(Decimal(value) == Decimal(initial_value) for value in cases.values()) != 1
            ):
                raise ValueError("The browser KPI cannot distinguish the saved opening member")
            if not opening_pattern.search(opening):
                raise ValueError(f"The saved dashboard did not open with {initial_member!r}")
            # Move away before clicking the opening member so a click cannot simply clear it.
            ordered = [name for name in cases if name != initial_member] + [initial_member]
        else:
            if not clear_pattern.search(opening):
                active = [
                    name
                    for name, value in cases.items()
                    if visible_amount(Decimal(value)).search(opening)
                ]
                if len(active) != 1:
                    raise ValueError("The browser opened with an ambiguous saved chart selection")
                self.click_bar(root, active[0], expected_count=None if several else len(cases))
            self.expect(card).to_contain_text(clear_pattern, timeout=20000)
            ordered = list(cases)
        observed = {}
        bars = None if several else len(cases)
        for member in ordered:
            self.click_bar(root, member, expected_count=bars)
            self.expect(card).to_contain_text(visible_amount(Decimal(cases[member])), timeout=20000)
            observed[member] = card.inner_text().splitlines()[-1]
        self.click_bar(root, ordered[-1], expected_count=bars)
        self.expect(card).to_contain_text(clear_pattern, timeout=20000)
        observed["clear"] = card.inner_text().splitlines()[-1]
        return {
            "passed": True,
            "source_sha256": self.plan["source_sha256"],
            "plan_sha256": self.plan["plan_sha256"],
            "controller": source["title"],
            "observed_kpi": target["title"],
            "initial_member": initial_member,
            "opening_kpi": opening.splitlines()[-1],
            "reset_cached_selection": initial_member is None and not clear_pattern.search(opening),
            "values": observed,
        }

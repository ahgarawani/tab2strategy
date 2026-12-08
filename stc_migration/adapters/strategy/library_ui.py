"""Release-sensitive public UI executor for compiled visual instructions.

No LLM calls, semantic choices, private authoring endpoints or browser object mutation.
Unknown/interrupted layouts stop for review instead of guessing a recovery action.
"""

import json
import re
from datetime import datetime, timezone
from stc_migration.domain.visual_ir import instructions


def check_browser():
    """Verify that this account can launch the browser used by the authoring workers."""
    from stc_migration.domain.errors import PipelineError

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise PipelineError(
            "Install the live dependencies for this user with ./dev setup --live."
        ) from error

    from playwright.sync_api import Error

    try:
        with sync_playwright() as playwright:
            playwright.chromium.launch(headless=True).close()
    except Error as error:
        if "Executable doesn't exist" in str(error):
            raise PipelineError(
                "Chromium is missing for this user. Run .venv/bin/python -m playwright install chromium."
            ) from error
        raise PipelineError(f"Could not start Chromium: {str(error).splitlines()[0]}") from error


def populate_template_grid(page, plan, output):
    """Populate the single empty grid left by the explicit template."""
    from playwright.sync_api import expect

    grid = page.locator(".mstrmojo-UnitContainer-root:visible")
    expect(grid.first).to_be_visible(timeout=120000)
    if grid.count() != 1 or grid.get_attribute("aria-roledescription") != "Grid":
        # Prepared chart programs validate already-authored targets themselves.
        return
    placeholder = grid.get_by_text("Add 1 or more attributes and/or 1 or more metrics", exact=True)
    if not placeholder.count():
        return
    fields = [plan["attribute"]["name"], *(metric["name"] for metric in plan["metrics"])]
    if len(set(fields)) != len(fields):
        raise ValueError("Template grid requires distinct dataset field names")
    recipe = {
        "precondition": "One visible empty Grid with exactly the verified report dataset",
        "instructions": [
            {
                "operation": "double_click_dataset_field",
                "field": name,
                "selector": ".item.unit:visible",
            }
            for name in fields
        ],
        "verification": "Wait for each exact field to appear in the Grid before proceeding",
    }
    (output / "ui_bootstrap_instructions.json").write_text(json.dumps(recipe, indent=2) + "\n")
    for name in fields:
        field = page.locator(".item.unit:visible").filter(has=page.get_by_text(name, exact=True))
        expect(field).to_have_count(1, timeout=90000)
        field.dblclick()
        expect(grid.get_by_text(name, exact=True).first).to_be_visible(timeout=90000)
    print("Populated template Grid with the planned fields", flush=True)


def author_visuals(page, plan, output):
    from playwright.sync_api import expect

    expect.set_options(timeout=90000)
    program = instructions(plan)
    if plan.get("ui_instructions") != program:
        raise ValueError("Stored UI instructions differ from deterministic compilation")
    roots = page.locator(".mstrmojo-UnitContainer-root:visible")
    operations = []

    def text(value):
        return page.get_by_text(value, exact=True).filter(visible=True).last

    def chip(value):
        return page.locator(".mergedZone .item:visible").filter(
            has_text=re.compile("^" + r"\s+".join(re.escape(w) for w in value.split()) + "$")
        )

    def progress(index, operation):
        operations.append({"index": index, "operation": operation})
        (output / "ui_progress.json").write_text(
            json.dumps(
                {"index": index, "step": operation, "at": datetime.now(timezone.utc).isoformat()}
            )
            + "\n"
        )
        print(f"UI instruction {index}: {operation}", flush=True)

    def select(root):
        root.locator(".title-text .mstrmojo-EditableLabel").first.click()

    mixed = plan.get("revision") == "visual-mixed-v1"

    def duplicate(root, expected_count):
        box = root.bounding_box()
        root.hover(position={"x": box["width"] - 20, "y": 12})
        page.locator(".hover-menu-btn.visible").click()
        text("Duplicate").click()
        expect(roots).to_have_count(expected_count)

    def convert(root, command):
        if root.get_attribute("aria-roledescription") == command["expected_role"]:
            return
        root.locator(".title-text .mstrmojo-EditableLabel").first.click(button="right")
        text("Change Visualization").click()
        gallery = page.get_by_role("dialog", name="Visualization Gallery")
        expect(gallery).to_be_visible()
        gallery.get_by_role("tab", name=command["gallery_tab"], exact=True).click()
        gallery.get_by_role("button", name=command["gallery_button"], exact=True).click()
        expect(root).to_have_attribute("aria-roledescription", command["expected_role"])

    def rename(root, title):
        select(root)
        page.locator(".mstrmojo-VITitleToolbar .item.mnu:visible").last.click()
        text("Rename").click()
        edit = page.locator("[contenteditable=true]:visible")
        expect(edit).to_have_count(1)
        edit.fill(title)
        edit.press("Enter")
        expect(named_root(title) if mixed else root).to_have_attribute("aria-label", title)

    def named_root(title):
        return roots.and_(page.get_by_role("group", name=title, exact=True))

    def verify():
        expect(roots).to_have_count(len(program))
        boxes = []
        for command in program:
            root = named_root(command["title"]) if mixed else roots.nth(command["index"])
            expect(root).to_have_attribute("aria-label", command["title"])
            expect(root).to_have_attribute("aria-roledescription", command["expected_role"])
            if command["expected_role"] != "Pie Chart":
                expect(root).to_contain_text(command["retain_metric"])
            boxes.append(root.bounding_box())
        return boxes

    if roots.count() == len(program) and all(
        (
            (
                named_root(c["title"]).count() == 1
                and named_root(c["title"]).get_attribute("aria-roledescription")
                == c["expected_role"]
            )
            if mixed
            else roots.nth(i).get_attribute("aria-label") == c["title"]
            and roots.nth(i).get_attribute("aria-roledescription") == c["expected_role"]
        )
        for i, c in enumerate(program)
    ):
        return {"reused_existing_charts": True, "boxes": verify(), "operations": operations}
    expect(roots).to_have_count(1)
    # A partial run is not treated as a new grid, even when it has one chart.
    if roots.first.get_attribute("aria-roledescription") not in (None, "Grid"):
        raise ValueError("Unexpected initial visual; partial UI run requires review")
    if mixed:
        for index in range(1, len(program)):
            progress(index, "duplicate_full_grid")
            duplicate(roots.nth(index - 1), index + 1)
        for command in program:
            index = command["index"]
            progress(index, "name_grid_before_conversion")
            expect(text("Loading Data...")).to_be_hidden()
            tiles = sorted(
                [(item.bounding_box()["x"], item.get_attribute("id")) for item in roots.all()]
            )
            grid_id = tiles[index][1]
            if not grid_id or not re.fullmatch(r"[A-Za-z0-9_-]+", grid_id):
                raise ValueError("Copied grid lacks an editor element ID")
            rename(roots.and_(page.locator(f"#{grid_id}")), command["title"])
    for command in program:
        i = command["index"]
        if i and not mixed:
            progress(i, "duplicate_previous")
            duplicate(roots.nth(i - 1), i + 1)
        root = named_root(command["title"]) if mixed else roots.nth(i)
        select(root)
        if i and not mixed:
            progress(i, "replace_metric")
            chip(command["replace_metric"]).click(button="right")
            text("Replace With").click()
            text(command["retain_metric"]).click()
            expect(chip(command["retain_metric"])).to_have_count(1)
        if mixed:
            for name in command["remove_metrics"]:
                progress(i, "remove_grid_metric")
                field = page.locator(".outer-wrap:visible").filter(
                    has=page.get_by_text(name, exact=True)
                )
                expect(field).to_have_count(1)
                field.click(button="right")
                text("Remove").click()
                expect(field).to_have_count(0)
        progress(i, "change_visualization")
        convert(root, command)
        if not mixed and not i:
            for name in command["remove_metrics"]:
                progress(i, "remove_metric")
                chip(name).click(button="right")
                text("Remove").click()
                expect(chip(name)).to_have_count(0)
        if not mixed:
            progress(i, "rename")
            rename(root, command["title"])
    boxes = verify()
    progress(len(program), "save")
    page.locator(".save-button").click()
    expect(text("Saved Successfully")).to_be_visible(timeout=90000)
    page.screenshot(path=str(output / "authoring.png"), full_page=True)
    return {
        "reused_existing_charts": False,
        "boxes": boxes,
        "operations": operations,
        "layout_policy": "Strategy automatic tiling; source geometry not claimed",
    }


def set_graph_mark_color(page, root, color):
    from playwright.sync_api import expect

    def text(name):
        return page.get_by_text(name, exact=True).filter(visible=True).last

    root.locator(".title-text .mstrmojo-EditableLabel:visible").first.click()
    text("Format").click()
    page.locator('[aria-label="Text and Form"]:visible').click()
    if text("Entire Graph").is_visible():
        text("Entire Graph").click()
        text("Data Labels and Shapes").click()
    expect(text("Data Labels and Shapes")).to_be_visible()
    control = page.locator(".color-picker-opacity-layout:visible")
    opacity = control.count() == 1
    if not opacity:
        control = page.locator(".mstr-editor-color-picker:visible")
    expect(control).to_have_count(1)
    control.locator(".color-picker-arrow-button:visible").click()
    page.locator(".color-picker-toolbar .palette-mode:visible").click()
    entries = page.locator('input[id^="rc-editable-input-"]:visible')
    expect(entries).to_have_count(5 if opacity else 4)
    entries.first.fill(color.lstrip("#").upper())
    entries.first.press("Enter")
    rgb = tuple(int(color[j : j + 2], 16) for j in (1, 3, 5))
    expect(control.locator(".button-dropdown:visible")).to_have_css(
        "background-color", "rgb" + str(rgb)
    )
    root.locator(".title-text .mstrmojo-EditableLabel:visible").first.click()


def apply_mark_colors(page, plan, presentation, output):
    """Apply explicit constant source RGB colors through qualified Library controls."""
    from playwright.sync_api import expect

    if (
        presentation["plan_sha256"] != plan["plan_sha256"]
        or presentation["source_sha256"] != plan["source_sha256"]
    ):
        raise ValueError("Presentation requirements belong to another source/plan")
    roots = page.locator(".mstrmojo-UnitContainer-root:visible")
    expect(roots).to_have_count(len(plan["charts"]))
    applied = []
    for i, chart in enumerate(presentation["charts"]):
        if chart["mark_color"] is None:
            raise ValueError(
                "Source default color needs an explicit theme rule; no color substitution made"
            )
        root = roots.nth(i)
        expect(root).to_have_attribute("aria-label", chart["title"])
        set_graph_mark_color(page, root, chart["mark_color"])
        applied.append(
            {
                "title": chart["title"],
                "source_worksheet": chart["source_worksheet"],
                "mark_color": chart["mark_color"],
            }
        )
    page.locator(".save-button:visible").click()
    expect(page.get_by_text("Saved Successfully", exact=True).filter(visible=True)).to_be_visible(
        timeout=90000
    )
    report = {
        "source_sha256": presentation["source_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "applied": applied,
        "scope": "Explicit constant mark color only; not complete visual parity",
        "runtime": "Deterministic public Library UI controls; no AI",
    }
    (output / "presentation_applied.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def check_mixed_layout(page, plan):
    """Measure the reopened view's relative geometry instead of assuming tiling."""
    boxes = []
    for chart in plan["charts"]:
        element = page.locator(".mstrmojo-UnitContainer-root:visible").filter(
            has=page.get_by_text(chart["title"], exact=True)
        )
        box = element.bounding_box()
        if not box:
            raise ValueError("Reopened chart has no visible bounds")
        boxes.append(box)
    origin = min(box["x"] for box in boxes)
    span = max(box["x"] + box["width"] for box in boxes) - origin
    actual = [
        (round((box["x"] - origin) / span, 4), round(box["width"] / span, 4)) for box in boxes
    ]
    expected = [
        (chart["source_zone"]["x"] / 100000, chart["source_zone"]["w"] / 100000)
        for chart in plan["charts"]
    ]
    aligned = max(b["y"] for b in boxes) - min(b["y"] for b in boxes) <= 8
    aligned = aligned and max(b["height"] for b in boxes) - min(b["height"] for b in boxes) <= 8
    differences = [abs(a - e) for lhs, rhs in zip(actual, expected) for a, e in zip(lhs, rhs)]
    maximum = max(differences)
    return {
        "passed": aligned and maximum <= 0.045,
        "target": actual,
        "source": expected,
        "maximum_normalized_difference": maximum,
        "aligned_row": aligned,
        "scope": "Chart order, shared row and relative widths in reopened view",
    }

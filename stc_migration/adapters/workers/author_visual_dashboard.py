"""Deterministic headless UI fallback for two native horizontal bar charts.

No AI, browser-internal object mutation, or private HTTP authoring calls. Uses
normal Library controls. UI selectors are release-sensitive and fail closed.
"""

import json, re
from datetime import datetime, timezone
from stc_migration.adapters.strategy.model import GUID
from stc_migration.adapters.strategy.sdk import library_base
from stc_migration.adapters.strategy.settings import worker_settings as load_settings


def author(page, plan, output):
    from playwright.sync_api import expect

    expect.set_options(timeout=90000)
    operations = []

    def step(name):
        operations.append({"operation": name})
        (output / "ui_progress.json").write_text(
            json.dumps({"step": name, "at": datetime.now(timezone.utc).isoformat()})
            + "\n"
        )
        print("UI step: " + name, flush=True)

    roots = page.locator(".mstrmojo-UnitContainer-root:visible")

    def text(value):
        return page.get_by_text(value, exact=True).filter(visible=True).last

    def chip(value):
        return page.locator(".mergedZone .item:visible").filter(
            has_text=re.compile(
                "^" + r"\s+".join(re.escape(w) for w in value.split()) + "$"
            )
        )

    def select(root):
        root.locator(".title-text .mstrmojo-EditableLabel").first.click()

    def rename(root, value):
        select(root)
        page.locator(".mstrmojo-VITitleToolbar .item.mnu:visible").last.click()
        text("Rename").click()
        edit = page.locator("[contenteditable=true]:visible")
        expect(edit).to_have_count(1)
        edit.fill(value)
        edit.press("Enter")
        expect(root).to_have_attribute("aria-label", value)

    def verify():
        expect(roots).to_have_count(2)
        boxes = []
        for i, chart in enumerate(plan["charts"]):
            root = roots.nth(i)
            expect(root).to_have_attribute("aria-label", chart["title"])
            expect(root).to_have_attribute(
                "aria-roledescription", "Horizontal Bar Chart"
            )
            # Check rendered axes here; the public API verifier checks semantic IDs.
            # Selecting a chart can replace the legacy editor with its modern widget.
            expect(root).to_contain_text(chart["metric_name"])
            boxes.append(root.bounding_box())
        a, b = boxes
        if abs(a["y"] - b["y"]) > 3 or a["x"] + a["width"] > b["x"] + 3:
            raise ValueError("Target charts are not arranged side by side")
        return boxes

    if roots.count() == 2:
        return {
            "reused_existing_charts": True,
            "boxes": verify(),
            "operations": operations,
        }
    expect(roots).to_have_count(1)
    step("initial_grid")
    first = roots.first
    select(first)
    # Exactly the planned two-metric source grid is the only accepted starting state.
    for metric in plan["metrics"]:
        expect(
            page.locator(".mstrmojo-VIUnitList .item:visible")
            .filter(has_text=re.compile("^" + re.escape(metric["name"]) + "$"))
            .last
        ).to_be_visible()
    first.locator(".title-text .mstrmojo-EditableLabel").first.click(button="right")
    step("horizontal_bar")
    text("Change Visualization").click()
    gallery = page.get_by_role("dialog", name="Visualization Gallery")
    expect(gallery).to_be_visible()
    gallery.get_by_role("tab", name="Bar", exact=True).click()
    gallery.get_by_role("button", name="Horizontal Bar Chart", exact=True).click()
    expect(first).to_have_attribute("aria-roledescription", "Horizontal Bar Chart")
    expect(text("Loading Data...")).to_have_count(0)
    step("remove_second_metric")
    chip(plan["charts"][1]["metric_name"]).click(button="right")
    text("Remove").click()
    expect(chip(plan["charts"][1]["metric_name"])).to_have_count(0)
    step("rename_first")
    rename(first, plan["charts"][0]["title"])
    # Hovering the title exposes the standard More control (outside the canvas DOM).
    step("duplicate")
    bounds = first.bounding_box()
    first.hover(position={"x": bounds["width"] - 20, "y": 12})
    page.locator(".hover-menu-btn.visible").click()
    text("Duplicate").click()
    expect(roots).to_have_count(2)
    second = roots.nth(1)
    select(second)
    step("replace_second_metric")
    chip(plan["charts"][0]["metric_name"]).click(button="right")
    text("Replace With").click()
    text(plan["charts"][1]["metric_name"]).click()
    expect(chip(plan["charts"][1]["metric_name"])).to_have_count(1)
    expect(chip(plan["charts"][0]["metric_name"])).to_have_count(0)
    step("rename_second")
    rename(second, plan["charts"][1]["title"])
    step("verify_layout")
    boxes = verify()
    step("save")
    page.locator(".save-button").click()
    expect(text("Saved Successfully")).to_be_visible(timeout=90000)
    page.screenshot(path=str(output / "authoring.png"), full_page=True)
    return {"reused_existing_charts": False, "boxes": boxes, "operations": operations}


def author_visual_dashboard(*, dashboard, preserve_mark_colors, inspect_format):
    from playwright.sync_api import sync_playwright, expect

    root = dashboard
    plan = json.loads((root / "dashboard_plan.json").read_text())
    state = json.loads((root / "dashboard.json").read_text())
    from stc_migration.domain.visual_ir import GALLERY, instructions

    general = plan.get("revision") in ("visual-bars-v2", "visual-mixed-v1")
    if general:
        instructions(plan)
    if (
        state["plan_sha256"] != plan["plan_sha256"]
        or (not general and len(plan.get("charts", [])) != 2)
        or not GUID.fullmatch(state["dashboard_id"])
    ):
        raise ValueError("A matching qualified visual deployment plan is required")
    settings = load_settings()
    url = (
        library_base(settings["STRATEGY_LIBRARY_URL"])
        + "/app/"
        + settings["STRATEGY_PROJECT_ID"]
        + "/"
        + state["dashboard_id"]
    )
    evidence = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "dashboard_id": state["dashboard_id"],
        "plan_sha256": plan["plan_sha256"],
        "runtime": "deterministic Playwright headless UI automation",
        "public_chart_authoring_api": False,
        "status": "running",
        "phase": "starting",
    }
    if (root / "ui_authoring.json").exists():
        prior = json.loads((root / "ui_authoring.json").read_text())
        history = root / "ui_attempts"
        history.mkdir(exist_ok=True)
        attempt = history / (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".json"
        )
        attempt.write_text(json.dumps(prior, indent=2) + "\n")
    (root / "ui_authoring.json").write_text(json.dumps(evidence, indent=2) + "\n")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 1000})
        page = context.new_page()
        page.set_default_timeout(90000)
        try:

            def phase(value):
                evidence["phase"] = value
                (root / "ui_authoring.json").write_text(
                    json.dumps(evidence, indent=2) + "\n"
                )
                print("Browser phase: " + value, flush=True)

            print("Opening native dashboard", flush=True)
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            phase("page_loaded")
            # Wait for either the standard login form or the authenticated Edit control.
            page.locator(
                "#username:visible,.icon-info_edit:visible,.save-button:visible"
            ).first.wait_for(timeout=120000)
            if page.locator("#username:visible").count():
                phase("login_form")
                page.locator("#username").fill(settings["STRATEGY_USERNAME"])
                page.locator("#password").fill(settings["STRATEGY_PASSWORD"])
                page.locator("#loginButton").click()
                phase("login_submitted")
            page.locator(".icon-info_edit:visible,.save-button:visible").first.wait_for(
                timeout=120000
            )
            for close in page.locator("button._pendo-close-guide:visible").all():
                close.click()
            if not page.locator(".save-button:visible").count():
                page.locator(".icon-info_edit").click()
            page.locator(".save-button:visible").wait_for(timeout=120000)
            phase("editor_opened")
            print("Authoring compiled native visuals", flush=True)
            evidence["phase"] = "authoring"
            if state.get("dashboard_template_id"):
                from stc_migration.adapters.strategy.library_ui import populate_template_grid

                populate_template_grid(page, plan, root)
            if general:
                from stc_migration.adapters.strategy.library_ui import author_visuals

                evidence.update(author_visuals(page, plan, root))
            else:
                evidence.update(author(page, plan, root))
            if preserve_mark_colors:
                from stc_migration.domain.visual_presentation import requirements
                from stc_migration.adapters.strategy.library_ui import apply_mark_colors

                ir = json.loads((root / "source_ir.json").read_text())
                presentation = requirements(plan, ir)
                (root / "presentation_requirements.json").write_text(
                    json.dumps(presentation, indent=2) + "\n"
                )
                evidence["presentation"] = apply_mark_colors(
                    page, plan, presentation, root
                )
            if inspect_format:
                page.locator(".mstrmojo-UnitContainer-root:visible").first.locator(
                    ".title-text .mstrmojo-EditableLabel"
                ).first.click()
                page.get_by_text("Format", exact=True).filter(visible=True).last.click()
                controls = page.locator(
                    "button:visible,[role=button]:visible"
                ).evaluate_all(
                    '(items)=>items.map(e=>({text:e.innerText,title:e.title,label:e.getAttribute("aria-label"),class:e.className}))'
                )
                (root / "format_controls.json").write_text(
                    json.dumps(
                        {
                            "controls": controls,
                            "visible_text": page.locator("body").inner_text(),
                        },
                        indent=2,
                    )
                    + "\n"
                )
            if evidence["reused_existing_charts"]:
                page.locator(".save-button").click()
                expect(
                    page.get_by_text("Saved Successfully", exact=True).filter(
                        visible=True
                    )
                ).to_be_visible(timeout=90000)
                page.screenshot(path=str(root / "authoring.png"), full_page=True)
            evidence["status"] = "saved_and_dom_verified"
            evidence["browser_version"] = browser.version
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            expect(page.locator(".mstrmojo-UnitContainer-root:visible")).to_have_count(
                len(plan["charts"]), timeout=120000
            )
            for chart in plan["charts"]:
                item = page.locator(".mstrmojo-UnitContainer-root:visible").filter(
                    has=page.locator(".title-text").filter(has_text=chart["title"])
                )
                expect(item).to_have_attribute(
                    "aria-roledescription",
                    GALLERY[chart["visualization"]][2],
                    timeout=120000,
                )
                if chart["visualization"] != "pie":
                    expect(item).to_contain_text(chart["metric_name"], timeout=120000)
            page.screenshot(path=str(root / "dashboard.png"), full_page=True)
            if plan.get("revision") == "visual-mixed-v1":
                from stc_migration.adapters.strategy.library_ui import check_mixed_layout

                evidence["geometry"] = check_mixed_layout(page, plan)
            evidence["consumption_reopened"] = True
            evidence["completed_at"] = datetime.now(timezone.utc).isoformat()
            recipe = {
                "version": 1,
                "adapter_revision": plan["revision"],
                "plan_sha256": plan["plan_sha256"],
                "dashboard_id": state["dashboard_id"],
                "report_id": state["report_id"],
                "browser_version": browser.version,
                "executor": (
                    "stc_migration.adapters.strategy.library_ui.author_visuals"
                    if general
                    else "stc_migration.adapters.workers.author_visual_dashboard.author"
                ),
                "inputs": {
                    "charts": plan["charts"],
                    "compiled_operations": plan.get("ui_instructions", []),
                    "preserve_mark_colors": preserve_mark_colors,
                    "template_id": state.get("dashboard_template_id"),
                },
                "operations_executed": evidence["operations"],
                "verification": {
                    "reopened": True,
                    "screenshot": "dashboard.png",
                    "binding_readback": "chart_definition.json",
                    "reconciliation": "validation/reconciliation.json",
                },
            }
            bootstrap = root / "ui_bootstrap_instructions.json"
            if bootstrap.exists():
                recipe["inputs"]["template_grid"] = json.loads(bootstrap.read_text())
            if "geometry" in evidence:
                recipe["verification"]["geometry"] = evidence["geometry"]
            if "presentation" in evidence:
                recipe["presentation"] = evidence["presentation"]
            recipe_path = root / "visual-recipe.json"
            # A verification-only replay must not erase an earlier authoring trace.
            if not evidence["reused_existing_charts"] or not recipe_path.exists():
                temporary = recipe_path.with_suffix(".tmp")
                temporary.write_text(json.dumps(recipe, indent=2) + "\n")
                temporary.replace(recipe_path)
            (root / "ui_authoring.json").write_text(
                json.dumps(evidence, indent=2) + "\n"
            )
            print(json.dumps(evidence, indent=2), flush=True)
        except Exception as error:
            evidence.update(status="failed", error_type=type(error).__name__)
            if evidence.get("phase"):
                detail = str(error)
                for k, v in settings.items():
                    if v and re.search("PASSWORD|TOKEN|SECRET|USERNAME", k, re.I):
                        detail = detail.replace(v, "<redacted>")
                evidence["error_detail"] = detail[:5000]
                evidence["visible_control_counts"] = {
                    selector: page.locator(selector).count()
                    for selector in (
                        "#username:visible",
                        ".icon-info_edit:visible",
                        ".save-button:visible",
                        ".mstrmojo-UnitContainer-root:visible",
                    )
                }
                (root / "ui_failed_chips.json").write_text(
                    json.dumps(
                        page.locator(".mergedZone .item:visible").all_inner_texts(),
                        indent=2,
                    )
                )
            (root / "ui_authoring.json").write_text(
                json.dumps(evidence, indent=2) + "\n"
            )
            if not page.locator("input[type=password]:visible").count():
                page.screenshot(path=str(root / "ui_failure.png"))
            raise RuntimeError(
                "Chart UI automation failed ("
                + type(error).__name__
                + "); inspect local ui_authoring.json and screenshot"
            ) from None
        finally:
            context.close()
            browser.close()

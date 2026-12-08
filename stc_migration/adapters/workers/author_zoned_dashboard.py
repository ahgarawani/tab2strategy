"""Replay the deterministic native zoned dashboard recipe in Strategy Library."""

from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.evidence.run_store import locked, read, write
from stc_migration.adapters.strategy.sdk import library_base
from stc_migration.adapters.strategy.zoned_library_ui import ZonedEditor


def author_zoned_dashboard(
    *,
    dashboard,
    verify_actions,
    verify_only,
    add_headers,
    wire_actions,
    format_numbers,
    color_marks,
):
    from playwright.sync_api import sync_playwright

    out = dashboard
    plan, state = (read(out / name) for name in ("dashboard_plan.json", "dashboard.json"))
    if plan["revision"] != "zoned-mosaic-v1" or plan["plan_sha256"] != state["plan_sha256"]:
        raise ValueError("A matching native zoned dashboard deployment is required")
    settings = load_settings()
    url = (
        library_base(settings["STRATEGY_LIBRARY_URL"])
        + "/app/"
        + settings["STRATEGY_PROJECT_ID"]
        + "/"
        + state["dashboard_id"]
    )
    with locked(out), sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1920, "height": 1150})
            page.set_default_timeout(50000)
            page.goto(url, wait_until="domcontentloaded")
            page.locator("#username:visible,.icon-info_edit:visible").first.wait_for(timeout=120000)
            if page.locator("#username:visible").count():
                page.locator("#username").fill(settings["STRATEGY_USERNAME"])
                page.locator("#password").fill(settings["STRATEGY_PASSWORD"])
                page.locator("#loginButton").click()
            page.locator(".icon-info_edit:visible").wait_for(timeout=120000)
            for close in page.locator("button._pendo-close-guide:visible").all():
                close.click()
            if verify_actions:
                editor = ZonedEditor(page, plan, out)
                numbers = read(out / "action-checks.json")
                interaction = editor.verify_click_action(numbers)
                write(out / "browser-actions.json", interaction)
                layout = editor.measure_layout()
                layout.update(source_sha256=plan["source_sha256"], plan_sha256=plan["plan_sha256"])
                write(out / "layout-check.json", layout)
                page.screenshot(path=str(out / "dashboard.png"), full_page=True)
                accepted = (
                    numbers["passed"] and numbers["action_checks_passed"] and layout["passed"]
                )
                write(
                    out / "native-acceptance.json",
                    {
                        "profile": "native_types_bindings_and_layout",
                        "passed": accepted,
                        "dashboard_id": state["dashboard_id"],
                        "source_sha256": plan["source_sha256"],
                        "plan_sha256": plan["plan_sha256"],
                        "visuals": len(layout["charts"]),
                        "layout": "layout-check.json",
                        "values_and_filter_targets": "action-checks.json",
                        "browser_filter": "browser-actions.json",
                        "presentation": sorted(
                            read(out / "visual-recipe.json").get("extensions", {})
                        ),
                    },
                )
                return 0 if accepted else 2
            recipe_path = out / "visual-recipe.json"
            adding_extension = any((add_headers, wire_actions, format_numbers, color_marks))
            resume_verification = not adding_extension and recipe_path.is_file()
            if resume_verification:
                retained = read(recipe_path)
                if (
                    retained["plan_sha256"] != plan["plan_sha256"]
                    or retained["dashboard_id"] != state["dashboard_id"]
                ):
                    raise ValueError("Retained visual recipe belongs to a different dashboard plan")
            if verify_only or resume_verification:
                layout = ZonedEditor(page, plan, out).measure_layout()
                layout.update(source_sha256=plan["source_sha256"], plan_sha256=plan["plan_sha256"])
                page.screenshot(path=str(out / "dashboard.png"), full_page=True)
                write(out / "layout-check.json", layout)
                return 0 if layout["passed"] else 2
            editor = ZonedEditor(page, plan, out)
            try:
                editor.wait_for_data()
                page.locator(".icon-info_edit:visible").click()
                page.locator(".save-button:visible").wait_for(timeout=120000)
                editor.wait_for_data()
                extension = next(
                    (
                        (key, method)
                        for flag, key, method in (
                            (add_headers, "headers", editor.add_headers),
                            (wire_actions, "actions", editor.wire_actions),
                            (format_numbers, "numbers", editor.format_numbers),
                            (color_marks, "colors", editor.color_marks),
                        )
                        if flag
                    ),
                    None,
                )
                if extension:
                    recipe = read(out / "visual-recipe.json")
                    if recipe["plan_sha256"] != plan["plan_sha256"]:
                        raise ValueError("Retained visual recipe belongs to a different plan")
                    step, method = extension
                    if step in recipe.get("extensions", {}):
                        raise ValueError("This step was already applied to the saved dashboard")
                    method()
                    editor.save()
                    recipe.setdefault("extensions", {})[step] = editor.operations
                else:
                    recipe = editor.run()
            except Exception:
                if not page.locator("input[type=password]:visible").count():
                    page.screenshot(path=str(out / "zoned-editor-failure.png"))
                raise
            write(
                out / "visual-recipe.json",
                {
                    **recipe,
                    "executor": "stc_migration.adapters.strategy.zoned_library_ui.ZonedEditor",
                    "dashboard_id": state["dashboard_id"],
                    "version": 1,
                },
            )
            page.goto(url, wait_until="domcontentloaded")
            layout = ZonedEditor(page, plan, out).measure_layout()
            layout.update(source_sha256=plan["source_sha256"], plan_sha256=plan["plan_sha256"])
            page.screenshot(path=str(out / "dashboard.png"), full_page=True)
            write(out / "layout-check.json", layout)
            return 0 if layout["passed"] else 2
        finally:
            browser.close()

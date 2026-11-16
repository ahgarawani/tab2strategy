"""Release-sensitive public UI executor for compiled visual instructions.

No LLM calls, semantic choices, private authoring endpoints or browser object mutation.
Unknown/interrupted layouts stop for review instead of guessing a recovery action.
"""
import json
import re
from datetime import datetime, timezone
from .visual_ir import instructions


def author_visuals(page, plan, output):
    from playwright.sync_api import expect
    expect.set_options(timeout=90000)
    program = instructions(plan)
    if plan.get('ui_instructions') != program:
        raise ValueError('Stored UI instructions differ from deterministic compilation')
    roots = page.locator('.mstrmojo-UnitContainer-root:visible')
    def text(value):
        return page.get_by_text(value, exact=True).filter(visible=True).last
    def chip(value):
        return page.locator('.mergedZone .item:visible').filter(has_text=re.compile(
            '^' + r'\s+'.join(re.escape(w) for w in value.split()) + '$'))
    def progress(index, operation):
        (output / 'ui_progress.json').write_text(json.dumps({
            'index': index, 'step': operation, 'at': datetime.now(timezone.utc).isoformat()}) + '\n')
        print(f'UI instruction {index}: {operation}', flush=True)
    def select(root):
        root.locator('.title-text .mstrmojo-EditableLabel').first.click()
    def verify():
        expect(roots).to_have_count(len(program))
        boxes = []
        for command in program:
            root = roots.nth(command['index'])
            expect(root).to_have_attribute('aria-label', command['title'])
            expect(root).to_have_attribute('aria-roledescription', command['expected_role'])
            expect(root).to_contain_text(command['retain_metric'])
            boxes.append(root.bounding_box())
        return boxes
    if roots.count() == len(program) and all(
            roots.nth(i).get_attribute('aria-label') == c['title']
            and roots.nth(i).get_attribute('aria-roledescription') == c['expected_role']
            for i, c in enumerate(program)):
        return {'reused_existing_charts': True, 'boxes': verify()}
    expect(roots).to_have_count(1)
    # A partial run is not treated as a new grid, even when it has one chart.
    if roots.first.get_attribute('aria-roledescription') not in (None, 'Grid'):
        raise ValueError('Unexpected initial visual; partial UI run requires review')
    for command in program:
        i = command['index']
        if i:
            progress(i, 'duplicate_previous')
            previous = roots.nth(i-1)
            box = previous.bounding_box()
            previous.hover(position={'x': box['width']-20, 'y': 12})
            page.locator('.hover-menu-btn.visible').click()
            text('Duplicate').click()
            expect(roots).to_have_count(i+1)
        root = roots.nth(i)
        select(root)
        if i:
            progress(i, 'replace_metric')
            chip(command['replace_metric']).click(button='right')
            text('Replace With').click()
            text(command['retain_metric']).click()
            expect(chip(command['retain_metric'])).to_have_count(1)
        if root.get_attribute('aria-roledescription') != command['expected_role']:
            progress(i, 'change_visualization')
            root.locator('.title-text .mstrmojo-EditableLabel').first.click(button='right')
            text('Change Visualization').click()
            gallery = page.get_by_role('dialog', name='Visualization Gallery')
            expect(gallery).to_be_visible()
            gallery.get_by_role('tab', name=command['gallery_tab'], exact=True).click()
            gallery.get_by_role('button', name=command['gallery_button'], exact=True).click()
            expect(root).to_have_attribute('aria-roledescription', command['expected_role'])
        if not i:
            for name in command['remove_metrics']:
                progress(i, 'remove_metric')
                chip(name).click(button='right')
                text('Remove').click()
                expect(chip(name)).to_have_count(0)
        progress(i, 'rename')
        select(root)
        page.locator('.mstrmojo-VITitleToolbar .item.mnu:visible').last.click()
        text('Rename').click()
        edit = page.locator('[contenteditable=true]:visible')
        expect(edit).to_have_count(1)
        edit.fill(command['title']); edit.press('Enter')
        expect(root).to_have_attribute('aria-label', command['title'])
    boxes = verify()
    progress(len(program), 'save')
    page.locator('.save-button').click()
    expect(text('Saved Successfully')).to_be_visible(timeout=90000)
    page.screenshot(path=str(output / 'authoring.png'), full_page=True)
    return {'reused_existing_charts': False, 'boxes': boxes,
            'layout_policy': 'Strategy automatic tiling; source geometry not claimed'}


def apply_mark_colors(page, plan, presentation, output):
    """Apply explicit constant source RGB colors through qualified Library controls."""
    from playwright.sync_api import expect
    if presentation['plan_sha256']!=plan['plan_sha256'] or presentation['source_sha256']!=plan['source_sha256']:
        raise ValueError('Presentation requirements belong to another source/plan')
    roots=page.locator('.mstrmojo-UnitContainer-root:visible');expect(roots).to_have_count(len(plan['charts']))
    applied=[]
    for i,chart in enumerate(presentation['charts']):
        if chart['mark_color'] is None:raise ValueError('Source default color needs an explicit theme rule; no color substitution made')
        root=roots.nth(i);expect(root).to_have_attribute('aria-label',chart['title'])
        root.get_by_text(chart['title'],exact=True).first.click()
        page.get_by_text('Format',exact=True).filter(visible=True).last.click()
        page.locator('[aria-label="Text and Form"]:visible').click()
        if page.get_by_text('Entire Graph',exact=True).filter(visible=True).count():
            page.get_by_text('Entire Graph',exact=True).filter(visible=True).click()
            page.get_by_text('Data Labels and Shapes',exact=True).filter(visible=True).click()
        expect(page.get_by_text('Data Labels and Shapes',exact=True).filter(visible=True)).to_be_visible()
        page.locator('.color-picker-opacity-layout .color-picker-arrow-button:visible').click()
        page.locator('.color-picker-toolbar .palette-mode:visible').click()
        entries=page.locator('input[id^="rc-editable-input-"]:visible');expect(entries).to_have_count(5)
        entries.first.fill(chart['mark_color'].lstrip('#').upper());entries.first.press('Enter')
        rgb=tuple(int(chart['mark_color'][j:j+2],16) for j in (1,3,5))
        preview=page.locator('.color-picker-opacity-layout .button-dropdown:visible')
        expect(preview).to_have_css('background-color','rgb'+str(rgb))
        root.get_by_text(chart['title'],exact=True).first.click()
        applied.append({'title':chart['title'],'source_worksheet':chart['source_worksheet'],'mark_color':chart['mark_color']})
    page.locator('.save-button:visible').click()
    expect(page.get_by_text('Saved Successfully',exact=True).filter(visible=True)).to_be_visible(timeout=90000)
    report={'source_sha256':presentation['source_sha256'],'plan_sha256':plan['plan_sha256'],
            'applied':applied,'scope':'Explicit constant mark color only; not complete visual parity',
            'runtime':'Deterministic public Library UI controls; no AI'}
    (output/'presentation_applied.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

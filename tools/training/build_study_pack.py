"""Render original project study notes to standalone HTML and printable PDFs.

Optional document tooling only; not part of the migration runtime. Uses markdown2
from an isolated --target directory and the existing optional Playwright browser.
No vendor connection, credentials, external assets or courseware pages are loaded.
"""
import argparse
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
PARTS = [
    ('briefing', 'Quick reference', ROOT / 'docs/study/QUICK_REFERENCE.md'),
    ('guide', 'Technical study guide', ROOT / 'docs/training/DEMO_STUDY_GUIDE.md'),
    ('presentation', 'Presentation and Q&A', ROOT / 'docs/study/PRESENTATION_RUNBOOK.md'),
    ('labs', 'Hands-on labs', ROOT / 'docs/study/HANDS_ON_LABS.md'),
    ('exercises', 'Course exercise workbook', ROOT / 'docs/study/COURSE_EXERCISES.md'),
    ('courseware', 'Courseware reading map', ROOT / 'docs/study/COURSEWARE_READING_MAP.md'),
    ('quiz', 'Self-test and answers', ROOT / 'docs/study/SELF_TEST.md'),
]

CSS = """
@page { size: A4; margin: 17mm 15mm 19mm; }
* { box-sizing: border-box; }
body { color: #172c40; font: 10.5pt/1.45 Arial, sans-serif; margin: 0 auto; max-width: 1040px; padding: 30px; }
h1 { color: #113959; font-size: 25pt; line-height: 1.15; margin: 0 0 18px; }
h2 { color: #12597b; font-size: 15pt; line-height: 1.2; margin: 25px 0 11px; }
h3 { color: #12597b; font-size: 12pt; margin: 18px 0 8px; }
h1, h2, h3 { break-after: avoid; }
p, li { orphans: 3; widows: 3; }
li { margin: 5px 0; }
a { color: #126b8b; overflow-wrap: anywhere; }
table { border-collapse: collapse; width: 100%; margin: 16px 0; font-size: 9pt; line-height: 1.35; }
th { background: #e4eef5; text-align: left; color: #113959; }
th, td { border: 1px solid #ccd8e1; padding: 7px 8px; vertical-align: top; overflow-wrap: anywhere; }
tr { break-inside: avoid; }
thead { display: table-header-group; }
pre { background: #f1f5f8; border-left: 3px solid #3187a3; padding: 10px 12px; font: 8.3pt/1.38 monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
code { font-family: monospace; font-size: .92em; overflow-wrap: anywhere; }
pre code { font-size: inherit; }
blockquote { border-left: 3px solid #3187a3; margin: 16px 0; padding: 5px 15px; background: #f2f7fa; }
.cover { padding: 25px 0 35px; }
.eyebrow { color: #287f91; text-transform: uppercase; letter-spacing: 2px; font-size: 10pt; font-weight: bold; }
.subtitle { font-size: 17pt; line-height: 1.35; }
.notice { border: 1px solid #ccd8e1; padding: 15px; margin: 25px 0; }
.part { padding-top: 25px; margin-top: 30px; border-top: 2px solid #ccd8e1; }
.toc li { margin: 12px 0; }
.small { font-size: 9pt; color: #526b7e; }
@media print {
 body { max-width: none; padding: 0; }
 .cover { break-after: page; }
 .part { break-before: page; border-top: 0; margin-top: 0; padding-top: 0; }
 .part h1 { font-size: 23pt; }
 pre { border: 1px solid #ccd8e1; border-left: 3px solid #3187a3; }
}
"""


def render_section(markdown2, key, source):
    markup = str(markdown2.markdown(source.read_text(),
                                  extras=['tables', 'fenced-code-blocks', 'header-ids']))
    markup = re.sub(r'\bid="([^"]+)"', lambda m: f'id="{key}-{m[1]}"', markup)
    known = {p.resolve(): k for k, _, p in PARTS}

    def link(match):
        target = html.unescape(match[1])
        if '://' in target or target.startswith(('mailto:', 'data:')):
            return match[0]
        if target.startswith('#'):
            replacement = '#' + key + '-' + target[1:]
        else:
            local, _, fragment = target.partition('#')
            resolved = (source.parent / local).resolve()
            replacement = ('#' + known[resolved] if resolved in known else
                           resolved.as_uri() + ('#' + fragment if fragment else ''))
        return 'href="' + html.escape(replacement, quote=True) + '"'

    return re.sub(r'href="([^"]+)"', link, markup)


def document(body, css=CSS, title='STC migration presenter study pack'):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>' + html.escape(title) + '</title><style>' + css + '</style></head><body>'
            + body + '</body></html>')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/study')
    parser.add_argument('--render-deps', type=Path, default=ROOT / 'outputs/study_preparation/render_deps')
    parser.add_argument('--html-only', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(args.render_deps))
    try:
        import markdown2
    except ImportError:
        raise SystemExit('Install markdown2==2.5.4 into the isolated --render-deps directory')
    args.output.mkdir(parents=True, exist_ok=True)
    toc = ''.join(f'<li><a href="#{key}">{html.escape(title)}</a></li>' for key, title, _ in PARTS)
    cover = ('<section class="cover"><p class="eyebrow">STC / Tableau to Strategy</p>'
             '<h1>Understand it.<br>Rebuild it.<br>Present it.</h1>'
             '<p class="subtitle">Presenter study pack and hands-on rehearsal</p>'
             '<p>Prepared 14 November 2026</p><div class="notice">'
             '<strong>Tonight:</strong> read the quick reference and technical guide, '
             'rehearse the presentation, then rebuild a practice copy. '
             'Use the exact courseware pages for topics you need to strengthen.</div>'
             '<ol class="toc">' + toc + '</ol><p class="small">'
             'Original study notes based on the actual project and selected pages of the '
             '4,913-page supplied courseware. Manual exercises are not new vendor-validation claims. '
             'No credentials are included.</p></section>')
    sections = [(key, render_section(markdown2, key, path)) for key, _, path in PARTS]
    body = cover + ''.join(f'<section class="part" id="{key}">{markup}</section>'
                           for key, markup in sections)
    pack = args.output / 'PRESENTER_STUDY_PACK.html'
    pack.write_text(document(body))
    quick_css = CSS + """
@page { margin: 10mm 12mm; }
body { font-size: 9pt; line-height: 1.2; }
h1 { font-size: 19pt; margin-bottom: 10px; }
h2 { font-size: 11pt; margin: 12px 0 6px; }
p { margin: 7px 0; }
table { font-size: 8.1pt; margin: 9px 0; line-height: 1.2; }
th, td { padding: 4px 6px; }
li { margin: 2px 0; }
"""
    quick = args.output / 'QUICK_REFERENCE.html'
    quick.write_text(document(sections[0][1], quick_css, 'Migration demo quick reference'))
    if not args.html_only:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            # Prevent local document rendering from initiating network requests.
            context.route(re.compile(r'^https?://'), lambda route: route.abort())
            page = context.new_page()
            for source in (pack, quick):
                page.goto(source.resolve().as_uri(), wait_until='load')
                page.pdf(path=str(source.with_suffix('.pdf')), format='A4', print_background=True,
                         prefer_css_page_size=True, display_header_footer=source == pack,
                         header_template='<span></span>', footer_template=(
                             '<div style="width:100%;text-align:center;font-size:8px;color:#526b7e">'
                             'STC migration study notes · <span class="pageNumber"></span> / '
                             '<span class="totalPages"></span></div>'))
            context.close()
            browser.close()
    print(json.dumps({'html': str(pack), 'pdf': None if args.html_only else str(pack.with_suffix('.pdf'))}))


if __name__ == '__main__':
    main()

"""Build one focused manual as PDF, standalone HTML and editable Word.

Local document tooling only. Does not run lessons, execute archive code, connect
vendors, load .env, or change the existing presenter pack.
"""
import argparse
import html
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'docs/study/FOCUSED_STRATEGY_COURSE.md'
MARKER='<!-- GENERATED APPENDICES -->'
PDF_REL='../../project_init/Combined_Strategy_Education_Courseware.pdf'


def location(course):
    path,start=course['path'],course['start']
    if path=='Semantic Layer Fundamentals':return '2, 3, 4, 7, 8, 11.6'
    if path=='Departmental Analyst':
        return {8:'5.1',80:'3',132:'5.2–5.3',372:'5.3–5.4',508:'6.1–6.3',642:'6.4',690:'7',764:'11.5'}[start]
    if path=='Enterprise Analyst':
        return {828:'3 — priority chapter',966:'4.1',1050:'4.2',1194:'6.1–6.2',1306:'6.3',1450:'6.4',1518:'7.4',1634:'7.5',1698:'7.5',1764:'7.1, 7.6',1832:'11.2',1946:'11.2',2044:'11.1',2076:'11.3 — web only',2218:'11.4'}[start]
    if path=='Workshops':return '9, workshop '+course['title'].split('.')[0]
    if path=='Developer':return '10.'+course['title'].split('.')[0]
    return '2.3–2.4' if start==3520 else '8 — non-mobile security'


def appendices(config):
    courses=config['courses']
    lines=[MARKER,'','## Appendix A. Original course coverage','',
           'All 41 selected source courses are represented below. Page numbers link to the supplied combined PDF. The study order above intentionally differs from the source order.','',
           '| Original path | Original course | PDF viewer pages | Condensed sections |',
           '|---|---|---|---|']
    for c in courses:
        lines.append(f"| {c['path']} | {c['title']} | [{c['start']}–{c['end']}]({PDF_REL}#page={c['start']}) | {location(c)} |")
    lines+=['','## Appendix B. Original exercise locator','',
            'Use the full original procedure when its sandbox/data objects are available. The main chapters provide condensed/adapted practice and independent checkpoints; this locator preserves the remaining original exercise choices. Repeated access/login exercises, starting a Linux terminal and mobile-specific exercises are omitted. No item below is marked completed by inclusion here.','']
    count=0
    for c in courses:
        exercises=[];seen=set()
        for e in c['lessons']:
            title,page=e['title'],e['pdf_page']
            if not title.startswith(('Exercise:','Activity:')):continue
            if any(token in title.casefold() for token in ('access your','access library','connect to the linux terminal')):continue
            if 2175<=page<=2217 or 3728<=page<=3737 or 'mobile' in title.casefold():continue
            if (title,page) in seen:continue
            seen.add((title,page));exercises.append(e)
        if not exercises:continue
        lines += ['### '+c['path']+' — '+c['title'],'', '| Original exercise / activity | PDF page |','|---|---:|']
        for e in exercises:
            title=e['title'].removeprefix('Exercise: ').removeprefix('Activity: ').replace('|','\\|')
            lines.append(f"| {title} | [{e['pdf_page']}]({PDF_REL}#page={e['pdf_page']}) |")
        count+=len(exercises);lines.append('')
    lines += ['## Appendix C. Exercise file guide and dependency ledger','',
              'The resource preparer selects 50 original archive members. Paths and hashes are in `outputs/focused_course/resources/manifest.json`; originals remain byte-identical under `files/`. The checked CSVs and notebook are separately generated under `outputs/course_exercises/prepared`.','',
              '| Resource group | Supplied files / use | Important dependency |','|---|---|---|',
              '| Departmental | Restaurant Sales; Yearly Revenue | Available as standalone Excel practice; preserve invalid-date exceptions |',
              '| Enterprise import | Car Sales; importing NYC Health Inspection; original/updated QuarterlyRevenueForecast | Original linking exercises also need Tutorial actual-revenue objects |',
              '| Attributes / grouping / filters | Inspection Project Costs; VA Customer Count by Zip Codes; grouping NYC Health Inspection; two course-specific ZipCodes copies | Same basenames do not establish same lineage; additional project objects may be required |',
              '| Workshops | Three Hive CSVs; Supplier Report by Region; Branch Salaries & Benefits | Legacy document editors and Tutorial documents are not assumed present in Library-only trials |',
              '| Web write-back | Inventory Analysis/Management packages; inspection/photo query, transaction and image-viewer text files | Compatible transaction sandbox, write access and original source schema; do not execute against the POC warehouse |',
              '| Enterprise HyperIntelligence | AutoInsurance; Wines; CRM package; Sandbox connection package | Compatible card authoring, source objects and user access; not a migrated demo feature |',
              '| Developer SDK introduction | Latest_2025_v2 Embed Dashboard, Features and Visualization HTML | Inspect and adapt before serving; default sample environments are not the POC |',
              '| REST | cURL commands; original mstrio notebook; LootStats CSV/JSON/XLSX; PirateDataSchema; JSPushDataDemo ZIP | Original notebooks include writes; nested application ZIP is copied, not extracted/executed |',
              '| Embedding | Latest Dashboard/Features/Visualization and Workshop equivalents | Existing objects, supported embedding configuration and identity |',
              '| HyperSDK | index.html; Initialize.txt; Toggle.txt | Available cards and authorized environment |',
              '| Advanced SDK | Latest VisElementList.js; EChartBarLine ZIP/package | Compatible development/deployment tooling; a plug-in is not a generic native-layout authoring API |',
              '| Administrator 1 | code_snippet.txt; Item Analysis package | Admin rights and compatible source project; no sample script executed |','',
              'No dedicated Mosaic exercise dataset directory is present in the supplied ZIP. The course Pristine scenario is conceptual unless its actual assets/environment are separately available. Use the real diagnostic model for the adapted Mosaic exercises; do not invent Pristine source files. Many courses deliberately rely on prebuilt vendor Education objects rather than downloadable files.','',
              'The packages, HTML and code samples are study resources. Their extraction establishes neither supported import nor successful execution in the deployed release. Older 2023 duplicates, the mobile workbook, Windows/AD administration scripts, original backup ZIPs and unrelated infrastructure courses are outside this resource selection.','']
    return '\n'.join(lines),count


CSS='''
@page { size:A4; margin:17mm 15mm 18mm; }
* { box-sizing:border-box; }
body { font:10.5pt/1.42 Arial,sans-serif; color:#193148; max-width:1050px; margin:auto; padding:30px; }
h1 { font-size:27pt; line-height:1.15; color:#123d5a; }
h2 { font-size:20pt; line-height:1.2; color:#125e7c; margin-top:32px; break-before:page; }
h3 { font-size:13pt; color:#125e7c; margin-top:22px; }
h1,h2,h3 { break-after:avoid; }
p,li { orphans:3; widows:3; }
li { margin:5px 0; }
a { color:#126b8b; overflow-wrap:anywhere; }
table { width:100%; border-collapse:collapse; font-size:9pt; margin:14px 0; }
th,td { border:1px solid #c8d8e1; padding:6px 8px; vertical-align:top; overflow-wrap:anywhere; }
th { background:#e6f0f5; color:#143f5a; text-align:left; }
tr { break-inside:avoid; }
thead { display:table-header-group; }
pre { background:#f1f5f8; border-left:3px solid #298797; padding:10px; white-space:pre-wrap; overflow-wrap:anywhere; font:8.5pt/1.4 monospace; }
code { font-size:.92em; overflow-wrap:anywhere; }
pre code { font-size:inherit; }
.demo-verified { background:#daf1e5; color:#15593e; padding:2px 4px; }
.demo-local { background:#dfeefa; color:#164c78; padding:2px 4px; }
.demo-pending { background:#fff0cc; color:#77511a; padding:2px 4px; }
.course-practice { background:#ece8f8; color:#4d3678; padding:2px 4px; }
.toc { background:#f1f5f8; padding:16px 22px; margin:25px 0; }
.toc li { margin:7px 0; }
.notice { border:1px solid #b9d1dd; padding:14px; }
@media print { body { padding:0; max-width:none; } }
'''


def html_output(markdown2,source):
    markup=str(markdown2.markdown(source,extras=['tables','fenced-code-blocks','header-ids']))
    for phrase,cls in [('DEMO—VERIFIED','demo-verified'),('DEMO—LOCAL','demo-local'),('DEMO—PENDING','demo-pending'),('COURSE PRACTICE','course-practice')]:
        markup=markup.replace('<strong>'+phrase+':</strong>','<strong class="'+cls+'">'+phrase+':</strong>')
    headings=re.findall(r'<h2 id="([^"]+)">(.*?)</h2>',markup)
    toc='<nav class="toc"><strong>Contents</strong><ul>'+''.join('<li><a href="#'+key+'">'+title+'</a></li>' for key,title in headings)+'</ul></nav>'
    first=markup.find('<h2 ')
    markup=markup[:first]+toc+markup[first:]
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Focused Strategy course and exercises</title><style>'+CSS+'</style></head><body>'+markup+'</body></html>',markup


def word_output(markup,target):
    from docx import Document
    from docx.shared import Mm,Pt,RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from lxml import html as lxhtml
    doc=Document();section=doc.sections[0]
    section.page_width=Mm(210);section.page_height=Mm(297)
    section.top_margin=Mm(17);section.bottom_margin=Mm(18);section.left_margin=Mm(15);section.right_margin=Mm(15)
    normal=doc.styles['Normal'];normal.font.name='Calibri';normal.font.size=Pt(10.5)
    normal.paragraph_format.space_after=Pt(6)
    for name,size in [('Title',27),('Heading 1',20),('Heading 2',13),('Heading 3',11)]:
        style=doc.styles[name];style.font.name='Calibri';style.font.size=Pt(size);style.font.color.rgb=RGBColor.from_string('125E7C')
        style.paragraph_format.keep_with_next=True
    doc.styles['Heading 1'].paragraph_format.page_break_before=True
    footer=section.footer.paragraphs[0];footer.alignment=1
    footer.add_run('Strategy focused learning manual • ')
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
    tree=lxhtml.fragment_fromstring(markup,create_parent='div')
    ids={e.get('id'):'h'+str(i) for i,e in enumerate(tree.xpath('.//*[@id]'))}
    bookmark_id=0
    def inline(par,node,bold=False,italic=False,code=False):
        def add(text):
            if not text:return
            run=par.add_run(text);run.bold=bold;run.italic=italic
            if code:run.font.name='Consolas';run.font.size=Pt(9)
        add(node.text)
        for child in node:
            if child.tag=='a':
                link=OxmlElement('w:hyperlink');href=child.get('href','')
                if href.startswith('#') and href[1:] in ids:link.set(qn('w:anchor'),ids[href[1:]])
                else:link.set(qn('r:id'),par.part.relate_to(href,RT.HYPERLINK,is_external=True))
                run=OxmlElement('w:r');props=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'126B8B');props.append(color);run.append(props)
                text=OxmlElement('w:t');text.text=child.text_content();run.append(text);link.append(run);par._p.append(link)
            elif child.tag in ('strong','b','em','i','code','span'):
                start=len(par.runs)
                inline(par,child,bold or child.tag in ('strong','b'),italic or child.tag in ('em','i'),code or child.tag=='code')
                if child.get('class','').startswith('demo-') or child.get('class')=='course-practice':
                    from docx.enum.text import WD_COLOR_INDEX
                    for run in par.runs[start:]:run.font.highlight_color=WD_COLOR_INDEX.YELLOW if child.get('class')=='demo-pending' else WD_COLOR_INDEX.GRAY_25
            elif child.tag=='br':par.add_run().add_break()
            else:inline(par,child,bold,italic,code)
            add(child.tail)
    def block(node,parent=doc):
        nonlocal bookmark_id
        tag=node.tag
        if tag in ('h1','h2','h3','h4'):
            level=0 if tag=='h1' else min(int(tag[1])-1,3)
            par=parent.add_heading(node.text_content(),level)
            if node.get('id') in ids:
                start=OxmlElement('w:bookmarkStart');start.set(qn('w:id'),str(bookmark_id));start.set(qn('w:name'),ids[node.get('id')]);par._p.insert(1 if par._p.pPr is not None else 0,start)
                end=OxmlElement('w:bookmarkEnd');end.set(qn('w:id'),str(bookmark_id));par._p.append(end);bookmark_id+=1
        elif tag=='p':inline(parent.add_paragraph(),node)
        elif tag in ('ol','ul'):
            for li in node:
                par=parent.add_paragraph(style='List Number' if tag=='ol' else 'List Bullet');inline(par,li)
        elif tag=='table':
            rows=node.xpath('./thead/tr|./tbody/tr|./tr');table=parent.add_table(rows=0,cols=len(rows[0]));table.style='Table Grid'
            for ri,row in enumerate(rows):
                cells=table.add_row().cells
                for cell,src in zip(cells,row):
                    inline(cell.paragraphs[0],src,bold=src.tag=='th')
                    for par in cell.paragraphs:
                        par.paragraph_format.space_after=Pt(3)
                        for run in par.runs:run.font.size=Pt(8.5)
                    if ri==0:
                        shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E6F0F5');cell._tc.get_or_add_tcPr().append(shade)
                if ri==0:
                    repeat=OxmlElement('w:tblHeader');table.rows[0]._tr.get_or_add_trPr().append(repeat)
                prevent=OxmlElement('w:cantSplit');table.rows[-1]._tr.get_or_add_trPr().append(prevent)
            parent.add_paragraph()
        elif tag=='pre':
            par=parent.add_paragraph();run=par.add_run(node.text_content());run.font.name='Consolas';run.font.size=Pt(8)
        elif tag in ('nav','blockquote','div'):
            for child in node:block(child,parent)
    for child in tree:block(child)
    doc.core_properties.title='Strategy: focused lessons and practical workbook'
    doc.core_properties.subject='Requested course paths, condensed lessons, exercises and migration-demo evidence'
    doc.core_properties.author='STC migration POC'
    doc.save(target)


def main():
    p=argparse.ArgumentParser();p.add_argument('--render-deps',type=Path,default=ROOT/'outputs/study_preparation/render_deps');p.add_argument('--html-only',action='store_true');args=p.parse_args()
    sys.path.insert(0,str(args.render_deps));import markdown2
    config=json.loads((ROOT/'config/focused_course_scope.json').read_text())
    appendix,exercise_count=appendices(config)
    source=SOURCE.read_text().split(MARKER)[0].rstrip()+'\n\n'+appendix
    SOURCE.write_text(source)
    standalone,markup=html_output(markdown2,source)
    target=SOURCE.with_suffix('.html');target.write_text(standalone)
    word_output(markup,SOURCE.with_suffix('.docx'))
    if not args.html_only:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True);context=browser.new_context()
            context.route(re.compile(r'^https?://'),lambda route:route.abort())
            page=context.new_page();page.goto(target.resolve().as_uri(),wait_until='load')
            page.pdf(path=str(SOURCE.with_suffix('.pdf')),format='A4',prefer_css_page_size=True,print_background=True,
              outline=True,tagged=True,
              display_header_footer=True,header_template='<span></span>',footer_template='<div style="width:100%;text-align:center;font-size:8px;color:#526b7e">Focused Strategy course • <span class="pageNumber"></span> / <span class="totalPages"></span></div>')
            context.close();browser.close()
    report={'courses':len(config['courses']),'original_nonsetup_exercises_indexed':exercise_count,'source':str(SOURCE),
            'pdf':str(SOURCE.with_suffix('.pdf')),'word':str(SOURCE.with_suffix('.docx')),
            'scope':'Original condensed lessons and adapted exercises; no additional vendor validation'}
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()

"""Development-only headless UI console for qualifying public formatting controls.

No AI calls, private endpoints or DOM state mutation. Actions arrive on stdin;
production automation uses reviewed deterministic rules, not this console.
"""
import argparse,json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from service.adapters.settings import worker_settings as load_settings
from service.adapters.strategy_sdk import library_base
p=argparse.ArgumentParser();p.add_argument('--dashboard',type=Path,required=True);a=p.parse_args()
s=load_settings();state=json.loads((a.dashboard/'dashboard.json').read_text());url=library_base(s['STRATEGY_LIBRARY_URL'])+'/app/'+s['STRATEGY_PROJECT_ID']+'/'+state['dashboard_id']
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1600,'height':1000});page.set_default_timeout(30000)
 page.goto(url,wait_until='domcontentloaded',timeout=120000)
 page.locator('#username:visible,.icon-info_edit:visible,.save-button:visible').first.wait_for(timeout=120000)
 if page.locator('#username:visible').count():
  page.locator('#username').fill(s['STRATEGY_USERNAME']);page.locator('#password').fill(s['STRATEGY_PASSWORD']);page.locator('#loginButton').click()
 page.locator('.icon-info_edit:visible,.save-button:visible').first.wait_for(timeout=120000)
 for button in page.locator('button._pendo-close-guide:visible').all():button.click()
 if not page.locator('.save-button:visible').count():page.locator('.icon-info_edit').click()
 page.locator('.save-button:visible').wait_for(timeout=120000)
 print('READY',flush=True)
 for line in sys.stdin:
  try:
   cmd=json.loads(line);op=cmd['op']
   if op=='exit':break
   if op=='text':print(page.locator('body').inner_text()[-8000:],flush=True)
   elif op=='click':page.locator(cmd['selector']).nth(cmd.get('index',0)).click();print('clicked',flush=True)
   elif op=='text_click':page.get_by_text(cmd['text'],exact=True).filter(visible=True).nth(cmd.get('index',0)).click();print('clicked',flush=True)
   elif op=='fill':page.locator(cmd['selector']).nth(cmd.get('index',0)).fill(cmd['value']);print('filled',flush=True)
   elif op=='press':page.locator(cmd['selector']).nth(cmd.get('index',0)).press(cmd['key']);print('pressed',flush=True)
   elif op=='controls':print(json.dumps(page.locator('input:visible,[role=combobox]:visible,button:visible,[role=button]:visible').evaluate_all('(items)=>items.map(e=>({tag:e.tagName,text:e.innerText,title:e.title,label:e.getAttribute("aria-label"),class:e.className,type:e.type}))')),flush=True)
   elif op=='inspect':print(json.dumps(page.locator(cmd['selector']).evaluate_all('(items)=>items.map(e=>e.outerHTML.slice(0,12000))')),flush=True)
   elif op=='screenshot':page.screenshot(path=str(a.dashboard/'format_debug.png'));print('captured',flush=True)
   else:raise ValueError('Unsupported development action')
  except Exception as error:print('ERROR '+type(error).__name__,flush=True)
 browser.close()

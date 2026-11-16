"""A native bar whose dataset must reference an accepted cached Mosaic model."""
from hashlib import sha256
import json
from .strategy_dashboard import plan_grid
from .visual_ir import instructions


def plan_mosaic_visual(ir, model, worksheet, dashboard, folder, target_name=None):
    if not all(model.get(k) for k in ('committed', 'published', 'query_verified', 'reconciliation_passed')):
        raise ValueError('A published, queried and reconciled Mosaic model is required; no SQL fallback')
    selected = [d for d in ir['dashboards'] if d['name'] == dashboard]
    if len(selected) != 1:
        raise ValueError('Select one source dashboard')
    sheets = [s for s in ir['worksheets'] if s['name'] == worksheet]
    if len(sheets) != 1 or any(m not in ('Bar', 'Automatic') for m in sheets[0]['mark_types']):
        raise ValueError('A native source bar worksheet is required')
    if sheets[0].get('sorts') or any(sheets[0].get('encodings', [])):
        raise ValueError('Additional visual encodings and sorts need a qualified rule')
    def walk(zones):
        for z in zones:
            yield z
            yield from walk(z.get('children', []))
    zones = [z for z in walk(selected[0].get('desktop_zones', [])) if z.get('name')]
    if len(zones) != 1 or zones[0]['name'] != worksheet:
        raise ValueError('This Mosaic visual adapter requires one worksheet zone')
    plan = plan_grid(ir, model, worksheet, folder)
    plan.pop('plan_sha256'); plan.pop('name')
    plan.update(revision='visual-bars-v2', source_dashboard=dashboard,
                target_mode='mosaic', consumes_mosaic_model=True,
                required_binding='published_mosaic_model',
                charts=[{'source_worksheet': worksheet, 'title': worksheet,
                         'metric_source_id': plan['metrics'][0]['source_id'],
                         'metric_name': plan['metrics'][0]['name'],
                         'group_name': plan['attribute']['name'], 'visualization': 'horizontal_bar',
                         'source_zone': {k: zones[0].get(k) for k in ('x','y','w','h')}}],
                limitations=['Qualified cached-model single horizontal bar; no SQL fallback',
                             'Complete font/layout/interaction parity is not established'])
    plan['ui_instructions'] = instructions(plan)
    if target_name: plan['target_name'] = target_name
    plan['plan_sha256'] = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan['name'] = (target_name or dashboard) + ' ' + plan['plan_sha256'][:8]
    return plan


def reference_source(ir, plan):
    """Physical comparison source, never a replacement for the bound model."""
    if (plan.get('target_mode') != 'mosaic' or plan.get('consumes_mosaic_model') is not True
            or ir['source_sha256'] != plan['source_sha256'] or len(ir['sources']) != 1):
        raise ValueError('A matching single-source Mosaic visual IR is required')
    namespace, table = ir['sources'][0]['table'].split('.')
    return {'namespace': namespace, 'table': table}

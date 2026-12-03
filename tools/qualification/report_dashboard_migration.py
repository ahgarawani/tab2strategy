"""Summarize the exact scope and hash the artifacts for a native-grid migration."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--dashboard', type=Path, required=True)
    root = parser.parse_args().dashboard
    state = json.loads((root / 'dashboard.json').read_text()); plan = json.loads((root / 'dashboard_plan.json').read_text())
    validation = json.loads((root / 'validation/reconciliation.json').read_text())
    if (state['plan_sha256'] != plan['plan_sha256'] or validation['plan_sha256'] != plan['plan_sha256']
            or validation['source_sha256'] != plan['source_sha256'] or validation['dashboard_id'] != state['dashboard_id']):
        raise ValueError('Validation belongs to another source/target plan')
    ui_path=root/'ui_authoring.json'
    ui=json.loads(ui_path.read_text()) if ui_path.exists() else None
    visual_verified=bool(ui and ui.get('status')=='saved_and_dom_verified'
                         and ui.get('plan_sha256')==plan['plan_sha256'] and ui.get('dashboard_id')==state['dashboard_id'])
    report = {'source_sha256':plan['source_sha256'], 'source_worksheet':plan.get('worksheet'),
              'source_dashboard':plan.get('source_dashboard'),
              'plan_sha256':plan['plan_sha256'], 'dashboard_id':state['dashboard_id'], 'report_id':state['report_id'],
              'target_mode':plan.get('target_mode','mosaic'), 'binding_scope':state['binding_scope'],
              'consumes_mosaic_model':plan.get('consumes_mosaic_model',True),
              'source_visual_fidelity_verified':False, 'workbook_migration_complete':False,
              'selected_chart_structure_verified':visual_verified,
              'pixel_perfect_verified':False, 'ui_authoring_evidence':ui,
              'runtime':('Deterministic Python with headless browser UI authoring; no AI runtime'
                         if visual_verified else 'Deterministic Python; no AI runtime; UI authoring not verified'),
              'fresh_session_reopened':state.get('fresh_session_reopened',False),
              'numerical_reconciliation_passed':validation['passed'], 'validation':validation,
              'library_url':state.get('library_url'), 'limitations':plan['limitations'],
              'automation':[
                  {'step':'Native workbook metadata and canonical IR','status':'automated'},
                  {'step':'Supported metric conversion and report authoring','status':'automated_verified_subset'},
                  {'step':'Persistent dashboard creation and reopen','status':'automated_verified'},
                  {'step':'Actual visualization reconciliation','status':'automated_verified_context' if validation['passed'] else 'failed'},
                  {'step':'Tableau reference export acquisition','status':'manual_source_fixture'},
                  {'step':'Selected chart types/titles/side-by-side layout','status':'automated_ui_fallback_verified' if visual_verified else 'not_verified'},
                  {'step':'General formatting and interactions','status':'not_implemented'}],
              'object_mappings':[
                  {'kind':'attribute',**state['report_attribute'],'target_scope':state['binding_scope']},
                  *[{'kind':'metric',**m,'target_scope':state['binding_scope']} for m in state['report_metrics']]]}
    (root / 'migration_report.json').write_text(json.dumps(report,indent=2)+'\n')
    files = [p for p in root.rglob('*') if p.is_file() and p.name != 'manifest.json' and not p.name.endswith('.tmp')]
    (root / 'manifest.json').write_text(json.dumps({'source_sha256':plan['source_sha256'], 'artifacts':{
        str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in sorted(files)}},indent=2)+'\n')
    print(json.dumps({'dashboard_id':state['dashboard_id'],'reconciliation_passed':validation['passed'],
                      'consumes_mosaic_model':report['consumes_mosaic_model'],'report':str(root/'migration_report.json')},indent=2))


if __name__ == '__main__': main()

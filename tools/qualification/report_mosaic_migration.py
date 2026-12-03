"""Summarize source-to-target mappings and the exact validation coverage achieved."""
import argparse,json
from pathlib import Path
from hashlib import sha256


def main():
    p=argparse.ArgumentParser();p.add_argument('--deployment',type=Path,required=True);args=p.parse_args()
    root=args.deployment;state=json.loads((root/'deployment.json').read_text());plan=json.loads((root/'plan.json').read_text())
    validations=[]
    for file in sorted((root/'validation').glob('*/reconciliation.json')):
        result=json.loads(file.read_text())
        if result['model_id']!=state['model_id'] or result['source_sha256']!=plan['source_sha256']:
            raise ValueError('Validation evidence belongs to a different source/model')
        validations.append({'artifact':str(file.relative_to(root)),**result})
    strict_checks=[]
    for file in sorted((root/'validation').glob('*/strict_precision_*.json')):
        check=json.loads(file.read_text())
        if check['model_id']!=state['model_id'] or check['source_sha256']!=plan['source_sha256']:
            raise ValueError('Strict validation evidence belongs to another source/model')
        strict_checks.append({'artifact':str(file.relative_to(root)),**check})
    mappings=[{'kind':'attribute','source_id':a['source_id'],'source_column':a['column'],
               'target_id':a['id'],'target_name':a['name'],'status':'created'} for a in state['attributes']]
    for metric in state['metrics']:
        evidence=[]
        for result in validations:
            column=result.get('metric_columns',{}).get(metric['name'])
            if column:
                for platform in ('sql','tableau'):
                    if column in result[platform]:
                        check=result[platform][column]
                        evidence.append({'against':platform,'group_column':result['group_column'],
                                         'groups':check['target_rows'],'passed':check['passed'],
                                         'absolute_tolerance':check['tolerance_absolute'],
                                         'maximum_absolute_difference':check.get('maximum_absolute_difference'),
                                         'artifact':result['artifact']})
        mappings.append({'kind':'metric','source_id':metric['source_id'],'source_name':metric['caption'],
                         'source_formula':metric['source_formula'],'target_formula':metric['formula'],
                         'target_id':metric['id'],'target_name':metric['name'],
                         'status':metric['status'],'validation':evidence})
    mappings += [{'kind':'calculation',**x,'target_id':None} for x in plan['exceptions'] if 'source_id' in x]
    (root/'deployed_object_mappings.json').write_text(json.dumps(mappings,indent=2)+'\n')
    report={'source_sha256':plan['source_sha256'],'plan_sha256':plan['plan_sha256'],
            'model_id':state['model_id'],'model_name':plan['name'],
            'runtime':'Deterministic Python scripts; no AI or Desktop UI runtime',
            'committed':state['committed'],'serve_mode':plan.get('serve_mode','connect_live'),
            'cache_publication':state.get('publication_status','not_verified'),
            'vendor_query_verified':state.get('query_verified',False),
            'active_profile_validation_passed':bool(validations) and all(v['passed'] for v in validations),
            'full_precision_rate_verified':False,'workbook_migration_complete':False,
            'deployed_attributes':len(state['attributes']),'deployed_metrics':len(state['metrics']),
            'automation':[
                {'step':'Local TWB extraction and typed IR','status':'automated'},
                {'step':'Calculation conversion','status':'partial','deployed':len(state['metrics'])},
                {'step':'Mosaic semantic deployment','status':'automated_verified_subset'},
                {'step':'Result querying/reconciliation','status':'automated_verified_contexts'},
                {'step':'Saved Tableau crosstab acquisition','status':'manual_source_fixture'},
                {'step':'Dashboard authoring/interactions','status':'not_implemented'}],
            'strict_validation_checks':strict_checks,
            'validation_contexts':validations,'exceptions':plan['exceptions'],
            'ossie_import':'not_attempted; direct modeling APIs used',
            'dashboard_migration':'Not performed by this semantic deployment; separate native-grid adapter requires its own evidence',
            'limits':['Single direct PostgreSQL source', 'PostgreSQL ApplyAgg subset only',
                      'No filtered/parameter/interaction/LOD/table-calculation equivalence claim',
                      'Saved Tableau exports cover only the contexts listed in validation_contexts',
                      'Same-plan reruns verified; cross-revision reuse and concurrent runs not supported',
                      'Active profile tolerances do not override retained stricter validation failures']}
    (root/'migration_report.json').write_text(json.dumps(report,indent=2)+'\n')
    files=[p for p in root.rglob('*') if p.is_file() and p != root/'manifest.json' and not p.name.endswith('.tmp')]
    manifest={'source_sha256':plan['source_sha256'],'artifacts':{
        str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in sorted(files)}}
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['model_id','model_name','committed','vendor_query_verified',
                                          'active_profile_validation_passed','deployed_attributes','deployed_metrics']},indent=2))


if __name__=='__main__':main()

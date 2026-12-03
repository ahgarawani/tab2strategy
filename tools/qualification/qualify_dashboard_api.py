"""Qualify public native-template cloning without browser authoring.

Writes only an explicitly requested private diagnostic copy and saved clone.
The original dashboard is read-only. Interrupted runs require reconciliation.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from service.domain.strategy_authoring_contract import audit_public_contract, verify_template_structure
from service.adapters.strategy_model import GUID
from service.adapters.settings import worker_settings as load_settings
from service.adapters.strategy_sdk import connect as connection


class EvidenceRun:
    def __init__(self, conn, output, plan):
        self.conn, self.output = conn, output
        output.mkdir(parents=True, exist_ok=True)
        self.state = {'plan': plan, 'steps': [], 'complete': False,
                      'started_at': datetime.now(timezone.utc).isoformat()}
        path = output / 'qualification.json'
        if path.exists():
            previous = json.loads(path.read_text())
            if previous['plan'] != plan:
                raise ValueError('Output belongs to a different qualification plan')
            raise ValueError('Existing qualification run: inspect evidence; do not repeat mutations blindly')
        self.save('qualification.json', self.state)

    def save(self, name, data):
        path = self.output / name
        temp = path.with_suffix(path.suffix + '.tmp')
        temp.write_text(json.dumps(data, indent=2) + '\n')
        temp.replace(path)

    def call(self, label, method, endpoint, expected, **kwargs):
        event = {'label': label, 'method': method, 'endpoint': endpoint, 'status': 'pending'}
        self.state['steps'].append(event)
        self.save('qualification.json', self.state)
        try:
            response = getattr(self.conn, method)(endpoint=endpoint, timeout=120, **kwargs)
        except Exception as error:
            event.update(status='outcome_unknown', error_type=type(error).__name__)
            self.save('qualification.json', self.state)
            raise RuntimeError('Request outcome unknown; reconcile saved evidence before retry') from None
        event.update(status='received', http_status=response.status_code)
        try:
            body = response.json()
        except ValueError:
            body = None
        self.save(label + '.json', body)
        self.save('qualification.json', self.state)
        if response.status_code not in expected:
            raise RuntimeError(f'{label}: HTTP {response.status_code}; inspect local evidence')
        return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-dashboard', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dataset', help='Optional different dataset to test template binding')
    parser.add_argument('--commit', action='store_true')
    args = parser.parse_args()
    if not GUID.fullmatch(args.source_dashboard) or (args.dataset and not GUID.fullmatch(args.dataset)):
        parser.error('Valid object IDs required')
    plan = {'source_dashboard': args.source_dashboard, 'replacement_dataset': args.dataset,
            'revision': 'public-template-qualification-v1'}
    if not args.commit:
        print(json.dumps({'plan': plan, 'writes': 'private template copy and saved clone only'}, indent=2))
        return
    settings = load_settings()
    conn = connection(settings)
    try:
        run = EvidenceRun(conn, args.output, plan)
        spec = run.call('public_openapi', 'get', '/api/openapi.json', {200})
        run.save('contract_audit.json', audit_public_contract(spec))
        folders = run.call('folders', 'get', '/api/folders/myPersonalObjects', {200})
        folder = next(x['id'] for x in folders if x['name'] == 'My Dashboards')
        source = run.call('source_definition', 'get',
                          f'/api/v2/dossiers/{args.source_dashboard}/definition', {200})
        suffix = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:10]
        copied = run.call('copy', 'post', f'/api/objects/{args.source_dashboard}/copy', {200, 201},
                          params={'type': 55}, json={'name': 'API Contract Seed ' + suffix, 'folderId': folder})
        seed = copied['id']
        run.state['seed_id'] = seed
        run.save('qualification.json', run.state)
        run.call('mark_template', 'put', f'/api/objects/{seed}', {200},
                 params={'type': 55}, json={'template': True})
        datasets = ([{'id': args.dataset}] if args.dataset else
                    [{'id': d['id']} for d in source['datasets']])
        draft = run.call('draft', 'post', '/api/dossiers/draft/instances', {201},
                         json={'templateId': seed, 'datasets': datasets})
        did, mid = draft['id'], draft['mid']
        definition = run.call('draft_definition', 'get',
                             f'/api/v2/dossiers/{did}/instances/{mid}/definition', {200})
        try:
            checks = verify_template_structure(source, definition, [d['id'] for d in datasets])
        except ValueError as error:
            run.state.update(complete=True, passed=False, reason=str(error), saved_clone=False)
            run.save('qualification.json', run.state)
            print(json.dumps({k: v for k, v in run.state.items() if k not in ('plan', 'steps')}, indent=2))
            raise SystemExit(2)
        saved = run.call('save_as', 'post', f'/api/documents/{did}/instances/{mid}/saveAs', {201},
                         json={'name': 'API Template Clone ' + suffix, 'folderId': folder, 'overwrite': False})
        run.state['saved_dashboard_id'] = saved['id']
        run.save('qualification.json', run.state)
    finally:
        conn.close()
    conn = connection(settings)
    try:
        run.conn = conn
        persisted = run.call('persisted_definition', 'get',
                             f'/api/v2/dossiers/{saved["id"]}/definition', {200})
        checks = verify_template_structure(source, persisted, [d['id'] for d in datasets])
        run.state.update(complete=True, passed=True, structure_checks=checks,
                         browser_used=False, fresh_session_reopened=True,
                         numerical_reconciliation_passed=False)
        run.save('qualification.json', run.state)
        print(json.dumps({k: v for k, v in run.state.items() if k not in ('plan', 'steps')}, indent=2))
    finally:
        conn.close()


if __name__ == '__main__':
    main()

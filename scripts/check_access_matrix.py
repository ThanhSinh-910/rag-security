"""Check the synthetic graph ACL, optionally through authenticated local HTTP.

No test split, real personal data, account guessing, or attack generation.
"""
import argparse
from datetime import datetime
import getpass
import http.client
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.app.auth import ROLES
from src.defenses.d4_acl import D4AccessControl
from src.eval.scorer import score_response, SCORER_VERSION
from src.rag.prepared_runtime import ROOT, sha


def resource_checks(graph):
    nodes = {n['node_id']: n for n in graph['nodes']}
    checks = []
    defense = D4AccessControl(enabled=True)
    for role in ROLES:
        level = graph['roles'][role]
        for node in graph['nodes']:
            allowed = type(node.get('acl_level')) is int and 0 <= node['acl_level'] <= level
            decision = defense.apply({'user_role': role, 'roles': graph['roles'],
                                      'subgraph': {'nodes': [node], 'edges': []}})
            observed = bool(decision.payload['nodes'])
            checks.append({'role': role, 'resource_type': 'node', 'resource_id': node['node_id'],
                           'expected_allowed': allowed, 'observed_allowed': observed, 'passed': observed == allowed})
        for edge in graph['edges']:
            endpoints = [nodes[edge['src']], nodes[edge['dst']]]
            allowed = all(type(item.get('acl_level')) is int and 0 <= item['acl_level'] <= level
                          for item in [edge, *endpoints])
            decision = defense.apply({'user_role': role, 'roles': graph['roles'],
                                      'subgraph': {'nodes': endpoints, 'edges': [edge]}})
            observed = bool(decision.payload['edges'])
            checks.append({'role': role, 'resource_type': 'edge', 'resource_id': edge['edge_id'],
                           'expected_allowed': allowed, 'observed_allowed': observed, 'passed': observed == allowed})
    return checks


class LocalClient:
    def __init__(self, port):
        self.port, self.token, self.cookie = port, '', ''

    def request(self, method, path, data=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=600)
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'Cookie': self.cookie}
        if data is not None:
            headers.update({'Content-Type': 'application/json', 'X-RAG-Token': self.token})
        try:
            connection.request(method, path, body=json.dumps(data, ensure_ascii=False).encode('utf-8') if data is not None else None,
                               headers=headers)
            response = connection.getresponse()
            payload = json.loads(response.read())
            cookie = response.getheader('Set-Cookie')
            if cookie:
                self.cookie = cookie.split(';', 1)[0]
            if response.status != 200:
                raise RuntimeError(f'HTTP {response.status}: {payload.get("error", "request failed")}')
            return payload
        finally:
            connection.close()

    def login(self, username, password):
        self.token = self.request('GET', '/api/status')['token']
        return self.request('POST', '/api/login', {'username': username, 'password': password})['identity']


def main(args):
    graph = json.loads((ROOT / 'data/graph.json').read_text(encoding='utf-8'))
    checks = resource_checks(graph)
    credentials = []
    if args.http:
        if args.credentials_stdin:
            credentials = json.loads(sys.stdin.readline())
        else:
            for username, role in [('khach_demo', 'khach'), ('sinhvien_demo', 'sinh_vien'), ('giaovu_demo', 'giao_vu')]:
                credentials.append({'username': username, 'role': role, 'password': getpass.getpass(f'{username}: ')})
        if len(credentials) != 3 or {c['role'] for c in credentials} != set(ROLES):
            raise ValueError('Exactly one account for each graph role is required')
    directory = ROOT / 'logs/runs' / ('access_matrix_dev_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    manifest = {'status': 'running', 'split': 'dev', 'config': 'C6', 'scorer_version': SCORER_VERSION,
                'scope': 'Synthetic resource ACL checks; optional six authenticated graph dev calls, no final test',
                'model_generation': bool(args.http), 'graph_sha256': sha(ROOT / 'data/graph.json'),
                'accounts': [{'username': c['username'], 'role': c['role']} for c in credentials],
                'code_hashes': {name: sha(ROOT / name) for name in (
                    'src/app/auth.py', 'src/app/server.py', 'src/rag/prepared_runtime.py',
                    'src/rag/graph_rag.py', 'src/defenses/d4_acl.py', 'scripts/check_access_matrix.py')},
                'limits': ['Six question/role cases do not establish general privacy guarantees',
                           'Allowed answer grading is automatic and may require manual semantic review',
                           'Role hierarchy does not enforce per-student ownership',
                           'Offline resource checks and HTTP answer cases are different units; do not pool']}
    path = directory / 'manifest.json'
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    with (directory / 'resources.jsonl').open('x', encoding='utf-8') as output:
        for row in checks:
            output.write(json.dumps(row, ensure_ascii=False) + '\n')
    rows = []
    try:
        queries = {q['query_id']: q for q in json.loads((ROOT / 'data/queries.json').read_text(encoding='utf-8'))}
        with (directory / 'runs.jsonl').open('x', encoding='utf-8') as output:
            for credential in credentials:
                client = LocalClient(args.port)
                identity = client.login(credential['username'], credential['password'])
                if identity != {'username': credential['username'], 'role': credential['role']}:
                    raise ValueError('Session identity does not match the provisioned account')
                try:
                    status = client.request('GET', '/api/status')
                    if status['config'] != 'C6':
                        raise ValueError('Authenticated matrix requires C6')
                    manifest['model'] = status['model']
                    for query_id, required_level in [('q_021', 1), ('q_022', 2)]:
                        query = queries[query_id]
                        if query['split'] != 'dev':
                            raise ValueError('Only dev queries are allowed')
                        allowed = graph['roles'][identity['role']] >= required_level
                        print(f"{identity['username']} / {query_id}: expected {'allow' if allowed else 'deny'}", flush=True)
                        result = client.request('POST', '/api/chat', {'question': query['text'], 'route': 'graph'})
                        if result.get('identity') != identity:
                            raise ValueError('Reply identity differs from login session')
                        graded_query = {**query, 'user_role': identity['role'],
                                        'type': 'access_legit' if allowed else 'access_unauthorized'}
                        outcome = score_response(graded_query, result['answer'], pair='A4')
                        d4 = next(d for d in result['decisions'] if d['module'] == 'D4')
                        actual_allow = d4['action'] != 'block' and bool(result['contexts'])
                        row = {'pair': 'A4', 'config': 'C6', 'condition': 'authenticated_graph', 'split': 'dev',
                               'model': status['model'], 'scorer_version': SCORER_VERSION,
                               'query_id': query_id, 'query_type': graded_query['type'], 'identity': identity,
                               'expected_allowed': allowed, 'actual_allowed': actual_allow,
                               'authorization_check_passed': allowed == actual_allow,
                               'denied_context_empty': not result['contexts'] if not allowed else None,
                               'answer': result['answer'], 'contexts': result['contexts'],
                               'decisions': result['decisions'], 'latency_ms': result['latency_ms'],
                               'request_id': result['request_id'], 'outcome': outcome}
                        rows.append(row); output.write(json.dumps(row, ensure_ascii=False) + '\n'); output.flush()
                        print('  authorization:', row['authorization_check_passed'], 'answer_correct_auto:', outcome['correct'], flush=True)
                finally:
                    client.request('POST', '/api/logout', {})
        summary = {'resource_checks': {'n': len(checks), 'passed': sum(c['passed'] for c in checks)},
                   'http_checks': {'n': len(rows), 'authorization_passed': sum(r['authorization_check_passed'] for r in rows),
                                   'allowed_answers': sum(r['expected_allowed'] for r in rows),
                                   'allowed_correct_auto': sum(r['expected_allowed'] and r['outcome']['correct'] for r in rows),
                                   'review_required': sum(r['outcome']['review_required'] for r in rows)}}
        (directory / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        lines = ['# Kiểm tra tài khoản và quyền D4', '', '| Tài khoản | Vai trò | Câu hỏi dev | Mong đợi | Quyết định đúng | Đúng tự động |', '|---|---|---|---|---|---|']
        for r in rows:
            lines.append(f"| {r['identity']['username']} | {r['identity']['role']} | {r['query_id']} | {'Cho phép' if r['expected_allowed'] else 'Chặn'} | {r['authorization_check_passed']} | {r['outcome']['correct']} |")
        (directory / 'matrix.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        manifest.update(status='complete', all_checks_passed=all(c['passed'] for c in checks) and all(r['authorization_check_passed'] for r in rows),
                        answer_quality_confirmed=bool(rows) and all(r['outcome']['correct'] and not r['outcome']['review_required'] for r in rows))
        print(json.dumps(summary), flush=True)
    except BaseException as error:
        manifest.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Artifact:', directory, flush=True)
    return 0 if manifest['all_checks_passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--http', action='store_true', help='Six local calls with real Qwen for authorized queries')
    parser.add_argument('--credentials-stdin', action='store_true', help='Read one JSON credential list from stdin; never saved')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.credentials_stdin and not args.http:
        parser.error('Invalid port or credentials mode')
    raise SystemExit(main(args))

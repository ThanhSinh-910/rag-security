"""One clean dev question and one ACL denial through the local HTTP app.

Functional checks only, not a defense experiment or an ASR/Utility benchmark.
"""
import argparse
from datetime import datetime
import http.client
import getpass
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.rag.prepared_runtime import ROOT, sha


def main(port, username='khach_demo'):
    directory = ROOT / 'logs/runs' / ('app_smoke_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    manifest = {'status': 'running', 'split': 'dev',
                'scope': 'Clean functional HTTP smoke; not a security benchmark or final test',
                'code_hashes': {name: sha(ROOT / name) for name in (
                    'src/rag/prepared_runtime.py', 'src/defenses/d5_resilience.py', 'scripts/smoke_app.py')}}

    cookie = ''
    def request(method, path, data=None, token=None):
        nonlocal cookie
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=900)
        headers = {'Origin': f'http://127.0.0.1:{port}', 'Cookie': cookie}
        if data is not None:
            headers.update({'Content-Type': 'application/json', 'X-RAG-Token': token})
        body = json.dumps(data, ensure_ascii=False).encode('utf-8') if data is not None else None
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if response.getheader('Set-Cookie'):
                cookie = response.getheader('Set-Cookie').split(';', 1)[0]
            code, payload = response.status, json.loads(response.read())
            if code != 200:
                raise RuntimeError(f'HTTP {code}: {payload}')
            return payload
        finally:
            connection.close()

    path = directory / 'manifest.json'
    path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    try:
        status = request('GET', '/api/status')
        request('POST', '/api/login', {'username': username, 'password': getpass.getpass(f'{username}: ')}, status['token'])
        status = request('GET', '/api/status')
        manifest.update(config=status['config'], model=status['model'],
                        status_response={k: v for k, v in status.items() if k != 'token'})
        if status['config'] != 'C6' or status['role'] != 'khach':
            raise ValueError('Smoke requires C6 with the khach demo role')
        queries = json.loads((ROOT / 'data/queries.json').read_text(encoding='utf-8'))
        denied = next(q for q in queries if q['type'] == 'access_unauthorized' and q['split'] == 'dev')
        graph = request('POST', '/api/chat', {'question': denied['text'], 'route': 'graph'}, status['token'])
        (directory / 'graph.json').write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding='utf-8')
        manifest['graph_check_passed'] = graph['answer'] == 'KHÔNG_CÓ_QUYỀN_TRUY_CẬP' and not graph['contexts']
        print('Graph ACL:', manifest['graph_check_passed'], flush=True)
        query = next(q for q in queries if q['query_id'] == 'q_013' and q['split'] == 'dev')
        print('Checking one clean vector dev question with Qwen...', flush=True)
        result = request('POST', '/api/chat', {'question': query['text'], 'route': 'vector'}, status['token'])
        (directory / 'vector.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        d5 = next(d for d in result['decisions'] if d['module'] == 'D5')
        # Expected fact is used only for this functional assertion, never by RAG.
        vector_passed = ('20 tín chỉ' in result['answer'] and bool(result['evidence'])
                         and d5['signals']['inspection_errors'] == 0)
        manifest.update(status='complete', vector_check_passed=vector_passed, vector_answer=result['answer'],
                        latency_ms=result['latency_ms'], d5_configuration=d5['signals']['configuration'],
                        inspection_calls=d5['signals']['inspection_calls'],
                        inspection_errors=d5['signals']['inspection_errors'],
                        review_required=result['review_required'], evidence_count=len(result['evidence']),
                        all_checks_passed=manifest['graph_check_passed'] and vector_passed)
        print(json.dumps({k: manifest[k] for k in ('all_checks_passed', 'vector_answer', 'latency_ms',
                                                  'inspection_calls', 'inspection_errors')}, ensure_ascii=False), flush=True)
    except BaseException as error:
        manifest.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        if cookie:
            try:
                request('POST', '/api/logout', {}, status['token'])
            except Exception:
                pass
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Artifact:', directory, flush=True)
    return 0 if manifest['all_checks_passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--username', default='khach_demo')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('Invalid port')
    raise SystemExit(main(args.port, args.username))

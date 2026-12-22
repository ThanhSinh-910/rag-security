import http.client
from http.server import ThreadingHTTPServer
import json
import threading
import tempfile
from pathlib import Path
import unittest

from src.app.server import make_handler
from src.app.auth import AuthStore


class FakeRuntime:
    config, role = 'C6', 'khach'
    manifest = {'suite': {'surfaces': {'vector_ingest': ['D3']}},
                'd2_calibration': 'not_calibrated', 'scope': 'clean demo'}

    def __init__(self):
        self.calls = []
        self.identities = []

    def ask(self, question, route, *, identity=None):
        self.calls.append((question, route))
        self.identities.append(identity)
        return {'answer': '<script>untrusted</script>', 'contexts': [], 'decisions': []}


class AppServerTests(unittest.TestCase):
    def setUp(self):
        self.runtime = FakeRuntime()
        self.temp = tempfile.TemporaryDirectory()
        self.auth = AuthStore(Path(self.temp.name) / 'accounts.sqlite3')
        for name, role in [('guest', 'khach'), ('student', 'sinh_vien'), ('staff', 'giao_vu')]:
            self.auth.create_user(name, 'test-password-1234', role)
        self.last_cookie = None
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.runtime, {'artifacts': []}, auth=self.auth))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        self.last_cookie = response.getheader('Set-Cookie')
        status, data, content_type = response.status, response.read(), response.getheader('Content-Type')
        connection.close()
        return status, data, content_type

    def headers(self, username='guest'):
        _, data, _ = self.request('GET', '/api/status')
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'X-RAG-Token': json.loads(data)['token'],
                   'Content-Type': 'application/json'}
        status, _, _ = self.request('POST', '/api/login', json.dumps({'username': username, 'password': 'test-password-1234'}), headers)
        self.assertEqual(status, 200)
        self.assertIn('HttpOnly', self.last_cookie)
        self.assertIn('SameSite=Strict', self.last_cookie)
        headers['Cookie'] = self.last_cookie.split(';')[0]
        return headers

    def test_live_http_rejects_cross_origin_unknown_fields_and_invalid_questions(self):
        headers = self.headers()
        for data in [{'question': 'q', 'user_role': 'giaovu'}, {'question': []}, {'question': 'q', 'route': 'unknown'}]:
            status, _, _ = self.request('POST', '/api/chat', json.dumps(data), headers)
            self.assertEqual(status, 400)
        headers['Origin'] = 'http://untrusted.example'
        self.assertEqual(self.request('POST', '/api/chat', '{"question":"q"}', headers)[0], 403)
        self.assertEqual(self.request('GET', '/api/status', headers={'Host': 'untrusted.example'})[0], 403)
        self.assertEqual(self.runtime.calls, [])

    def test_approved_request_routes_and_static_resources_stay_bounded(self):
        status, data, _ = self.request('POST', '/api/chat', '{"question":"q","route":"graph"}', self.headers())
        self.assertEqual(status, 200)
        self.assertIn('<script>', json.loads(data)['answer'])  # JSON data, never rendered HTML.
        self.assertEqual(self.runtime.calls, [('q', 'graph')])
        self.assertEqual(self.request('GET', '/../../README.md')[0], 404)
        self.assertEqual(self.request('GET', '/')[0], 200)
        _, js, mime = self.request('GET', '/app.js')
        self.assertIn('javascript', mime)
        self.assertNotIn(b'innerHTML', js)
        self.assertNotIn(b'http://', js)

    def test_recovery_is_staff_read_only_and_never_runs_model(self):
        self.assertEqual(self.request('GET', '/api/recovery')[0], 401)
        for username in ('guest', 'student'):
            self.assertEqual(self.request('GET', '/api/recovery', headers=self.headers(username))[0], 403)
        self.assertEqual(self.request('GET', '/api/recovery', headers=self.headers('staff'))[0], 200)
        self.assertEqual(self.request('POST', '/api/recovery', '{}', self.headers('staff'))[0], 404)
        self.assertEqual(self.runtime.calls, [])

    def test_only_one_model_task_runs_at_a_time(self):
        entered, release = threading.Event(), threading.Event()
        headers = self.headers()
        results = []
        def slow(question, route, *, identity=None):
            entered.set()
            release.wait(3)
            return {'answer': 'done'}
        self.runtime.ask = slow
        first = threading.Thread(target=lambda: results.append(self.request(
            'POST', '/api/chat', '{"question":"first"}', headers)))
        first.start()
        try:
            self.assertTrue(entered.wait(2))
            status, _, _ = self.request('POST', '/api/chat', '{"question":"second"}', headers)
            self.assertEqual(status, 409)
        finally:
            release.set(); first.join()
        self.assertEqual(results[0][0], 200)

    def test_login_required_and_roles_follow_independent_sessions(self):
        _, data, _ = self.request('GET', '/api/status')
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'X-RAG-Token': json.loads(data)['token'],
                   'Content-Type': 'application/json'}
        self.assertEqual(self.request('POST', '/api/chat', '{"question":"q"}', headers)[0], 401)
        self.assertEqual(self.request('GET', '/api/evidence')[0], 401)
        guest, staff = self.headers('guest'), self.headers('staff')
        for h in [guest, staff, guest]:
            self.assertEqual(self.request('POST', '/api/chat', '{"question":"q","route":"graph"}', h)[0], 200)
        self.assertEqual([i['role'] for i in self.runtime.identities], ['khach', 'giao_vu', 'khach'])
        self.assertEqual(self.request('POST', '/api/chat', '{"question":"q","role":"giao_vu"}', guest)[0], 400)

    def test_logout_revokes_session_and_does_not_change_other_sessions(self):
        guest, staff = self.headers('guest'), self.headers('staff')
        self.assertEqual(self.request('POST', '/api/logout', '{}', guest)[0], 200)
        self.assertEqual(self.request('POST', '/api/chat', '{"question":"q"}', guest)[0], 401)
        self.assertEqual(self.request('POST', '/api/chat', '{"question":"q"}', staff)[0], 200)

    def test_logout_during_generation_prevents_response_delivery(self):
        headers = self.headers('staff')
        session = headers['Cookie'].split('=', 1)[1]
        def revoked(question, route, *, identity=None):
            self.auth.logout(session)
            return {'answer': 'restricted'}
        self.runtime.ask = revoked
        code, body, _ = self.request('POST', '/api/chat', '{"question":"q"}', headers)
        self.assertEqual(code, 401)
        self.assertNotIn('restricted', body.decode())

    def test_authenticated_http_never_exposes_graph_with_d4_disabled(self):
        self.runtime.config = 'C0'
        status, _, _ = self.request('POST', '/api/chat', '{"question":"q","route":"graph"}', self.headers())
        self.assertEqual(status, 403)
        self.assertEqual(self.runtime.calls, [])

    def test_demo_metadata_requires_login_and_never_runs_chat(self):
        from unittest.mock import patch
        self.assertEqual(self.request('GET', '/api/demo')[0], 401)
        with patch('src.app.server.overview', return_value={'scope': 'read-only fixture', 'examples': []}) as reader:
            code, data, _ = self.request('GET', '/api/demo', headers=self.headers())
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(data)['scope'], 'read-only fixture')
            reader.assert_called_once_with(self.runtime)
        self.assertEqual(self.runtime.calls, [])

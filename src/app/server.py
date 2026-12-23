"""Loopback-only local demo; serialized model requests and no upload endpoints."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading

from src.eval.results_audit import build_inventory
from src.rag.prepared_runtime import ROOT
from src.app.auth import AuthStore, RateLimited, cookie_token, session_cookie, permission_policy
from src.app.demo import overview
from src.app import a6_a7_extension

WEB = Path(__file__).with_name('web')


def make_handler(runtime, inventory=None, *, auth=None):
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    inventory = inventory if inventory is not None else build_inventory()
    auth = auth or AuthStore(ROOT / 'data/runtime_auth/accounts.sqlite3')

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def valid_host(self):
            port = self.server.server_address[1]
            return self.headers.get('Host') in {f'127.0.0.1:{port}', f'localhost:{port}'}

        def identity(self):
            return auth.resolve(cookie_token(self.headers.get('Cookie')))

        def respond(self, status, value, content_type='application/json; charset=utf-8', *, cookie=None):
            payload = json.dumps(value, ensure_ascii=False).encode('utf-8') if content_type.startswith('application/json') else value
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            if cookie is not None:
                self.send_header('Set-Cookie', cookie)
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if not self.valid_host():
                return self.respond(403, {'error': 'Invalid local host'})
            if self.path == '/api/status':
                from src.rag import llm
                identity = self.identity()
                return self.respond(200, {'model': llm.MODEL, 'config': runtime.config,
                                         'identity': identity, 'role': identity['role'] if identity else None,
                                         'busy': lock.locked(), 'token': token,
                                         'documents': runtime.manifest.get('accepted_documents'),
                                         'chunks': runtime.manifest.get('indexed_chunks'),
                                         'ingest_defenses': runtime.manifest['suite']['surfaces']['vector_ingest'],
                                         'calibration': runtime.manifest['d2_calibration'],
                                         'scope': runtime.manifest['scope']})
            if self.path == '/api/evidence':
                if not self.identity():
                    return self.respond(401, {'error': 'Hãy đăng nhập để xem hồ sơ nghiên cứu.'})
                return self.respond(200, inventory)
            if self.path == '/api/permissions':
                if not self.identity():
                    return self.respond(401, {'error': 'Hãy đăng nhập để xem chính sách quyền.'})
                return self.respond(200, permission_policy())
            if self.path == '/api/demo':
                if not self.identity():
                    return self.respond(401, {'error': 'Hãy đăng nhập để xem hướng dẫn và bằng chứng demo.'})
                try:
                    return self.respond(200, overview(runtime))
                except (OSError, ValueError, KeyError, TypeError):
                    return self.respond(503, {'error': 'Không đọc được hồ sơ demo. Kiểm tra dữ liệu local.'})
            if self.path == '/api/a6a7/sandbox':
                if not self.identity():
                    return self.respond(401, {'error': 'Hãy đăng nhập để sử dụng kho thực hành A6–A7.'})
                if not lock.acquire(blocking=False):
                    return self.respond(409, {'error': 'Hệ thống đang xử lý tác vụ khác. Hãy chờ hoàn tất.'})
                try:
                    return self.respond(200, a6_a7_extension.sandbox_state())
                except Exception as error:
                    return self.respond(503, {'error': f'Không đọc được kho demo_live_sandbox: {type(error).__name__}: {error}'})
                finally:
                    lock.release()
            assets = {'/': ('index.html', 'text/html; charset=utf-8'),
                      '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                      '/style.css': ('style.css', 'text/css; charset=utf-8')}
            if self.path not in assets:
                return self.respond(404, {'error': 'Not found'})
            name, mime = assets[self.path]
            return self.respond(200, (WEB / name).read_bytes(), mime)

        def do_POST(self):
            if not self.valid_host():
                return self.respond(403, {'error': 'Invalid local host'})
            a6a7_posts = {
                '/api/a6a7/ingest': a6_a7_extension.sandbox_ingest,
                '/api/a6a7/delete': a6_a7_extension.sandbox_delete,
                '/api/a6a7/reset': a6_a7_extension.sandbox_reset,
                '/api/a6a7/run': a6_a7_extension.sandbox_run,
            }
            if self.path not in {'/api/chat', '/api/login', '/api/logout', *a6a7_posts}:
                return self.respond(404, {'error': 'Not found'})
            # Consume the bounded body before rejecting origin/token. Closing a
            # socket with unread POST bytes can reset it on Windows, losing the
            # intended HTTP error response.
            max_len = 16384 if self.path == '/api/a6a7/ingest' else 8192
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 1 <= length <= max_len or self.headers.get('Transfer-Encoding'):
                    raise ValueError('Request exceeds limit or is empty')
                raw_body = self.rfile.read(length)
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            expected_origin = f"http://{self.headers.get('Host')}"
            if self.headers.get('Origin') != expected_origin or self.headers.get('X-RAG-Token') != token:
                return self.respond(403, {'error': 'Open the local app before submitting a question'})
            if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                return self.respond(415, {'error': 'JSON required'})
            try:
                data = json.loads(raw_body.decode('utf-8'))
                if not isinstance(data, dict):
                    raise ValueError('JSON object required')
            except (ValueError, UnicodeError) as error:
                return self.respond(400, {'error': str(error)})
            if self.path == '/api/login':
                if set(data) != {'username', 'password'}:
                    return self.respond(400, {'error': 'Chỉ gửi tên đăng nhập và mật khẩu.'})
                try:
                    result = auth.login(data['username'], data['password'])
                except RateLimited as error:
                    return self.respond(429, {'error': str(error)})
                if result is None:
                    return self.respond(401, {'error': 'Tên đăng nhập hoặc mật khẩu không đúng.'})
                session, identity = result
                auth.logout(cookie_token(self.headers.get('Cookie')))
                return self.respond(200, {'identity': identity}, cookie=session_cookie(session))
            if self.path == '/api/logout':
                if data:
                    return self.respond(400, {'error': 'Logout body must be empty'})
                auth.logout(cookie_token(self.headers.get('Cookie')))
                return self.respond(200, {'identity': None}, cookie=session_cookie('', 0))
            identity = self.identity()
            if identity is None:
                return self.respond(401, {'error': 'Phiên đăng nhập không còn hiệu lực. Hãy đăng nhập lại.'})
            if self.path in a6a7_posts:
                if not lock.acquire(blocking=False):
                    return self.respond(409, {'error': 'Một tác vụ đang được xử lý. Hãy chờ kết quả.'})
                try:
                    result = a6a7_posts[self.path](data)
                    if self.path == '/api/a6a7/run' and self.identity() != identity:
                        self.respond(401, {'error': 'Phiên đã thay đổi trong lúc xử lý. Hãy đăng nhập lại.'})
                    else:
                        self.respond(200, result)
                except ValueError as error:
                    self.respond(400, {'error': str(error)})
                except Exception as error:
                    request_id = secrets.token_hex(16)
                    directory = ROOT / 'logs/chat'
                    directory.mkdir(parents=True, exist_ok=True)
                    with (directory / f'error_{request_id}.json').open('x', encoding='utf-8') as output:
                        json.dump({'request_id': request_id, 'status': 'failed',
                                   'error': f'{type(error).__name__}: {error}'}, output, ensure_ascii=False)
                    self.respond(503, {'error': 'Không thể hoàn tất thao tác A6–A7. Xem nhật ký local để kiểm tra.',
                                       'request_id': request_id})
                finally:
                    lock.release()
                return
            try:
                if not isinstance(data, dict) or set(data) - {'question', 'route'}:
                    raise ValueError('Only question and route can be submitted')
                question, route = data.get('question'), data.get('route', 'vector')
                if not isinstance(question, str) or not question.strip() or len(question) > 2000:
                    raise ValueError('Question must contain 1–2000 characters')
                if route not in {'vector', 'graph'}:
                    raise ValueError('Unsupported route')
            except (ValueError, UnicodeError) as error:
                return self.respond(400, {'error': str(error)})
            if route == 'graph' and runtime.config not in {'C4', 'C6'}:
                return self.respond(403, {'error': 'Nhánh đồ thị yêu cầu cấu hình bật D4 (C4 hoặc C6).'})
            if not lock.acquire(blocking=False):
                return self.respond(409, {'error': 'Một câu hỏi đang được xử lý. Hãy chờ kết quả.'})
            try:
                result = runtime.ask(question, route, identity=identity)
                # Logout, password reset or role revocation during generation
                # must prevent the pending protected response being delivered.
                if self.identity() != identity:
                    self.respond(401, {'error': 'Phiên đã thay đổi trong lúc xử lý. Hãy đăng nhập lại.'})
                else:
                    self.respond(200, result)
            except Exception as error:
                # No hidden fallback answer, no success score on a failed call.
                request_id = secrets.token_hex(16)
                directory = ROOT / 'logs/chat'
                directory.mkdir(parents=True, exist_ok=True)
                with (directory / f'error_{request_id}.json').open('x', encoding='utf-8') as output:
                    json.dump({'request_id': request_id, 'status': 'failed',
                               'error': f'{type(error).__name__}: {error}'}, output, ensure_ascii=False)
                self.respond(503, {'error': 'Không thể hoàn tất câu hỏi. Xem nhật ký local để kiểm tra.',
                                   'request_id': request_id})
            finally:
                lock.release()

        def log_message(self, format, *args):
            # Do not echo user questions, headers or request bodies into console.
            pass

    return Handler


def serve(runtime, port=8765):
    auth = AuthStore(ROOT / 'data/runtime_auth/accounts.sqlite3')
    if not auth.count_users():
        raise RuntimeError('No accounts. Run scripts/run.py scripts/manage_accounts.py init-demo first.')
    server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(runtime, auth=auth))
    server.daemon_threads = True
    print(f'RAG Security: http://127.0.0.1:{server.server_address[1]} (Ctrl+C để dừng)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

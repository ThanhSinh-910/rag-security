"""Local demo accounts and server-side sessions, separate from graph ACL policy."""
from collections import deque
from contextlib import contextmanager
import hashlib
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
import secrets
import sqlite3
import threading
import time

ROLES = ('khach', 'sinh_vien', 'giao_vu')
ROLE_NAMES = {'khach': 'Khách', 'sinh_vien': 'Sinh viên', 'giao_vu': 'Giáo vụ'}
COOKIE_NAME = 'rag_session'
SESSION_SECONDS = 3600


class RateLimited(ValueError):
    pass


def session_cookie(value, max_age=SESSION_SECONDS):
    # Local HTTP only. A remote deployment must terminate HTTPS and add Secure.
    return f'{COOKIE_NAME}={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}'


def cookie_token(header):
    try:
        cookie = SimpleCookie()
        cookie.load(header or '')
        value = cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else ''
        return value if len(value) <= 128 else ''
    except CookieError:
        return ''


def password_digest(password, salt):
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=16384, r=8, p=1, dklen=32)


class AuthStore:
    def __init__(self, path, *, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.login_lock = threading.Lock()
        self.failures = deque()
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY, role TEXT NOT NULL,
                    salt BLOB NOT NULL, digest BLOB NOT NULL, active INTEGER NOT NULL DEFAULT 1,
                    CHECK(role IN ('khach','sinh_vien','giao_vu')));
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username),
                    expires_at REAL NOT NULL);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def count_users(self):
        with self.connect() as db:
            return db.execute('SELECT COUNT(*) FROM users').fetchone()[0]

    def create_user(self, username, password, role):
        if (not isinstance(username, str) or not username.isascii() or not username.replace('_', '').isalnum()
                or not 1 <= len(username) <= 64 or role not in ROLES):
            raise ValueError('Invalid account name or role')
        if not isinstance(password, str) or not 12 <= len(password) <= 1024:
            raise ValueError('Password must contain 12–1024 characters')
        salt = secrets.token_bytes(16)
        digest = password_digest(password, salt)
        with self.connect() as db:
            db.execute('INSERT INTO users(username,role,salt,digest) VALUES(?,?,?,?)',
                       (username, role, salt, digest))

    def reset_password(self, username, password):
        if not isinstance(password, str) or not 12 <= len(password) <= 1024:
            raise ValueError('Password must contain 12–1024 characters')
        salt = secrets.token_bytes(16)
        digest = password_digest(password, salt)
        with self.connect() as db:
            cursor = db.execute('UPDATE users SET salt=?,digest=? WHERE username=?', (salt, digest, username))
            if cursor.rowcount != 1:
                raise ValueError('Unknown account')
            db.execute('DELETE FROM sessions WHERE username=?', (username,))

    def login(self, username, password):
        if (not isinstance(username, str) or not 1 <= len(username) <= 64
                or not isinstance(password, str) or not 1 <= len(password) <= 1024):
            return None
        # Serialize password hashing to bound memory on the 8 GB demo machine.
        with self.login_lock:
            now = self.clock()
            while self.failures and self.failures[0] <= now - 60:
                self.failures.popleft()
            if len(self.failures) >= 5:
                raise RateLimited('Quá nhiều lần đăng nhập sai. Hãy thử lại sau một phút.')
            with self.connect() as db:
                row = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
                salt = bytes(row['salt']) if row else bytes(16)
                digest = password_digest(password, salt)
                expected = bytes(row['digest']) if row else bytes(32)
                valid = secrets.compare_digest(digest, expected) and row is not None and row['active'] == 1
                if not valid:
                    self.failures.append(now)
                    return None
                token = secrets.token_urlsafe(32)
                db.execute('DELETE FROM sessions WHERE expires_at<=?', (now,))
                db.execute('INSERT INTO sessions VALUES(?,?,?)',
                           (hashlib.sha256(token.encode()).hexdigest(), username, now + SESSION_SECONDS))
                return token, {'username': row['username'], 'role': row['role']}

    def resolve(self, token):
        if not isinstance(token, str) or not token or len(token) > 128:
            return None
        with self.connect() as db:
            row = db.execute('''SELECT u.username,u.role FROM sessions s JOIN users u ON u.username=s.username
                                WHERE s.token_hash=? AND s.expires_at>? AND u.active=1''',
                             (hashlib.sha256(token.encode()).hexdigest(), self.clock())).fetchone()
        return {'username': row['username'], 'role': row['role']} if row else None

    def logout(self, token):
        with self.connect() as db:
            db.execute('DELETE FROM sessions WHERE token_hash=?', (hashlib.sha256(token.encode()).hexdigest(),))


def permission_policy():
    return {'scope': 'Synthetic hierarchical graph ACL; no per-student ownership policy',
            'roles': [{'role': role, 'name': ROLE_NAMES[role], 'level': level} for level, role in enumerate(ROLES)],
            'resources': [
                {'name': 'Quy chế học vụ công khai (vector)', 'allowed_roles': list(ROLES)},
                {'name': 'Nút/cạnh đồ thị công khai — ACL 0', 'allowed_roles': list(ROLES)},
                {'name': 'Nút/cạnh nội bộ học vụ — ACL 1', 'allowed_roles': ['sinh_vien', 'giao_vu']},
                {'name': 'Hồ sơ học lực, trợ cấp giả lập — ACL 2', 'allowed_roles': ['giao_vu']}],
            'rule': 'Edge and both endpoints must be allowed; otherwise no protected context reaches the model',
            'note': 'A role grants data access, not application administration; there is no admin account'}

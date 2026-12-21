from pathlib import Path
import sqlite3
import tempfile
import unittest

from src.app.auth import AuthStore, RateLimited, SESSION_SECONDS, cookie_token


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.now = [1000.0]
        self.store = AuthStore(Path(self.temp.name) / 'accounts.sqlite3', clock=lambda: self.now[0])
        self.store.create_user('guest', 'test-password-1234', 'khach')

    def tearDown(self):
        self.temp.cleanup()

    def test_passwords_and_session_tokens_are_not_stored_as_plaintext(self):
        token, identity = self.store.login('guest', 'test-password-1234')
        self.assertEqual(self.store.resolve(token), identity)
        with self.store.connect() as db:
            user = db.execute('SELECT * FROM users').fetchone()
            session = db.execute('SELECT * FROM sessions').fetchone()
            self.assertNotIn('test-password-1234', str(tuple(user)))
            self.assertNotEqual(session['token_hash'], token)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.create_user('guest', 'other-password-5678', 'khach')

    def test_expiry_logout_and_password_reset_revoke_access(self):
        token, _ = self.store.login('guest', 'test-password-1234')
        self.now[0] += SESSION_SECONDS
        self.assertIsNone(self.store.resolve(token))
        token, _ = self.store.login('guest', 'test-password-1234')
        self.store.reset_password('guest', 'another-password-4321')
        self.assertIsNone(self.store.resolve(token))
        self.assertIsNone(self.store.login('guest', 'test-password-1234'))
        token, _ = self.store.login('guest', 'another-password-4321')
        self.store.logout(token)
        self.assertIsNone(self.store.resolve(token))

    def test_roles_and_active_state_are_read_from_database(self):
        token, _ = self.store.login('guest', 'test-password-1234')
        with self.store.connect() as db:
            db.execute('UPDATE users SET active=0 WHERE username=?', ('guest',))
        self.assertIsNone(self.store.resolve(token))
        self.assertIsNone(self.store.login('guest', 'test-password-1234'))
        with self.assertRaises(ValueError):
            self.store.create_user('admin', 'test-password-1234', 'admin')

    def test_failed_login_limit_expires_without_sleep(self):
        for _ in range(5):
            self.assertIsNone(self.store.login('guest', 'incorrect'))
        with self.assertRaises(RateLimited):
            self.store.login('guest', 'test-password-1234')
        self.now[0] += 61
        self.assertIsNotNone(self.store.login('guest', 'test-password-1234'))

    def test_cookie_parsing_does_not_assign_a_role(self):
        self.assertEqual(cookie_token('role=giao_vu'), '')
        self.assertIsNone(self.store.resolve('not-a-real-session'))

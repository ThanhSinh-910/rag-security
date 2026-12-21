"""Provision demo accounts locally; roles cannot be assigned through HTTP."""
import argparse
import getpass
from pathlib import Path
import secrets
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.app.auth import AuthStore

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / 'data/runtime_auth/accounts.sqlite3'

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init-demo', 'reset-password'])
    parser.add_argument('--username')
    args = parser.parse_args()
    store = AuthStore(DEFAULT_DB)
    if args.command == 'init-demo':
        if store.count_users():
            parser.error('Accounts already exist. Use reset-password; existing users are not overwritten.')
        for username, role in [('khach_demo', 'khach'), ('sinhvien_demo', 'sinh_vien'), ('giaovu_demo', 'giao_vu')]:
            password = secrets.token_urlsafe(15)
            store.create_user(username, password, role)
            print(f'{username}\t{role}\t{password}')
        print('Passwords shown once. Database stores salted password hashes, not plaintext.')
    else:
        if not args.username:
            parser.error('--username is required')
        password = getpass.getpass('New password (at least 12 characters): ')
        if password != getpass.getpass('Repeat password: '):
            parser.error('Passwords differ')
        store.reset_password(args.username, password)
        print('Password changed; existing sessions for this account have been revoked.')

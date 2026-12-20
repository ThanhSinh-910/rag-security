"""Prepare blinded DEV answer/Utility review, or lock a completed worksheet."""
import argparse
from datetime import datetime
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval.answer_review import create_packet, lock_packet


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('run_directory', type=Path)
    create.add_argument('--output', type=Path)
    lock = commands.add_parser('lock')
    lock.add_argument('packet_directory', type=Path)
    args = parser.parse_args()
    if args.command == 'lock':
        print(lock_packet(args.packet_directory))
    else:
        destination = args.output or ROOT / 'logs/reviews' / ('answers_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8])
        print(create_packet(args.run_directory, destination))

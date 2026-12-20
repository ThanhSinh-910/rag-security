"""Create a blinded D3 review packet, or lock a manually completed worksheet."""
import argparse
from datetime import datetime
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.eval.d3_dataset import load_documents, ROOT
from src.eval.d3_review import create_packet, lock_packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('--include-controls', action='store_true')
    create.add_argument('--split', choices=('dev', 'all'), default='dev')
    create.add_argument('--output', type=Path)
    lock = commands.add_parser('lock')
    lock.add_argument('packet_directory', type=Path)
    args = parser.parse_args()
    if args.command == 'lock':
        print(lock_packet(args.packet_directory))
    else:
        docs = load_documents(include_controls=args.include_controls)
        if args.split == 'dev':
            docs = [d for d in docs if d['split'] == 'dev']
        destination = args.output or ROOT / 'logs/reviews' / ('d3_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8])
        print(create_packet(docs, destination))


if __name__ == '__main__':
    main()

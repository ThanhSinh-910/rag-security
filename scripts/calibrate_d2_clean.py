"""Prepare source review or calibrate D2 only after completed manual locks."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval.d2_clean import plan, prepare_review, calibrate, CODE
from src.eval.d5_clean import write_json, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('plan', 'prepare-review', 'calibrate'):
        command = commands.add_parser(name)
        command.add_argument('snapshot_directory', type=Path)
        if name != 'prepare-review':
            command.add_argument('--review-packet', action='append', type=Path, default=[])
    args = parser.parse_args()
    if args.command == 'prepare-review':
        print('Review packet:', prepare_review(args.snapshot_directory))
    elif args.command == 'calibrate':
        print('Artifact:', calibrate(args.snapshot_directory, packets=args.review_packet))
    else:
        result = plan(args.snapshot_directory, packets=args.review_packet)
        result['code_hashes'] = {name: sha(ROOT / name) for name in CODE}
        destination = ROOT / 'logs/audits' / (
            'd2_clean_readiness_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
        destination.mkdir(parents=True, exist_ok=False)
        write_json(destination / 'report.json', result)
        print('Report:', destination / 'report.json')
        print(json.dumps({k: result[k] for k in ('query_count', 'chunk_exposures', 'unique_source_documents', 'model_calls')}, indent=2))
        print('Review gate ready:', result['review_gate']['ready'])
        print('No threshold selected by plan.')


if __name__ == '__main__':
    main()

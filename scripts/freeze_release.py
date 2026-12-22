"""Save a new local candidate manifest after verified tests; no LLM generation."""
import argparse
from datetime import datetime
from pathlib import Path
import sys
import uuid
import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('RAG_MODEL', 'qwen2.5:3b')
os.environ.setdefault('RAG_EMBEDDING_BATCH_SIZE', '4')
os.environ.setdefault('RAG_EMBEDDING_WORKER', '1')
os.environ.setdefault('RAG_KEEP_ALIVE', '0')
from src.eval.release import candidate
from src.eval.d5_clean import write_json


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot_directory', type=Path)
    parser.add_argument('--verification', type=Path, required=True)
    parser.add_argument('--require-all-reviews', action='store_true',
                        help='Optional strict mode: require every manual review packet to be locked')
    args = parser.parse_args()
    manifest = candidate(args.snapshot_directory, args.verification, root=ROOT,
                         require_all_reviews=args.require_all_reviews)
    directory = ROOT / 'logs/runs' / ('release_candidate_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    write_json(directory / 'manifest.json', manifest)
    print('Candidate:', directory)
    print('State:', manifest['status'])
    print('Maximum proposed model calls:', manifest['evaluation']['maximum_model_calls'])

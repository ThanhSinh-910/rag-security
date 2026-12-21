"""Run the local clean-corpus demo using a verified prepared index."""
import argparse
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Directory printed by prepare_app.py')
    parser.add_argument('--config', choices=[f'C{i}' for i in range(8)], default='C6')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--offline-embedding', action='store_true')
    args = parser.parse_args()
    # App defaults only. Existing experiments keep their model defaults.
    os.environ.setdefault('RAG_MODEL', 'qwen2.5:3b')
    os.environ.setdefault('RAG_EMBEDDING_WORKER', '1')
    os.environ.setdefault('RAG_EMBEDDING_BATCH_SIZE', '4')
    os.environ.setdefault('RAG_KEEP_ALIVE', '0')
    if args.offline_embedding:
        os.environ['HF_HUB_OFFLINE'] = '1'
    if not 1 <= args.port <= 65535:
        parser.error('Invalid port')
    from src.app.server import serve
    from src.rag.prepared_runtime import PreparedRuntime
    serve(PreparedRuntime(args.directory, args.config), args.port)

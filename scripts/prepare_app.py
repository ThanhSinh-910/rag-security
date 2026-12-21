"""Build an isolated clean demo index with ingestion provenance."""
import argparse
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', choices=[f'C{i}' for i in range(8)], default='C6')
    parser.add_argument('--offline-embedding', action='store_true')
    args = parser.parse_args()
    if args.offline_embedding:
        os.environ['HF_HUB_OFFLINE'] = '1'
    from src.rag.prepared_runtime import prepare
    print('Prepared:', prepare(args.config))

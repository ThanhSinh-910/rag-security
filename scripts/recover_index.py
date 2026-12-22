"""Create a new exclusion or baseline-restore candidate; no LLM, no deletion."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.rag.recovery import build_candidate

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--exclude', action='append', required=True, dest='ids')
    parser.add_argument('--reason', required=True)
    parser.add_argument('--restore-baseline', action='store_true', help='Copy trusted baseline into a NEW candidate; never modify baseline')
    args = parser.parse_args()
    print('Candidate (not activated):', build_candidate(args.baseline, args.ids, reason=args.reason, restore=args.restore_baseline))

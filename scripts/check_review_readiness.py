"""Report missing review fields without modifying worksheets or creating locks."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.eval.review_readiness import build_report, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='New output file; existing files are never replaced')
    args = parser.parse_args()
    report = build_report(ROOT)
    report['created_at'] = datetime.now(timezone.utc).isoformat()
    report['code_hashes'] = {name: sha(ROOT / name) for name in (
        'src/eval/review_forms.py', 'src/eval/review_readiness.py',
        'src/eval/answer_review.py', 'src/eval/d3_review.py', 'scripts/check_review_readiness.py')}
    output = args.output or ROOT / 'logs/audits' / (
        'review_readiness_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8]) / 'report.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as target:
        json.dump(report, target, ensure_ascii=False, indent=2)
    print('Report:', output)
    for packet in report['packets']:
        label = 'd2_sources' if packet.get('review_scope') == 'clean_source_review_including_text' else packet.get('kind', 'unknown')
        print(f"{label}: {packet.get('completed_items', 0)}/{packet.get('total_items', '?')} complete; "
              f"lock={packet['lock_status']}; errors={len(packet['errors'])}")
    print('All reviews locked:', report['all_reviews_locked'])


if __name__ == '__main__':
    main()

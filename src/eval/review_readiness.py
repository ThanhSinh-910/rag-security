"""Read-only readiness checks for manual review; never grades or locks forms."""
from collections import Counter
import hashlib
import json
from pathlib import Path

from src.eval import answer_review, d3_review
from src.eval.review_forms import read_worksheet, row_issues


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inspect_packet(directory, root):
    directory, root = Path(directory).resolve(), Path(root).resolve()
    public = directory / 'reviewer_packet'
    report = {'packet': str(directory), 'ready_to_lock': False,
              'lock_status': 'absent', 'integrity_status': 'not_verified',
              'scope': 'Form completeness and hash binding; reviewer identity remains self-reported',
              'errors': [], 'items': [], 'input_hashes': {}}
    try:
        kind = 'answers' if (directory / 'source.json').is_file() else 'd3'
        module = answer_review if kind == 'answers' else d3_review
        lock_path = directory / ('answer_review_lock.json' if kind == 'answers' else 'review_lock.json')
        report.update(kind=kind, lock_status='present_unverified' if lock_path.exists() else 'absent')
        for path in [public / 'manifest.json', public / 'worksheet.csv', directory / 'mapping_private.json']:
            report['input_hashes'][str(path.relative_to(directory))] = sha(path)
        if kind == 'answers':
            report['input_hashes']['source.json'] = sha(directory / 'source.json')
        index = json.loads((public / 'manifest.json').read_text(encoding='utf-8'))
        report['review_scope'] = index.get('review_scope', 'answer_utility_review' if kind == 'answers'
                                          else 'd3_display_extraction_review')
        ids = [item['item_id'] for item in index['items']]
        rows = read_worksheet(public / 'worksheet.csv', module.FIELDS)
        if not ids or len(ids) != len(set(ids)) or set(ids) != {r['item_id'] for r in rows}:
            raise ValueError('Manifest/worksheet item IDs are empty, duplicated or mismatched')
        report['items'] = [{'item_id': row['item_id'], 'issues': row_issues(row, kind)} for row in rows]
        report['total_items'] = len(rows)
        report['completed_items'] = sum(not item['issues'] for item in report['items'])
        report['unresolved_fields'] = dict(Counter(issue['field'] for item in report['items'] for issue in item['issues']))
        if report['completed_items'] == len(rows):
            expected = module.validate_packet(directory, **({'root': root} if kind == 'd3' else {}))
            report['integrity_status'] = 'verified_current_inputs'
            if lock_path.exists():
                report['input_hashes'][lock_path.name] = sha(lock_path)
                lock = json.loads(lock_path.read_text(encoding='utf-8'))
                keys = (('status', 'worksheet_sha256', 'packet_manifest_sha256', 'labels') if kind == 'd3'
                        else ('status', 'worksheet_sha256', 'source', 'reviews'))
                if any(lock.get(key) != expected[key] for key in keys):
                    raise ValueError('Lock does not match the current reviewed packet')
                report['lock_status'] = 'verified_current_self_reported_lock'
            else:
                report['ready_to_lock'] = True
        else:
            report['errors'].append('Manual review/adjudication remains incomplete; no lock created')
    except (ValueError, OSError, KeyError, TypeError) as error:
        report['errors'].append(f'{type(error).__name__}: {error}')
    return report


def build_report(root):
    root = Path(root).resolve()
    packets = [inspect_packet(public.parent, root)
               for public in sorted((root / 'logs/reviews').glob('*/reviewer_packet'))]
    return {'schema_version': 1, 'scope': 'Manual-review readiness, no model calls or labels generated',
            'packets': packets, 'packet_count': len(packets),
            'all_reviews_locked': bool(packets) and all(
                packet['lock_status'] == 'verified_current_self_reported_lock' and not packet['errors']
                for packet in packets)}

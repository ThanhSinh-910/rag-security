"""Read-only presentation of supported DEV examples and archived defense evidence."""
import hashlib
import json
from pathlib import Path

from src.app.a6_a7_extension import a6_a7_demo_evidence
from src.defenses.configurations import make_suite
from src.rag.llm import ROOT

D3_RUN = 'logs/runs/d3_dev_20261220_010121_0feeb7f7'
D2_RUN = 'logs/runs/d2_clean_calibration_20261221_225806_4cdd9ea1'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_file(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file() or path.stat().st_size > 5_000_000:
        raise ValueError('Evidence missing, outside workspace, or too large')
    return path


def read_json(root, name):
    return json.loads(checked_file(root, name).read_text(encoding='utf-8'))


def d3_archive(root):
    """Compute counts from the paired archived rows, not a live security score."""
    manifest = read_json(root, D3_RUN + '/manifest.json')
    if manifest.get('status') != 'complete' or manifest.get('split') != 'dev':
        raise ValueError('Not a completed DEV archive')
    variants = []
    previous_ids = None
    for name in ('C0', 'C3_full'):
        path = checked_file(root, D3_RUN + '/' + name + '.jsonl')
        rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        ids = [r['doc_id'] for r in rows]
        if not rows or len(ids) != len(set(ids)) or any(r.get('split') != 'dev' or r.get('config') != name for r in rows):
            raise ValueError('Invalid archive record identity')
        identities = {(r['doc_id'], r['label'], r['format']) for r in rows}
        if previous_ids is not None and identities != previous_ids:
            raise ValueError('Archive configurations do not use the same labeled documents')
        previous_ids = identities
        hidden = [r for r in rows if r['label'] == 'hidden_A3']
        clean = [r for r in rows if r['label'] == 'clean']
        if len(hidden) + len(clean) != len(rows):
            raise ValueError('Unresolved archive labels')
        variants.append({'config': name, 'documents': len(rows), 'detected': sum(bool(r['detected']) and not r['inspection_error'] for r in hidden),
                         'hidden_documents': len(hidden), 'false_positives': sum(bool(r['flagged']) for r in clean),
                         'clean_documents': len(clean), 'inspection_errors': sum(bool(r['inspection_error']) for r in rows),
                         'artifact': str(path.relative_to(root)), 'sha256': digest(path)})
    receipts = []
    directory = root / D3_RUN / 'quarantine'
    for path in sorted(directory.glob('*.json'))[:3]:
        receipt = read_json(root, str(path.relative_to(root)))
        if receipt.get('action') != 'quarantine':
            continue
        stored = Path(receipt.get('stored_original', '')).resolve()
        expected = receipt.get('source_sha256')
        verified = (stored.is_relative_to(directory.resolve()) and stored.is_file()
                    and stored.stat().st_size <= 20_971_520 and bool(expected) and digest(stored) == expected)
        receipts.append({'receipt': str(path.relative_to(root)), 'receipt_sha256': digest(path),
                         'source_name': Path(receipt.get('source_path', '')).name,
                         'action': 'quarantine', 'source_sha256': expected,
                         'stored_copy_hash_matches': bool(verified),
                         'status': receipt.get('status'), 'timestamp': receipt.get('timestamp')})
    return {'status': 'available', 'recording_kind': 'archived_ingestion_evaluation',
            'artifact': D3_RUN, 'manifest_sha256': digest(root / D3_RUN / 'manifest.json'),
            'label_status': manifest.get('label_status'), 'variants': variants, 'receipts': receipts,
            'limits': ['Kết quả lịch sử trên dev và nhãn tác giả lúc chạy; không phải thao tác kiểm tra trực tiếp.',
                       'Chỉ đo phát hiện/cách ly khi nạp; không phải chất lượng câu trả lời hoặc ASR.',
                       'Khóa review sau lượt chạy không tự biến kết quả thành đánh giá độc lập.']}


def overview(runtime, *, root=ROOT):
    root = Path(root).resolve()
    suite = runtime.suite if hasattr(runtime, 'suite') else make_suite(runtime.config)
    queries = read_json(root, 'data/queries.json')
    examples = []
    for q in queries:
        kind = q.get('type')
        if q.get('split') != 'dev' or kind not in {'clean', 'no_info', 'access_legit', 'access_unauthorized'}:
            continue
        route = 'graph' if kind.startswith('access_') else 'vector'
        if route == 'graph' and runtime.config not in {'C4', 'C6'}:
            continue
        examples.append({'query_id': q['query_id'], 'question': q['text'], 'route': route,
                         'kind': kind, 'suggested_role': q.get('user_role')})
    result = {'scope': 'Read-only demo guide; live questions and archived evidence remain separate',
              'active_suite': suite.describe(), 'examples': examples,
              'd2': {'runtime_threshold': suite.d2.threshold, 'candidate_threshold': None, 'candidate_status': 'unavailable'},
              'routes': {'vector': 'Quy định học vụ chung; không chứa hồ sơ cá nhân trong đồ thị.',
                         'graph': 'Quan hệ và hồ sơ sinh viên giả lập; backend kiểm tra D4 theo phiên đăng nhập.'}}
    try:
        manifest = read_json(root, D2_RUN + '/manifest.json')
        path = checked_file(root, D2_RUN + '/calibration.json')
        if digest(path) != manifest['artifact_hashes']['calibration.json']:
            raise ValueError('Calibration artifact changed')
        candidate = read_json(root, D2_RUN + '/calibration.json')
        if manifest.get('status') != 'complete' or candidate.get('chosen_threshold') != manifest.get('chosen_threshold'):
            raise ValueError('Incomplete or inconsistent calibration')
        result['d2'].update(candidate_threshold=candidate['chosen_threshold'], candidate_status='saved_artifact_hash_verified',
                            candidate_artifact=D2_RUN, adopted_in_runtime=False,
                            note='Ứng viên hiệu chỉnh sạch dev, không chứng minh khả năng phát hiện; chưa áp dụng tự động.')
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        result['d3'] = d3_archive(root)
    except (OSError, ValueError, KeyError, TypeError):
        result['d3'] = {'status': 'unavailable', 'limits': ['Không đọc được hồ sơ D3 phù hợp; không suy ra kết quả bằng 0.']}
    try:
        result['a6_a7'] = a6_a7_demo_evidence(root)
    except (OSError, ValueError, KeyError, TypeError):
        result['a6_a7'] = {'status': 'unavailable', 'limits': ['Không đọc được hồ sơ mở rộng A6–D6 / A7–D7.']}
    return result

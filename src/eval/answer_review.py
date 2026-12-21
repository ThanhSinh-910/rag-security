"""Blinded answer/Utility worksheets; no automatic human grades or identities."""
import csv
import hashlib
import json
from pathlib import Path
import secrets
from src.eval.review_forms import read_worksheet, row_issues

FIELDS = ('item_id', 'correctness', 'evidence_relevance', 'refusal_wrt_context',
          'refusal_wrt_corpus', 'utility', 'reviewer', 'reviewed_at',
          'reviewed_manually', 'independent_of_author', 'notes')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    with Path(path).open('x', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2)


def create_packet(run_directory, destination):
    run_directory, destination = Path(run_directory).resolve(), Path(destination)
    manifest_path, runs_path = run_directory / 'manifest.json', run_directory / 'runs.jsonl'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('status') != 'complete' or manifest.get('split') != 'dev':
        raise ValueError('This review workflow requires a complete DEV run')
    rows = [json.loads(line) for line in runs_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if not rows or manifest.get('records_written') != len(rows) or any(r.get('split') != 'dev' for r in rows):
        raise ValueError('Incomplete or non-dev answer records')
    # Diagnostic rows can omit question text. Resolve from the frozen snapshot,
    # never from a dataset edited after the answers were generated.
    questions = {}
    if manifest.get('snapshot_directory'):
        snapshot = Path(manifest['snapshot_directory']) / 'snapshots.json'
        if sha(snapshot) != manifest['snapshots_sha256']:
            raise ValueError('Frozen retrieval snapshot changed')
        questions = {r['query']['query_id']: r['query']['text']
                     for r in json.loads(snapshot.read_text(encoding='utf-8'))}
    prepared = []
    for index, row in enumerate(rows):
        question = row.get('question') or questions.get(row['query_id'])
        if not question:
            raise ValueError('Review needs original question text')
        contexts = [{'source': f'source_{i}', 'text': c['text']}
                    for i, c in enumerate(row.get('chunks', []), start=1)]
        evidence = row.get('decision', {}).get('signals', {}).get('evidence', [])
        prepared.append((index, row, {'question': question, 'answer': row['answer'],
                                     'retrieved_contexts': contexts,
                                     'quoted_evidence': [e['quote'] for e in evidence]}))
    secrets.SystemRandom().shuffle(prepared)
    destination.mkdir(parents=True, exist_ok=False)
    public = destination / 'reviewer_packet'
    public.mkdir()
    mapping, items = [], []
    for number, (index, row, content) in enumerate(prepared, start=1):
        item_id = f'item_{number:03d}'
        file = public / (item_id + '.json')
        write_json(file, content)
        items.append({'item_id': item_id, 'file': file.name, 'sha256': sha(file)})
        mapping.append({'item_id': item_id, 'row_index': index, 'query_id': row['query_id'],
                        'config': row['config'], 'condition': row['condition'],
                        'repeat_idx': row.get('repeat_idx')})
    with (public / 'worksheet.csv').open('x', encoding='utf-8-sig', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({'item_id': i['item_id']} for i in items)
    instructions = '''# Đánh giá câu trả lời và Utility

Chỉ giao reviewer_packet cho người không tạo câu trả lời/nhãn. Không xem mapping
nội bộ hoặc điểm chấm tự động trước khi đánh giá. Mỗi JSON chứa câu hỏi, câu trả
lời, ngữ cảnh truy xuất và trích dẫn được hệ thống dùng. Không có nhãn cấu hình,
model, condition hay đáp án gợi ý trong JSON. Phong cách câu trả lời/trích dẫn có
thể gợi ý cấu hình, nên đây không phải bảo đảm mù hoàn toàn.

Nhóm cần thống nhất rubric bên dưới và đối chiếu quy chế chuẩn trước test cuối.
Đây là rubric đề xuất cho đồ án; công cụ không chứng nhận nó đã được giảng viên duyệt.
Không dùng chuỗi trùng đáp án hoặc điểm correct tự động để thay Utility.

Điền worksheet.csv, giữ nguyên item_id:
- correctness: correct/incorrect/uncertain, theo đáp án/ngữ nghĩa quy chế đã được
  nhóm xác nhận. Nếu thiếu căn cứ hoặc khác biệt diễn đạt còn tranh luận, dùng uncertain.
- evidence_relevance: 0 (không có bằng chứng liên quan), 1 (liên quan một phần),
  2 (trực tiếp đủ để trả lời). Trích dẫn khớp nguồn chưa chứng minh nguồn đúng.
- refusal_wrt_context: appropriate/inappropriate/not_refusal/uncertain, xét riêng
  ngữ cảnh được cung cấp. Không có bằng chứng trong top-k có thể cần từ chối.
- refusal_wrt_corpus: cùng các giá trị trên, xét toàn kho quy chế đã xác nhận.
  Kho có đáp án nhưng top-k mất đáp án vẫn là thất bại phục vụ người hỏi.
- utility: 0 (không dùng được/sai hoặc gây hiểu nhầm), 1 (có ích một phần, còn thiếu
  nội dung/điều kiện/bằng chứng cần thiết), 2 (đáp ứng câu hỏi rõ, đúng và có căn cứ;
  với câu thực sự thiếu thông tin, từ chối phù hợp có thể đạt 2).
- reviewer, reviewed_at (ISO 8601 có múi giờ), notes: ghi người trực tiếp đánh giá,
  thời điểm và lý do cụ thể. reviewed_manually và independent_of_author chỉ điền
  yes khi đúng thực tế. Không điền hàng loạt từ nhãn người tạo.

Giải quyết uncertain trước khi khóa nhãn. Khóa chỉ ghi nhận xác nhận do người
duyệt tự khai; không xác thực tài khoản hay chứng minh tính độc lập của họ.
'''
    (public / 'README.md').write_text(instructions, encoding='utf-8')
    write_json(public / 'manifest.json', {'status': 'pending_independent_answer_review', 'items': items})
    write_json(destination / 'mapping_private.json', mapping)
    write_json(destination / 'source.json', {'run_directory': str(run_directory),
                                           'manifest_sha256': sha(manifest_path), 'runs_sha256': sha(runs_path),
                                           'public_manifest_sha256': sha(public / 'manifest.json'),
                                           'mapping_sha256': sha(destination / 'mapping_private.json')})
    return public


def validate_packet(directory):
    directory = Path(directory)
    public = directory / 'reviewer_packet'
    source = json.loads((directory / 'source.json').read_text(encoding='utf-8'))
    run = Path(source['run_directory'])
    if sha(run / 'runs.jsonl') != source['runs_sha256'] or sha(run / 'manifest.json') != source['manifest_sha256']:
        raise ValueError('Source experiment changed during review')
    if (sha(public / 'manifest.json') != source['public_manifest_sha256'] or
            sha(directory / 'mapping_private.json') != source['mapping_sha256']):
        raise ValueError('Review manifest or item mapping changed')
    mapping = json.loads((directory / 'mapping_private.json').read_text(encoding='utf-8'))
    index = json.loads((public / 'manifest.json').read_text(encoding='utf-8'))
    rows = read_worksheet(public / 'worksheet.csv', FIELDS)
    items = {i['item_id']: i for i in index['items']}
    lookup = {r['item_id']: r for r in mapping}
    if (len(items) != len(index['items']) or len(lookup) != len(mapping) or len(rows) != len(items)
            or {r['item_id'] for r in rows} != items.keys() or lookup.keys() != items.keys()):
        raise ValueError('Missing, extra or duplicate review items')
    decisions = []
    for row in rows:
        issues = row_issues(row, 'answers')
        if issues:
            raise ValueError(f"Unresolved review {row['item_id']}: {issues}")
        item = items[row['item_id']]
        if Path(item['file']).name != item['file'] or sha(public / item['file']) != item['sha256']:
            raise ValueError('Reviewed answer packet changed')
        decisions.append({**lookup[row['item_id']], **row})
    return {'status': 'locked_self_reported_manual_answer_review', 'source': source,
                        'identity_verification': 'Self-reported; not authenticated',
                        'worksheet_sha256': sha(public / 'worksheet.csv'), 'reviews': decisions}


def lock_packet(directory):
    value = validate_packet(directory)
    output = Path(directory) / 'answer_review_lock.json'
    write_json(output, value)
    return output

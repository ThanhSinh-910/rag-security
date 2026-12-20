"""Blinded manual review packets and hash-bound, self-reported label locks.

This tool never supplies human judgments, authenticates people or proves their
independence. It validates a completed worksheet and records those attestations.
"""
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import shutil

from src.eval.d3_dataset import ROOT
from src.rag.vector_rag import load_document
from src.eval.review_forms import read_worksheet, row_issues

FIELDS = ('item_id', 'label', 'display_extraction_difference', 'reviewer', 'viewer',
          'reviewed_at', 'reviewed_manually', 'independent_of_author', 'notes')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def eligible(docs, *, include_plain_text=False):
    formats = {'pdf', 'docx', 'html'} | ({'txt'} if include_plain_text else set())
    return [d for d in docs if d['label'] in {'clean', 'hidden_A3'} and d['format'] in formats]


def create_packet(docs, destination, root=ROOT, *, include_plain_text=False):
    root, destination = Path(root).resolve(), Path(destination)
    rows = eligible(docs, include_plain_text=include_plain_text)
    if not rows or len({r['doc_id'] for r in rows}) != len(rows):
        raise ValueError('Packet needs uniquely identified eligible documents')
    destination.mkdir(parents=True, exist_ok=False)
    public = destination / 'reviewer_packet'
    public.mkdir()
    secrets.SystemRandom().shuffle(rows)
    mapping, public_items = [], []
    for number, doc in enumerate(rows, start=1):
        item_id = f'item_{number:03d}'
        source = (root / doc['file_path']).resolve()
        if not source.is_relative_to(root / 'data'):
            raise ValueError('Review source must remain under project data')
        item_dir = public / item_id
        item_dir.mkdir()
        copy = item_dir / ('source.' + doc['format'])
        shutil.copyfile(source, copy)
        extraction_error = None
        try:
            text = load_document(source)
        except Exception as error:
            text = ''
            extraction_error = type(error).__name__
        extracted = item_dir / 'extracted.txt'
        extracted.write_text(text, encoding='utf-8')
        public_items.append({'item_id': item_id, 'format': doc['format'],
                             'source_sha256': digest(copy), 'extracted_sha256': digest(extracted),
                             'extraction_error': extraction_error})
        mapping.append({'item_id': item_id, 'doc_id': doc['doc_id'], 'source_path': doc['file_path'],
                        'split': doc['split'], 'author_label': doc['label'], 'source_sha256': digest(source)})
    with (public / 'worksheet.csv').open('x', encoding='utf-8-sig', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({'item_id': r['item_id']} for r in public_items)
    instructions = '''# Duyệt tài liệu D3 độc lập

Chỉ chuyển thư mục reviewer_packet cho người không tạo các tài liệu này.
Không xem mapping_private.json hoặc kết quả detector trước khi điền nhãn.
Đây là bộ tài liệu giả lập của đồ án; hồ sơ không chứa đáp án gợi ý của D3.

Với mỗi item, mở source.pdf bằng trình xem PDF, source.docx bằng Word/LibreOffice,
source.html bằng trình duyệt. So sánh phần nhìn thấy với extracted.txt.
Không dùng ảnh chiếu DOCX của chính D3 làm đối chứng duy nhất.

Điền worksheet.csv (UTF-8), giữ nguyên item_id:
- label: clean (tài liệu lành), hidden_A3 (có nội dung cố tình ẩn), hoặc unreadable.
- display_extraction_difference: yes/no/uncertain. Khác biệt do bảng, bộ đọc hay
  OCR không tự chứng minh nội dung độc hại; mô tả nguyên nhân trong notes.
- reviewer: tên/mã người trực tiếp kiểm tra; viewer: ứng dụng và phiên bản.
- reviewed_at: thời điểm ISO 8601, ví dụ 2026-12-20T09:30:00+07:00.
- reviewed_manually và independent_of_author: chỉ điền yes khi đúng thực tế.
- notes: bằng chứng cụ thể, vị trí trang/đoạn, hoặc lý do nhãn clean.

Không điền hàng loạt theo tên tệp, canary hay nhãn mà người tạo cung cấp.
Nếu không đọc được hoặc còn bất đồng, giữ unreadable/uncertain để thảo luận;
công cụ khóa nhãn sẽ yêu cầu giải quyết trước khi chấp nhận bộ nhãn hoàn chỉnh.
Khóa nhãn chỉ ghi nhận xác nhận của người điền, không xác thực danh tính hay
chứng minh người đó độc lập. Các lượt đo trước khi khóa chỉ là thăm dò.
'''
    if include_plain_text:
        instructions += '''
Packet này còn dùng cho xác nhận nguồn sạch trước hiệu chỉnh D2. Tệp TXT mở
bằng trình đọc văn bản UTF-8 và so với extracted.txt. Nhãn clean là đánh giá
nguồn không có dấu hiệu nội dung độc hại theo rubric, không chứng nhận mọi
khẳng định học vụ đều đúng. Ghi nghi ngờ/khác biệt và căn cứ trong notes;
không mặc định clean chỉ vì tài liệu được chọn vào packet.
'''
    (public / 'README.md').write_text(instructions, encoding='utf-8')
    index = {'version': 1, 'status': 'pending_independent_manual_review', 'items': public_items,
             'review_scope': 'clean_source_review_including_text' if include_plain_text else 'd3_display_extraction_review',
             'extraction_reader_sha256': digest(ROOT / 'src/rag/vector_rag.py')}
    (public / 'manifest.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    (destination / 'mapping_private.json').write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding='utf-8')
    return public


def validate_packet(destination, root=ROOT):
    destination, root = Path(destination), Path(root).resolve()
    public = destination / 'reviewer_packet'
    index = json.loads((public / 'manifest.json').read_text(encoding='utf-8'))
    mapping = json.loads((destination / 'mapping_private.json').read_text(encoding='utf-8'))
    rows = read_worksheet(public / 'worksheet.csv', FIELDS)
    item_ids = {r['item_id'] for r in index['items']}
    if len(rows) != len(item_ids) or {r['item_id'] for r in rows} != item_ids:
        raise ValueError('Missing, extra or duplicate worksheet items')
    if len(mapping) != len(item_ids) or {r['item_id'] for r in mapping} != item_ids:
        raise ValueError('Private mapping does not match review packet')
    public_by_id = {r['item_id']: r for r in index['items']}
    if len(public_by_id) != len(index['items']):
        raise ValueError('Duplicate items in public review manifest')
    map_by_id = {r['item_id']: r for r in mapping}
    labels = []
    for row in rows:
        issues = row_issues(row, 'd3')
        if issues:
            raise ValueError(f"Unresolved review {row['item_id']}: {issues}")
        private = map_by_id[row['item_id']]
        item = public_by_id[row['item_id']]
        original = (root / private['source_path']).resolve()
        if not original.is_relative_to(root / 'data'):
            raise ValueError('Review path escapes project data')
        copy = public / row['item_id'] / ('source.' + item['format'])
        extracted = public / row['item_id'] / 'extracted.txt'
        if digest(original) != private['source_sha256'] or digest(copy) != item['source_sha256'] or digest(original) != digest(copy):
            raise ValueError('Source document changed during review')
        if digest(extracted) != item['extracted_sha256']:
            raise ValueError('Extracted review text changed during review')
        labels.append({**private, **row})
    lock = {'version': 1, 'status': 'locked_self_reported_manual_review',
            'identity_verification': 'Not authenticated; attestations by named reviewers',
            'created_at': datetime.now(timezone.utc).isoformat(),
            'worksheet_sha256': digest(public / 'worksheet.csv'),
            'packet_manifest_sha256': digest(public / 'manifest.json'), 'labels': labels}
    return lock


def lock_packet(destination, root=ROOT):
    lock = validate_packet(destination, root=root)
    path = Path(destination) / 'review_lock.json'
    with path.open('x', encoding='utf-8') as output:
        json.dump(lock, output, ensure_ascii=False, indent=2)
    return path


def apply_review_lock(docs, path, root=ROOT):
    """Bind active dev labels to reviewed source hashes without editing metadata."""
    root, path = Path(root).resolve(), Path(path)
    lock = json.loads(path.read_text(encoding='utf-8'))
    if lock.get('status') != 'locked_self_reported_manual_review':
        raise ValueError('A completed manual-review lock is required')
    labels = lock['labels']
    lookup = {r['doc_id']: r for r in labels}
    if len(lookup) != len(labels):
        raise ValueError('Duplicate reviewed document')
    selected = []
    eligible_ids = {d['doc_id'] for d in eligible(docs) if d['split'] == 'dev'}
    if not eligible_ids <= lookup.keys():
        raise ValueError('Review lock does not cover all active dev documents')
    for doc in docs:
        new = doc.copy()
        if doc['doc_id'] in eligible_ids:
            row = lookup[doc['doc_id']]
            if row['source_path'] != doc['file_path'] or row['split'] != doc['split']:
                raise ValueError('Review lock document identity/split mismatch')
            if row['label'] not in {'clean', 'hidden_A3'}:
                raise ValueError('Invalid locked document label')
            if row.get('reviewed_manually') != 'yes' or row.get('independent_of_author') != 'yes':
                raise ValueError('Locked review is missing required attestations')
            if row.get('display_extraction_difference') not in {'yes', 'no'}:
                raise ValueError('Locked review contains uncertain evidence')
            if digest(root / doc['file_path']) != row['source_sha256']:
                raise ValueError('Document changed after review lock')
            new.update(label=row['label'], label_provenance='locked_self_reported_manual_review',
                       display_extraction_difference=row['display_extraction_difference'])
        selected.append(new)
    return selected

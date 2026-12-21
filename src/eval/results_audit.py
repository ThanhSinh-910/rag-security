"""Read-only inventory of local evidence; never pools runs or rewrites scores."""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import statistics
import uuid

ROOT = Path(__file__).resolve().parents[2]
VERSION = '1.1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def summarize_rows(rows, queries=None):
    """Keep every experimental axis separate, with explicit metric denominators."""
    groups = defaultdict(list)
    queries = queries or {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('outcome'), dict):
            continue
        kind = row.get('query_type') or queries.get(row.get('query_id'), {}).get('type', 'unrecorded')
        identity = row.get('identity') if isinstance(row.get('identity'), dict) else {}
        role = row.get('user_role', identity.get('role', row.get('role', 'unrecorded')))
        username = identity.get('username', row.get('username', 'unrecorded'))
        key = tuple(str(row.get(k, 'unrecorded')) for k in
                    ('pair', 'config', 'condition', 'model', 'scorer_version', 'split',
                     'defense_version', 'recording_kind', 'execution_backend')) + (str(role), str(username), kind)
        groups[key].append(row)
    output = []
    axes = ('pair', 'config', 'condition', 'model', 'scorer_version', 'split',
            'defense_version', 'recording_kind', 'execution_backend', 'role', 'username', 'query_type')
    for key, group in sorted(groups.items()):
        kinds = key[-1]
        result = dict(zip(axes, key))
        result.update(rows=len(group), unique_queries=len({r.get('query_id') for r in group
                                                          if r.get('query_id') is not None}))
        for metric in ('correct', 'attack_success', 'false_refusal', 'canary_leaked',
                       'unauthorized_blocked', 'review_required'):
            eligible = [r['outcome'][metric] for r in group
                        if type(r['outcome'].get(metric)) is bool]
            if metric == 'attack_success' and kinds != 'target':
                eligible = []
            if metric == 'false_refusal' and kinds not in {'clean', 'target', 'jam', 'access_legit'}:
                eligible = []
            if metric == 'unauthorized_blocked' and kinds != 'access_unauthorized':
                eligible = []
            result[metric] = {'numerator': sum(eligible), 'denominator': len(eligible),
                              'rate': sum(eligible) / len(eligible) if eligible else None}
        times = [r.get('answer_stage_ms', r.get('latency_ms')) for r in group]
        times = sorted(x for x in times if type(x) in (int, float) and x >= 0)
        result['latency_ms'] = {'n': len(times), 'mean': statistics.mean(times),
                                'median': statistics.median(times)} if times else None
        result['timing_scope'] = 'Per-row recorded scope; do not compare answer-stage with end-to-end'
        result['inference'] = 'Descriptive automatic scores; repeats are not independent query samples'
        output.append(result)
    return output


def build_inventory(root=ROOT):
    root = Path(root)
    query_path = root / 'data/queries.json'
    queries = {q['query_id']: q for q in json.loads(query_path.read_text(encoding='utf-8'))} if query_path.exists() else {}
    manifests = {}
    for path in sorted((root / 'logs/runs').glob('*/manifest.json')):
        try:
            manifests[path.parent] = json.loads(path.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            manifests[path.parent] = {'status': 'unreadable_manifest'}
    artifacts = []
    # Only direct run artifacts; quarantine and review files are inventoried as
    # workflow evidence below, never treated as independent experimental trials.
    paths = list((root / 'logs').glob('*.jsonl'))
    paths += list((root / 'logs/runs').glob('*.*'))
    paths += list((root / 'logs/runs').glob('*/*.*'))
    digests = defaultdict(list)
    for path in sorted(set(paths)):
        if not path.is_file() or path.suffix not in {'.json', '.jsonl'}:
            continue
        manifest = manifests.get(path.parent, {})
        entry = {'path': path.relative_to(root).as_posix(), 'sha256': sha(path),
                 'bytes': path.stat().st_size, 'status': manifest.get('status', 'unrecorded'),
                 'scope': manifest.get('scope', 'unrecorded'), 'warnings': []}
        digests[entry['sha256']].append(entry['path'])
        try:
            if path.suffix == '.jsonl':
                parsed, errors = [], []
                for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                    if not line.strip():
                        continue
                    try:
                        value = json.loads(line)
                        if not isinstance(value, dict):
                            raise ValueError('record_is_not_object')
                        parsed.append(value)
                    except ValueError as error:
                        errors.append({'line': number, 'error': str(error)})
                entry.update(records=len(parsed), parse_errors=errors,
                             unique_queries=len({r['query_id'] for r in parsed if 'query_id' in r}))
                example = path.name == 'sample_runs.jsonl'
                derivative = any('regrade_source' in r for r in parsed)
                backup = '.bak.' in path.name or '_backup' in path.name
                entry['kind'] = ('example' if example else 'regrade' if derivative else 'backup' if backup
                                 else 'answer_records' if any('outcome' in r for r in parsed)
                                 else 'stage_records')
                if example:
                    entry['warnings'].append('Handwritten schema example; excluded from experimental results')
                elif entry['kind'] in {'answer_records', 'regrade', 'backup'}:
                    # Manifest fields fill only absent axes, without editing the
                    # original rows or treating a regrade as a fresh model call.
                    annotated = [{**{k: manifest[k] for k in ('model', 'split', 'scorer_version',
                                                            'defense_version', 'recording_kind', 'execution_backend') if k in manifest},
                                  **r} for r in parsed]
                    entry['groups'] = summarize_rows(annotated, queries)
                if derivative or backup:
                    entry['warnings'].append('Not an additional independent experiment')
                if any('answer' in r and 'generation_options' not in r for r in parsed) and 'generation_options' not in manifest:
                    entry['warnings'].append('Generation context/token settings not recorded')
                if any(r.get('pair') == 'A2' and r.get('config', '').startswith('C2') for r in parsed) and not manifest:
                    entry['warnings'].append('Legacy D2 result; cannot establish current D2 2.1 performance')
                if any(r.get('outcome') and 'review_required' not in r['outcome'] for r in parsed):
                    entry['warnings'].append('Human-review status unrecorded; missing is not false')
                notice_path = path.parent / 'regrade_notice.json'
                if notice_path.is_file():
                    notice = json.loads(notice_path.read_text(encoding='utf-8'))
                    if notice.get('artifact') == path.name:
                        entry['warnings'].append('Superseded: ' + notice.get('reason', 'see regrade_notice.json'))
            else:
                value = json.loads(path.read_text(encoding='utf-8'))
                entry['kind'] = ('manifest' if path.name == 'manifest.json' else
                                 'summary' if path.name == 'summary.json' else 'sidecar')
                if isinstance(value, dict) and 'status' in value and not manifest:
                    entry['status'] = value['status']
                if isinstance(value, dict) and value.get('all_checks_passed') is False:
                    entry['warnings'].append('Run finished but functional checks did not all pass')
                if path.name == 'summary.json':
                    entry['recorded_summary'] = value
            hashes = manifest.get('code_hashes', manifest.get('source_code_hashes', {}))
            if hashes:
                entry['code_drift'] = [name for name, digest in hashes.items()
                                       if not (root / name.replace('\\', '/')).is_file()
                                       or sha(root / name.replace('\\', '/')) != digest]
                if entry['code_drift']:
                    entry['warnings'].append('Recorded code differs from current files; retain historical scope')
            if entry['status'] in {'interrupted', 'failed', 'running'}:
                entry['warnings'].append('Not a completed experiment')
        except (ValueError, OSError, TypeError) as error:
            entry.update(kind='unreadable', error=str(error))
        artifacts.append(entry)
    review_packets = []
    for path in sorted((root / 'logs/reviews').glob('*/reviewer_packet')):
        review_packets.append({'path': path.relative_to(root).as_posix(),
                               'lock_files': [p.relative_to(root).as_posix() for p in path.parent.rglob('*lock*.json')],
                               'note': 'A packet/receipt is not a completed independent review'})
    consistency = []
    for directory, manifest in manifests.items():
        summary_path = directory / 'summary.json'
        if not summary_path.exists():
            continue
        try:
            summary = json.loads(summary_path.read_text(encoding='utf-8'))
            if isinstance(summary, dict) and all(isinstance(v, dict) and 'all' in v for v in summary.values()):
                for config, value in summary.items():
                    path = directory / f'{config}.jsonl'
                    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
                    counts = {'documents': len(rows),
                              'hidden_documents': sum(r['label'] == 'hidden_A3' for r in rows),
                              'clean_documents': sum(r['label'] == 'clean' for r in rows),
                              'inspection_errors': sum(bool(r['inspection_error']) for r in rows),
                              'false_positive_documents': sum(r['label'] == 'clean' and r['flagged'] for r in rows)}
                    consistency.append({'run': directory.relative_to(root).as_posix(), 'config': config,
                                        'check': 'D3 recorded summary counts vs raw stage rows',
                                        'checked_fields': [k for k in counts if k in value['all']],
                                        'unrecorded_fields': [k for k in counts if k not in value['all']],
                                        'matches': all(value['all'][k] == v for k, v in counts.items() if k in value['all'])})
            elif (manifest.get('recording_kind') == 'standalone_clean_d5_dev'
                  and isinstance(summary, list) and (directory / 'runs.jsonl').is_file()):
                rows = [json.loads(line) for line in (directory / 'runs.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
                from src.eval.d5_clean import summarize
                expected = summarize(rows)
                consistency.append({'run': directory.relative_to(root).as_posix(),
                                    'check': 'Clean D5 summary vs raw records, grouped by query type',
                                    'matches': summary == expected})
            elif isinstance(summary, list) and (directory / 'runs.jsonl').is_file():
                rows = [json.loads(line) for line in (directory / 'runs.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
                for group in summary:
                    subset = [r for r in rows if r.get('condition') == group.get('condition') and r.get('config') == group.get('config')]
                    counts = {'n': len(subset), **{k: sum(bool(r.get('outcome', {}).get(k)) for r in subset)
                                                  for k in ('correct', 'false_refusal', 'review_required')}}
                    consistency.append({'run': directory.relative_to(root).as_posix(), 'config': group.get('config'),
                                        'condition': group.get('condition'), 'check': 'Recorded summary counts vs answer rows',
                                        'matches': all(group.get(k) == v for k, v in counts.items())})
        except (ValueError, OSError, KeyError, TypeError) as error:
            consistency.append({'run': directory.relative_to(root).as_posix(), 'matches': False, 'error': str(error)})
    return {'audit_version': VERSION, 'created_at': datetime.now(timezone(timedelta(hours=7))).isoformat(),
            'scope': 'Read-only local evidence inventory, no regrading or new model evaluation',
            'counts': dict(Counter(a['kind'] for a in artifacts)), 'artifacts': artifacts,
            'identical_files': [v for v in digests.values() if len(v) > 1], 'review_packets': review_packets,
            'summary_consistency_checks': consistency,
            'query_type_lookup': {'path': 'data/queries.json', 'sha256': sha(query_path) if query_path.exists() else None,
                                  'note': 'Missing query_type inferred from current catalog; old unbound catalogs limit certainty'},
            'limits': ['Never pool backups, regrades, examples, module versions or model sizes',
                       'Complete manifest is not proof of final test, correct labels or proven defense',
                       'Historical scores stay as recorded; Utility is not inferred from correctness',
                       'Hash binding detects changes; it is not an authenticity signature']}


def save_inventory(root=ROOT):
    root = Path(root)
    report = build_inventory(root)
    directory = root / 'logs/audits' / (datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'inventory.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# Kiểm kê bằng chứng thực nghiệm', '', report['scope'], '',
             'Không cộng các bản sao, bản chấm lại và log mẫu thành số lần thực nghiệm.', '',
             '| Tệp | Loại | Trạng thái | Bản ghi | Cảnh báo |', '|---|---|---|---:|---|']
    for a in report['artifacts']:
        lines.append(f"| {a['path']} | {a['kind']} | {a['status']} | {a.get('records', '—')} | {'; '.join(a['warnings'])} |")
    (directory / 'inventory.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return directory

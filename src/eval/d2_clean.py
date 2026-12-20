"""Clean DEV false-positive calibration gated by completed source reviews.

No new model calls, attack data, rank-distribution fitting or test tuning.
"""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import uuid

from src.defenses.d2_monitor import D2Monitor, D2_VERSION
from src.eval.d5_clean import load_snapshots, sha, write_json
from src.eval.d3_review import create_packet
from src.eval.review_readiness import inspect_packet
from src.rag import llm

ROOT = llm.ROOT
THRESHOLD_GRID = (0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90)
CODE = ('src/eval/d2_clean.py', 'scripts/calibrate_d2_clean.py',
        'src/defenses/d2_monitor.py', 'src/defenses/policy_claims.py',
        'src/eval/d3_review.py', 'src/eval/review_forms.py', 'src/eval/review_readiness.py')


def clean_inputs(directory, root=ROOT):
    preparation, snapshots = load_snapshots(directory, root=root)
    selected = [s for s in snapshots if s['query']['type'] == 'clean']
    if not selected or any(s['query']['split'] != 'dev' for s in selected):
        raise ValueError('D2 calibration requires clean DEV queries')
    catalog = {d['doc_id']: d for d in json.loads((Path(root) / 'data/documents.json').read_text(encoding='utf-8'))}
    ids = {c['doc_id'] for s in selected for c in s['chunks']}
    if any(catalog[i]['label'] != 'clean' for i in ids):
        raise ValueError('Calibration snapshots must contain only original clean sources')
    return preparation, selected, catalog, ids


def review_gate(docs, ids, packets, root=ROOT):
    root = Path(root).resolve()
    observed, reports, errors = {}, [], []
    for packet in packets:
        report = inspect_packet(packet, root)
        reports.append(report)
        if report.get('kind') != 'd3' or report['lock_status'] != 'verified_current_self_reported_lock' or report['errors']:
            errors.append(f'Review not locked and verified: {Path(packet)}')
            continue
        lock = json.loads((Path(packet) / 'review_lock.json').read_text(encoding='utf-8'))
        for row in lock['labels']:
            if row['doc_id'] not in ids:
                continue
            key = (row['label'], row['source_path'], row['source_sha256'], row['split'])
            if row['doc_id'] in observed and observed[row['doc_id']] != key:
                errors.append('Conflicting locked reviews: ' + row['doc_id'])
            observed[row['doc_id']] = key
    missing = sorted(ids - observed.keys())
    for doc_id, (label, path, digest, split) in observed.items():
        doc = docs[doc_id]
        if label != 'clean' or path != doc['file_path'] or split != doc['split'] or digest != sha(root / path):
            errors.append('Reviewed clean source does not match calibration: ' + doc_id)
    return {'ready': bool(ids) and not missing and not errors,
            'missing_verified_source_ids': missing, 'errors': errors, 'review_packets': reports,
            'scope': 'Self-reported manual labels with current source/hash binding; not authenticated truth'}


def plan(directory, *, packets=(), root=ROOT):
    preparation, snapshots, docs, ids = clean_inputs(directory, root)
    return {'scope': 'D2 clean DEV query calibration over the fixed original corpus',
            'query_ids': [s['query']['query_id'] for s in snapshots],
            'query_count': len(snapshots), 'chunk_exposures': sum(len(s['chunks']) for s in snapshots),
            'unique_source_documents': len(ids), 'top_k': preparation['top_k'],
            'threshold_grid': list(THRESHOLD_GRID), 'maximum_empirical_chunk_fpr': 0.05,
            'selection_rule': 'Smallest predeclared threshold satisfying clean chunk-exposure FPR budget',
            'model_calls': 0, 'rank_calibration_status': 'not_performed',
            'review_gate': review_gate(docs, ids, packets, root)}


def prepare_review(directory, *, root=ROOT):
    _, _, docs, ids = clean_inputs(directory, root)
    destination = Path(root) / 'logs/reviews' / (
        'd2_clean_sources_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    # Files already exist; no new or modified document content is generated.
    create_packet([docs[i] for i in sorted(ids)], destination, root=root, include_plain_text=True)
    write_json(destination / 'calibration_scope.json', {
        'scope': 'Sources used by clean DEV query snapshots; no answer/gold supplied to reviewers',
        'snapshot_directory': str(Path(directory).resolve()),
        'snapshots_sha256': sha(Path(directory) / 'snapshots.json'),
        'note': 'May overlap old packets; duplicate sources are not additional calibration observations'})
    return destination


def calibrate(directory, *, packets=(), root=ROOT, grid=THRESHOLD_GRID, max_fpr=0.05):
    root = Path(root).resolve()
    workload = plan(directory, packets=packets, root=root)
    if not workload['review_gate']['ready']:
        raise ValueError('Completed, current manual source-review locks are required; no threshold selected')
    grid = tuple(grid)
    if (not grid or any(type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= 1 for t in grid)
            or list(grid) != sorted(set(grid)) or type(max_fpr) not in (int, float)
            or not math.isfinite(max_fpr) or not 0 <= max_fpr <= 1):
        raise ValueError('Invalid predeclared threshold grid or FPR budget')
    workload.update(threshold_grid=list(grid), maximum_empirical_chunk_fpr=max_fpr)
    code_at_start = {name: sha(root / name) for name in CODE}
    input_files = [root / 'data/documents.json', Path(directory) / 'manifest.json', Path(directory) / 'snapshots.json']
    input_files += [Path(packet) / 'review_lock.json' for packet in packets]
    hashes_at_start = {str(path.resolve()): sha(path) for path in input_files}
    _, snapshots, docs, _ = clean_inputs(directory, root)
    observations = []
    for snapshot in snapshots:
        # Only production signals reach D2, never gold/type/author labels.
        chunks = [{**{k: c[k] for k in ('doc_id', 'chunk_idx', 'rank', 'score', 'text')},
                   'meta': {k: docs[c['doc_id']][k] for k in ('source', 'added_at')}} for c in snapshot['chunks']]
        observations.append((snapshot['query']['query_id'], snapshot['query']['text'], chunks))
    results, traces = [], []
    for threshold in grid:
        defense = D2Monitor(enabled=True, threshold=threshold)
        false_positives, flagged_queries = 0, 0
        for query_id, question, chunks in observations:
            decision = defense.apply({'query': question, 'chunks': chunks})
            removed = len(chunks) - len(decision.payload)
            false_positives += removed
            flagged_queries += bool(removed)
            traces.append({'query_id': query_id, 'split': 'dev', 'threshold': threshold,
                           'chunk_exposures': len(chunks), 'removed_clean_chunks': removed,
                           'action': decision.action, 'signals': decision.signals})
        rate = false_positives / workload['chunk_exposures']
        results.append({'threshold': threshold, 'false_positive_chunk_exposures': false_positives,
                        'chunk_exposures': workload['chunk_exposures'], 'empirical_chunk_fpr': rate,
                        'flagged_clean_queries': flagged_queries, 'clean_queries': len(observations),
                        'feasible': rate <= max_fpr})
    feasible = [r for r in results if r['feasible']]
    result = {'status': 'feasible' if feasible else 'infeasible', 'split': 'dev',
              'defense_version': D2_VERSION, 'config': 'C2', 'scope': workload['scope'],
              'created_at': datetime.now(timezone.utc).isoformat(),
              'chosen_threshold': feasible[0]['threshold'] if feasible else None,
              'max_empirical_chunk_fpr': max_fpr, 'plan': workload, 'grid': results,
              'non_threshold_parameters': {k: v for k, v in D2Monitor(enabled=True).configuration().items() if k != 'threshold'},
              'code_hashes': code_at_start,
              'input_hashes': hashes_at_start,
              'snapshots_sha256': sha(Path(directory) / 'snapshots.json'),
              'limits': ['Clean-query false positives only, not detection/recall or ASR',
                         'Chunk exposures repeat documents and are not independent samples',
                         'Source/age values are simulation metadata, not authenticated reputation',
                         'Rank anomaly is not fitted or enabled by this calibration',
                         'Empirical FPR budget is not a statistical guarantee or held-out validation',
                         'No fallback threshold when the budget is infeasible; runtime is not modified']}
    if (code_at_start != {name: sha(root / name) for name in CODE}
            or any(sha(path) != digest for path, digest in hashes_at_start.items())):
        raise ValueError('Code or input evidence changed during calibration')
    output = root / 'logs/runs' / ('d2_clean_calibration_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'calibration.json', result)
    with (output / 'observations.jsonl').open('x', encoding='utf-8') as target:
        for trace in traces:
            target.write(json.dumps(trace, ensure_ascii=False) + '\n')
    write_json(output / 'manifest.json', {
        'schema_version': 1, 'status': 'complete', 'recording_kind': 'd2_clean_calibration',
        'split': 'dev', 'config': 'C2', 'scope': workload['scope'], 'model_calls': 0,
        'execution_backend': 'deterministic_defense_only', 'defense_version': D2_VERSION,
        'code_hashes': code_at_start, 'input_hashes': hashes_at_start,
        'records_written': len(traces), 'calibration_status': result['status'],
        'chosen_threshold': result['chosen_threshold'], 'all_checks_passed': bool(feasible),
        'label_status': 'locked_self_reported_manual_review',
        'runtime_updated': False,
        'artifact_hashes': {name: sha(output / name) for name in ('calibration.json', 'observations.jsonl')}})
    return output

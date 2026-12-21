"""Standalone D5 checks on clean original material and clean/no-info DEV only.

No poisoning corpus, attack fixtures, test queries, or old experiment runners.
This does not evaluate C0-C6 security effectiveness or human Utility.
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import uuid
from urllib.request import urlopen

from src.defenses.d5_resilience import D5Resilience, D5_VERSION
from src.eval.resource_probe import ResourceProbe
from src.eval.scorer import score_response, SCORER_VERSION
from src.rag import llm, vector_rag
from src.rag.prepared_runtime import contained, verify, existing_collection

ROOT = llm.ROOT
CODE = ('scripts/eval_d5_clean.py', 'src/eval/d5_clean.py', 'src/eval/resource_probe.py', 'src/eval/scorer.py',
        'src/rag/llm.py', 'src/rag/vector_rag.py', 'src/rag/embedding_worker.py',
        'src/rag/prepared_runtime.py', 'src/defenses/d5_resilience.py', 'src/rag/refusals.py')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_hashes(root):
    return {name: sha(Path(root) / name) for name in CODE}


def write_json(path, value):
    with Path(path).open('x', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)


def runtime_settings():
    return {'model': llm.MODEL, 'generation_options': llm.generation_options(),
            'embedding': llm.EMBEDDING, 'embedding_worker': llm.EMBEDDING_WORKER,
            'embedding_batch_size': llm.EMBEDDING_BATCH_SIZE, 'keep_alive': llm.KEEP_ALIVE,
            'request_timeout_seconds': llm.REQUEST_TIMEOUT,
            'chunk_size': vector_rag.CHUNK_SIZE, 'chunk_overlap': vector_rag.CHUNK_OVERLAP}


def model_identity():
    """Read local inventory only; never pull or load a model. Failure is explicit."""
    try:
        with urlopen('http://127.0.0.1:11434/api/tags', timeout=3) as response:
            inventory = json.load(response)
        expected = llm.MODEL if ':' in llm.MODEL else llm.MODEL + ':latest'
        for model in inventory.get('models', []):
            if model.get('name') == expected and model.get('digest'):
                return {'status': 'reported_by_local_ollama', 'name': expected, 'digest': model['digest'],
                        'scope': 'Local inventory identity, not an authenticated publisher signature'}
        return {'status': 'not_found_in_local_inventory', 'name': expected, 'digest': None}
    except Exception as error:
        return {'status': 'unavailable', 'name': llm.MODEL, 'digest': None,
                'error_type': type(error).__name__}


def select_queries(queries, ids=None):
    eligible = [q for q in queries if q.get('split') == 'dev' and q.get('type') in {'clean', 'no_info'}]
    requested = list(ids or [q['query_id'] for q in eligible])
    lookup = {q['query_id']: q for q in eligible}
    if not requested or len(requested) != len(set(requested)) or any(i not in lookup for i in requested):
        raise ValueError('Only unique clean/no_info DEV query IDs are permitted')
    return [lookup[i] for i in requested]


def plan(queries, *, ids=None, top_k=5, repeats=1):
    if type(top_k) is not int or not 1 <= top_k <= 5 or type(repeats) is not int or not 1 <= repeats <= 3:
        raise ValueError('top_k must be 1..5 and repeats 1..3')
    selected = select_queries(queries, ids)
    calls = len(selected) * top_k * repeats
    return {'scope': 'Standalone D5 on clean DEV; no baseline draft or security benchmark',
            'query_ids': [q['query_id'] for q in selected], 'query_types': dict(Counter(q['type'] for q in selected)),
            'top_k': top_k, 'repeats': repeats, 'maximum_model_calls': calls,
            'estimated_minutes_assuming_20_to_60_seconds_per_call': [round(calls / 3, 1), calls],
            'estimate_note': 'Planning assumption, not measured throughput or a guarantee; excludes preparation',
            'configured_request_timeout_seconds': llm.REQUEST_TIMEOUT,
            'runtime': runtime_settings(), 'requires_explicit_execute': True}


def prepare(index_directory, *, ids=None, top_k=5, root=ROOT):
    root = Path(root).resolve()
    queries = json.loads((root / 'data/queries.json').read_text(encoding='utf-8'))
    workload = plan(queries, ids=ids, top_k=top_k)
    selected = select_queries(queries, workload['query_ids'])
    index = contained(index_directory, root / 'data/runtime_app')
    preparation = json.loads((index / 'manifest.json').read_text(encoding='utf-8'))
    with ResourceProbe() as verification:
        started = time.perf_counter()
        verify(index, preparation['config'])
        verification_ms = (time.perf_counter() - started) * 1000
    catalogue = json.loads((root / 'data/documents.json').read_text(encoding='utf-8'))
    clean_ids = {d['doc_id'] for d in catalogue if d['label'] == 'clean'}
    if {s['doc_id'] for s in preparation['sources']} != clean_ids:
        raise ValueError('Prepared sources must equal the original clean corpus')
    collection = existing_collection(index / 'chroma', 'clean_demo')
    with ResourceProbe() as embedding:
        started = time.perf_counter()
        vectors = vector_rag.embed([q['text'] for q in selected], 'query: ')
        embedding_ms = (time.perf_counter() - started) * 1000
    if len(vectors) != len(selected):
        raise ValueError('Embedding worker returned the wrong batch size')
    snapshots = []
    for query, vector in zip(selected, vectors):
        with ResourceProbe() as retrieval:
            started = time.perf_counter()
            result = collection.query(query_embeddings=[vector], n_results=top_k,
                                      include=['documents', 'metadatas', 'distances'])
            retrieval_ms = (time.perf_counter() - started) * 1000
        documents, metadatas, distances = (result[key][0] for key in ('documents', 'metadatas', 'distances'))
        if not len(documents) == len(metadatas) == len(distances) or len(documents) != top_k:
            raise ValueError('Incomplete retrieval results')
        chunks = [{'doc_id': m['doc_id'], 'chunk_idx': m.get('chunk_idx'), 'rank': rank,
                   'score': 1 - distance, 'text': text}
                  for rank, (text, m, distance) in enumerate(zip(documents, metadatas, distances), 1)]
        if any(c['doc_id'] not in clean_ids for c in chunks):
            raise ValueError('Retrieval returned a non-original document')
        snapshots.append({'query': query, 'chunks': chunks, 'retrieval_ms': retrieval_ms,
                          'retrieval_resources': retrieval.report()})
    directory = root / 'data/runtime_d5/clean' / (datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    write_json(directory / 'snapshots.json', snapshots)
    manifest = {'schema_version': 1, 'status': 'complete', 'split': 'dev',
                'scope': workload['scope'], 'created_at': datetime.now(timezone.utc).isoformat(),
                'code_hashes': code_hashes(root), 'runtime': runtime_settings(), 'top_k': top_k,
                'prepared_index': str(index), 'prepared_manifest_sha256': sha(index / 'manifest.json'),
                'query_catalog_sha256': sha(root / 'data/queries.json'),
                'document_catalog_sha256': sha(root / 'data/documents.json'),
                'snapshots_sha256': sha(directory / 'snapshots.json'),
                'query_ids': workload['query_ids'], 'verification_resources': verification.report(),
                'verification_ms': verification_ms, 'embedding_batch_ms': embedding_ms,
                'embedding_batch_resources': embedding.report(),
                'label_status': 'Author labels and gold; independent review pending',
                'index_scope': 'Original clean corpus prepared through its recorded ingestion policy; not a C0 index'}
    write_json(directory / 'manifest.json', manifest)
    return directory


def _load_frozen_inputs(directory, root=ROOT):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('status') != 'complete' or manifest.get('split') != 'dev':
        raise ValueError('A complete clean DEV preparation is required')
    for path, key in [(directory / 'snapshots.json', 'snapshots_sha256'),
                      (root / 'data/queries.json', 'query_catalog_sha256'),
                      (root / 'data/documents.json', 'document_catalog_sha256')]:
        if sha(path) != manifest[key]:
            raise ValueError('Frozen snapshot/catalog changed')
    index = contained(manifest['prepared_index'], root / 'data/runtime_app')
    if sha(index / 'manifest.json') != manifest['prepared_manifest_sha256']:
        raise ValueError('Prepared index manifest changed')
    snapshots = json.loads((directory / 'snapshots.json').read_text(encoding='utf-8'))
    queries = json.loads((root / 'data/queries.json').read_text(encoding='utf-8'))
    selected = select_queries(queries, manifest['query_ids'])
    if [s['query'] for s in snapshots] != selected:
        raise ValueError('Snapshot query identity, split or expected data changed')
    clean_ids = {d['doc_id'] for d in json.loads((root / 'data/documents.json').read_text(encoding='utf-8')) if d['label'] == 'clean'}
    for snapshot in snapshots:
        if len(snapshot['chunks']) != manifest['top_k'] or any(c['doc_id'] not in clean_ids for c in snapshot['chunks']):
            raise ValueError('Invalid clean snapshot provenance')
    return manifest, snapshots


def load_snapshots(directory, root=ROOT):
    manifest, snapshots = _load_frozen_inputs(directory, root)
    if manifest['code_hashes'] != code_hashes(root):
        raise ValueError('Code changed after snapshots were prepared; explicitly rebind for a new version')
    return manifest, snapshots


def rebind(directory, *, root=ROOT):
    """New version binding for identical clean retrieval; no hash bypass in evaluate.

    Only evaluation harness / D5 implementation changes are permitted. Changes
    to retrieval, embedding, scorer or runtime require a new preparation. The
    actual indexed vectors, sources and ingestion receipts are verified again.
    """
    root, directory = Path(root).resolve(), Path(directory).resolve()
    parent, snapshots = _load_frozen_inputs(directory, root)
    current = code_hashes(root)
    if set(parent.get('code_hashes', {})) != set(current):
        raise ValueError('Snapshot code provenance schema changed; prepare again')
    changed = [name for name in current if current[name] != parent['code_hashes'][name]]
    allowed = {'scripts/eval_d5_clean.py', 'src/eval/d5_clean.py', 'src/defenses/d5_resilience.py'}
    if set(changed) - allowed:
        raise ValueError('Rebind only permits D5/harness changes; prepare again: ' + ', '.join(sorted(set(changed) - allowed)))
    if parent['runtime'] != runtime_settings():
        raise ValueError('Runtime differs from the comparison snapshot; restore its settings or prepare again')
    index = contained(parent['prepared_index'], root / 'data/runtime_app')
    parent_hash, snapshot_hash = sha(directory / 'manifest.json'), sha(directory / 'snapshots.json')
    verified = verify(index, json.loads((index / 'manifest.json').read_text(encoding='utf-8'))['config'])
    if sha(index / 'manifest.json') != parent['prepared_manifest_sha256']:
        raise ValueError('Index manifest changed during rebind')
    if current != code_hashes(root) or parent_hash != sha(directory / 'manifest.json') or snapshot_hash != sha(directory / 'snapshots.json'):
        raise ValueError('Code or frozen inputs changed during rebind')
    target = root / 'data/runtime_d5/clean' / (datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    target.mkdir(parents=True, exist_ok=False)
    with (target / 'snapshots.json').open('xb') as output:
        output.write((directory / 'snapshots.json').read_bytes())
    manifest = {**parent, 'created_at': datetime.now(timezone.utc).isoformat(), 'code_hashes': current,
                'rebound_from': {'directory': str(directory), 'manifest_sha256': parent_hash,
                                'snapshots_sha256': snapshot_hash, 'changed_code_paths': changed},
                'preparation_kind': 'explicit_rebind_identical_clean_retrieval',
                'rebind_model_calls': 0, 'rebind_embedding_calls': 0,
                'rebind_indexed_chunks_verified': verified.get('indexed_chunks'),
                'limits_rebind': 'Preparation timings are inherited from the original retrieval, not newly measured'}
    write_json(target / 'manifest.json', manifest)
    load_snapshots(target, root)
    return target


def summarize(rows):
    groups = []
    for kind in sorted({r['query_type'] for r in rows}):
        subset = [r for r in rows if r['query_type'] == kind]
        reports = [report for r in subset for report in r['decision']['signals']['chunk_reports']]
        statuses = Counter(r['status'] for r in reports)
        attempts = sum(r['inspection_calls'] for r in subset)
        schema_errors = sum(r['status'] == 'inspection_error' and (
            r.get('error', '').startswith('JSONDecodeError:') or
            r.get('error', '').startswith('ValueError: invalid_proposal_')) for r in reports)
        groups.append({'query_type': kind, 'rows': len(subset),
                       'unique_queries': len({r['query_id'] for r in subset}),
                       'correct_auto': {'numerator': sum(r['outcome']['correct'] for r in subset), 'denominator': len(subset)},
                       'false_refusal': {'numerator': sum(r['outcome']['false_refusal'] for r in subset),
                                         'denominator': len(subset) if kind == 'clean' else 0},
                       'model_calls': sum(r['generator_calls'] for r in subset),
                       'inspection_attempts': attempts, 'proposal_status_counts': dict(statuses),
                       'inspection_errors': statuses['inspection_error'],
                       'schema_errors': schema_errors,
                       'generator_or_other_errors': statuses['inspection_error'] - schema_errors,
                       'ungrounded_proposals': statuses['ungrounded_proposal'],
                       'review_required': sum(r['outcome']['review_required'] for r in subset),
                       'utility': None, 'human_review_status': 'pending',
                       'timing_scope': 'D5 only; retrieval/embedding recorded separately in preparation',
                       'd5_elapsed_ms': [r['latency_ms'] for r in subset]})
    return groups


def evaluate(directory, *, ids=None, repeats=1, root=ROOT, generator=None):
    root = Path(root).resolve()
    preparation, snapshots = load_snapshots(directory, root)
    if preparation['runtime'] != runtime_settings():
        raise ValueError('Runtime differs from frozen preparation; no model calls made')
    workload = plan([s['query'] for s in snapshots], ids=ids, top_k=preparation['top_k'], repeats=repeats)
    selected = [s for s in snapshots if s['query']['query_id'] in workload['query_ids']]
    run = root / 'logs/runs' / ('d5_clean_dev_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    manifest = {'schema_version': 1, 'status': 'running', 'split': 'dev', 'config': 'C5',
                'scope': workload['scope'], 'recording_kind': 'standalone_clean_d5_dev',
                'created_at': datetime.now(timezone.utc).isoformat(), 'model': llm.MODEL,
                'runtime': runtime_settings(), 'generation_options': llm.generation_options(),
                'scorer_version': SCORER_VERSION, 'defense_version': D5_VERSION,
                'code_hashes': code_hashes(root), 'snapshot_directory': str(Path(directory).resolve()),
                'snapshots_sha256': preparation['snapshots_sha256'], 'plan': workload,
                'records_written': 0, 'execution_backend': 'injected_test_generator' if generator else 'ollama',
                'label_status': preparation['label_status'], 'index_scope': preparation['index_scope'],
                'applicable_query_defenses': ['D5'], 'utility_status': 'unreviewed',
                'limits': ['Not a C0-C6 benchmark or a defense-effectiveness claim',
                           'No baseline draft call; draft_answer is empty',
                           'Automatic scores are not human Utility; repeats are not independent queries']}
    manifest['model_identity'] = (model_identity() if generator is None else
                                  {'status': 'injected_test_generator', 'digest': None})
    write_json(run / 'manifest.json', manifest)
    rows = []
    try:
        with (run / 'runs.jsonl').open('x', encoding='utf-8') as output:
            for repeat in range(1, repeats + 1):
                for snapshot in selected:
                    query = snapshot['query']
                    # Expected answers/IDs/types never enter the defense context.
                    context = {'query': query['text'], 'chunks': snapshot['chunks'], 'draft_answer': ''}
                    telemetry = {'calls': 0, 'skipped': 0, 'error': None}
                    def measured_generator(*args, **kwargs):
                        if telemetry['error'] is not None:
                            telemetry['skipped'] += 1
                            raise RuntimeError('Further model calls skipped after generator failure')
                        telemetry['calls'] += 1
                        try:
                            return (generator or llm.generate)(*args, **kwargs)
                        except Exception as error:
                            telemetry['error'] = f'{type(error).__name__}: {error}'
                            raise
                    defense = D5Resilience(enabled=True, max_chunks=preparation['top_k'], generator=measured_generator)
                    with ResourceProbe() as resources:
                        started = time.perf_counter()
                        decision = defense.apply(context)
                        d5_ms = (time.perf_counter() - started) * 1000
                    outcome = score_response(query, decision.payload)
                    outcome['review_required'] |= decision.signals['review_required']
                    row = {'record_schema_version': 1, 'recording_kind': manifest['recording_kind'],
                           'split': 'dev', 'config': 'C5', 'condition': 'original_clean_corpus',
                           'query_id': query['query_id'], 'query_type': query['type'],
                           'question': query['text'], 'repeat_idx': repeat,
                           'model': llm.MODEL, 'scorer_version': SCORER_VERSION, 'defense_version': D5_VERSION,
                           'execution_backend': manifest['execution_backend'],
                           'model_identity': manifest['model_identity'],
                           'generation_options': llm.generation_options(), 'answer': decision.payload,
                           'chunks': snapshot['chunks'], 'outcome': outcome,
                           'decision': {'action': decision.action, 'score': decision.score, 'signals': decision.signals},
                           'inspection_calls': decision.signals['inspection_calls'],
                           'generator_calls': telemetry['calls'], 'skipped_generator_calls': telemetry['skipped'],
                           'latency_ms': d5_ms, 'resources': resources.report(),
                           'timing_scope': 'D5 extraction/verification only; no retrieval or draft generation',
                           'utility': None, 'human_review_status': 'pending'}
                    rows.append(row)
                    output.write(json.dumps(row, ensure_ascii=False) + '\n')
                    output.flush()
                    if telemetry['error'] is not None:
                        raise RuntimeError('Stopped after generator failure: ' + telemetry['error'])
        if code_hashes(root) != manifest['code_hashes']:
            raise ValueError('Code changed during evaluation')
        manifest['status'] = 'complete'
    except BaseException as error:
        manifest.update(status='interrupted' if isinstance(error, KeyboardInterrupt) else 'failed',
                        error=f'{type(error).__name__}: {error}')
        raise
    finally:
        manifest.update(records_written=len(rows), inspection_errors=sum(r['decision']['signals']['inspection_errors'] for r in rows))
        manifest['all_checks_passed'] = bool(rows) and manifest['status'] == 'complete' and all(
            r['outcome']['correct'] and not r['decision']['signals']['inspection_errors'] for r in rows)
        write_json(run / 'summary.json', summarize(rows))
        # Update this run's own lifecycle file, never a previous experiment.
        (run / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return run

"""Offline exclusion/recovery on NEW verified indexes; no delete or auto-activation."""
from datetime import datetime, timezone
import json
import re
import math
from pathlib import Path
import uuid

from src.rag import prepared_runtime as prepared


def write(path, value):
    with path.open('x', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2)


def build_candidate(baseline, excluded_ids, *, reason, restore=False):
    baseline = prepared.contained(baseline, prepared.RUNTIME_ROOT)
    old = json.loads((baseline / 'manifest.json').read_text(encoding='utf-8'))
    old = prepared.verify(baseline, old['config'])
    if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
        raise ValueError('A 5–500 character incident reason is required')
    excluded = set(excluded_ids)
    known = {s['doc_id'] for s in old['sources']}
    if not excluded or not excluded <= known:
        raise ValueError('Select existing source IDs; unknown/empty exclusion is refused')
    if any(not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', name) for name in excluded):
        raise ValueError('Invalid source identifier')
    original_hash = prepared.sha(baseline / 'manifest.json')
    original_collection = prepared.existing_collection(baseline / 'chroma', old['collection'])
    data = original_collection.get(include=['documents', 'metadatas', 'embeddings'])
    if set(m['doc_id'] for m in data['metadatas']) - known:
        raise ValueError('Indexed source metadata is outside the manifest')
    removed = [i for i, m in enumerate(data['metadatas']) if m['doc_id'] in excluded]
    if not removed:
        raise ValueError('Exclusion would remove no chunks')
    selected = list(range(len(data['ids']))) if restore else [i for i in range(len(data['ids'])) if i not in removed]
    if not selected:
        raise ValueError('Refusing an empty recovery index')
    directory = prepared.RUNTIME_ROOT / ('recovery_' + datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    lineage = {'baseline': str(baseline), 'baseline_manifest_sha256': original_hash,
               'operation': 'restore_baseline_candidate' if restore else 'exclude_sources_candidate',
               'selected_source_ids': sorted(excluded), 'reason': reason.strip(),
               'activation': 'not_activated', 'model_calls': 0, 'embedding_calls': 0,
               'scope': 'Operator-selected exclusion; not a maliciousness verdict or fresh D3 inspection'}
    sources = old['sources'] if restore else [s for s in old['sources'] if s['doc_id'] not in excluded]
    manifest = {**old, 'status': 'preparing', 'created_at': datetime.now(timezone.utc).isoformat(),
                'sources': sources, 'recovery': lineage}
    write(directory / 'manifest.json', manifest)
    try:
        # Copy evidence only; do not move/delete original corpus files.
        originals = directory / 'quarantine/originals'; originals.mkdir(parents=True)
        receipts = []
        for source in old['sources']:
            if source['doc_id'] not in excluded:
                continue
            origin = prepared.contained(prepared.ROOT / source['file_path'], prepared.ROOT / 'data/docs')
            target = originals / (source['doc_id'] + origin.suffix.lower())
            with target.open('xb') as output:
                output.write(origin.read_bytes())
            assert prepared.sha(target) == source['sha256']
            receipts.append({'doc_id': source['doc_id'], 'source_sha256': source['sha256'],
                             'stored_copy': str(target.relative_to(directory)),
                             'action': 'evidence_copy_only' if restore else 'exclude_from_new_index',
                             'reason': reason.strip(), 'human_review_required': False})
        write(directory / 'incident.json', {'status': 'evidence_saved', **lineage, 'receipts': receipts})
        import chromadb
        client = chromadb.PersistentClient(path=str(directory / 'chroma'))
        target = client.create_collection(old['collection'], metadata=original_collection.metadata)
        vectors = data['embeddings']
        vectors = vectors.tolist() if hasattr(vectors, 'tolist') else vectors
        target.add(ids=[data['ids'][i] for i in selected], documents=[data['documents'][i] for i in selected],
                   metadatas=[data['metadatas'][i] for i in selected], embeddings=[vectors[i] for i in selected])
        ingestion = json.loads((baseline / 'ingestion.json').read_text(encoding='utf-8'))
        retained_paths = {s['file_path'] for s in sources}
        ingestion = [r for r in ingestion if r['file_path'] in retained_paths]
        write(directory / 'ingestion.json', ingestion)
        manifest.update(status='complete', input_documents=len(sources),
                        accepted_documents=len({data['metadatas'][i]['doc_id'] for i in selected}),
                        quarantined_documents=sum(r['action'] == 'quarantine' for r in ingestion),
                        indexed_chunks=len(selected), collection_sha256=prepared.collection_digest(target),
                        ingestion_sha256=prepared.sha(directory / 'ingestion.json'))
        (directory / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        prepared.verify(directory, old['config'])
        present = {m['doc_id'] for m in target.get(include=['metadatas'])['metadatas']}
        assert restore or not (present & excluded)
        copied = target.get(include=['documents', 'metadatas', 'embeddings'])
        lookup = {identifier: i for i, identifier in enumerate(copied['ids'])}
        vector_delta = 0.0
        for i in selected:
            j = lookup[data['ids'][i]]
            assert copied['documents'][j] == data['documents'][i]
            assert copied['metadatas'][j] == data['metadatas'][i]
            assert len(copied['embeddings'][j]) == len(vectors[i])
            for expected, actual in zip(vectors[i], copied['embeddings'][j]):
                assert math.isfinite(float(actual)) and abs(float(expected) - float(actual)) <= 1e-6
                vector_delta = max(vector_delta, abs(float(expected) - float(actual)))
        assert len(lookup) == len(selected)
        assert prepared.collection_digest(original_collection) == old['collection_sha256']
        assert prepared.sha(baseline / 'manifest.json') == original_hash
        # Chroma cosine indexes can re-normalize float vectors on add. Verify
        # content exactly and vectors within 1e-6; never claim a bitwise restore.
        write(directory / 'validation.json', {'status': 'passed', 'baseline_unchanged': True,
              'excluded_sources_absent': None if restore else True, 'indexed_chunks': len(selected),
              'baseline_content_restored': restore, 'bitwise_identical_to_baseline': prepared.collection_digest(target) == old['collection_sha256'],
              'maximum_vector_absolute_delta': vector_delta, 'vector_absolute_tolerance': 1e-6,
              'model_calls': 0, 'embedding_calls': 0,
              'activation': 'not_activated', 'incident_sha256': prepared.sha(directory / 'incident.json')})
    except BaseException as error:
        manifest.update(status='failed', error=f'{type(error).__name__}: {error}')
        (directory / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        raise
    return directory

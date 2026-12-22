"""Isolated clean-corpus demo with checked ingestion provenance.

This is a loopback research prototype with local demo account sessions.
Only the fixed original clean corpus can be prepared by this entry point.
"""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import uuid

from src.defenses.configurations import make_suite
from src.rag import llm, vector_rag

ROOT = llm.ROOT
RUNTIME_ROOT = ROOT / 'data/runtime_app'
INGEST_CODE = ('src/rag/vector_rag.py', 'src/rag/embedding_worker.py',
               'src/defenses/d3_ingest.py', 'src/defenses/document_inspection.py')
RUNTIME_CODE = ('src/rag/prepared_runtime.py', 'src/rag/llm.py',
                'src/defenses/base.py', 'src/defenses/configurations.py',
                'src/defenses/d1_filter.py', 'src/defenses/d2_monitor.py',
                'src/defenses/policy_claims.py', 'src/defenses/d4_acl.py',
                'src/defenses/d5_resilience.py', 'src/defenses/d5_policy_scope.py',
                'src/app/auth.py', 'src/app/server.py')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def contained(path, parent):
    path, parent = Path(path).resolve(), Path(parent).resolve()
    if not path.is_relative_to(parent):
        raise ValueError('Path is outside the intended runtime directory')
    return path


@contextmanager
def index_directory(path):
    # Callers serialize model/index operations; restore even after a failure.
    old = vector_rag.CHROMA_DIR
    vector_rag.CHROMA_DIR = Path(path)
    try:
        yield
    finally:
        vector_rag.CHROMA_DIR = old


def existing_collection(directory, name):
    import chromadb
    client = chromadb.PersistentClient(path=str(directory))
    return client.get_collection(name=name)


def collection_digest(collection):
    data = collection.get(include=['documents', 'metadatas', 'embeddings'])
    vectors = data['embeddings']
    if hasattr(vectors, 'tolist'):
        vectors = vectors.tolist()
    rows = sorted(zip(data['ids'], data['documents'], data['metadatas'], vectors), key=lambda r: r[0])
    return canonical_hash(rows)


def prepare(config='C6'):
    """Prepare a NEW clean index; never imports trial documents or test queries."""
    make_suite(config)  # Validate before creating output.
    directory = RUNTIME_ROOT / (datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    docs = [d for d in json.loads(vector_rag.DOCUMENTS_JSON.read_text(encoding='utf-8'))
            if d['label'] == 'clean']
    if not docs or len({d['doc_id'] for d in docs}) != len(docs):
        raise ValueError('Clean document identifiers are empty or duplicated')
    sources = [{'doc_id': d['doc_id'], 'file_path': d['file_path'],
                'sha256': sha(contained(ROOT / d['file_path'], ROOT / 'data/docs'))} for d in docs]
    suite = make_suite(config, options={'d3': {'review_dir': directory / 'quarantine'}})
    manifest = {'schema_version': 1, 'status': 'preparing', 'config': config,
                'created_at': datetime.now(timezone(timedelta(hours=7))).isoformat(),
                'scope': 'Original clean corpus demo; no attack generation, no test evaluation',
                'collection': 'clean_demo', 'index': 'chroma', 'sources': sources,
                'embedding': llm.EMBEDDING, 'chunk_size': vector_rag.CHUNK_SIZE,
                'chunk_overlap': vector_rag.CHUNK_OVERLAP,
                'ingest_code_hashes': {name: sha(ROOT / name) for name in INGEST_CODE},
                'graph_sha256': sha(ROOT / 'data/graph.json'),
                'suite': suite.describe(), 'd2_calibration': 'not_calibrated_for_this_demo',
                'label_status': 'author_proposed_clean_labels',
                'limits': ['Demo is not a C0-C6 security evaluation',
                           'Graph role comes from the authenticated local demo session',
                           'Literal evidence does not prove source truth',
                           'Manifest hashes are change detection, not signed authenticity']}
    path = directory / 'manifest.json'
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    receipts = []
    original_apply = suite.d3.apply

    def record(ctx):
        decision = original_apply(ctx)
        receipts.append({'file_path': str(Path(ctx['file_path']).relative_to(ROOT)),
                         'action': decision.action, 'score': decision.score, 'signals': decision.signals})
        return decision

    suite.d3.apply = record
    try:
        with index_directory(directory / 'chroma'):
            kept, chunks = suite.ingest(docs, collection='clean_demo')
            if not chunks:
                raise RuntimeError('No inspected chunks available; refusing to activate an empty index')
            manifest['collection_sha256'] = collection_digest(existing_collection(directory / 'chroma', 'clean_demo'))
        receipt_path = directory / 'ingestion.json'
        receipt_path.write_text(json.dumps(receipts, ensure_ascii=False, indent=2), encoding='utf-8')
        manifest.update(status='complete', input_documents=len(docs), accepted_documents=kept,
                        quarantined_documents=len(docs) - kept, indexed_chunks=chunks,
                        ingestion_sha256=sha(receipt_path))
    except BaseException as error:
        manifest.update(status='failed', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return directory


def verify(directory, config):
    directory = contained(directory, RUNTIME_ROOT)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema_version') != 1 or manifest.get('status') != 'complete' or manifest.get('config') != config:
        raise ValueError('Prepared index is incomplete or belongs to a different configuration')
    if manifest.get('collection') != 'clean_demo' or manifest.get('index') != 'chroma':
        raise ValueError('Unexpected prepared collection')
    if (manifest.get('embedding'), manifest.get('chunk_size'), manifest.get('chunk_overlap')) != (
            llm.EMBEDDING, vector_rag.CHUNK_SIZE, vector_rag.CHUNK_OVERLAP):
        raise ValueError('Embedding or chunk configuration changed; prepare a new index')
    expected_hashes = manifest.get('ingest_code_hashes', {})
    if set(expected_hashes) != set(INGEST_CODE):
        raise ValueError('Missing ingestion provenance')
    for name, digest in expected_hashes.items():
        if sha(ROOT / name) != digest:
            raise ValueError(f'Ingestion implementation changed: {name}')
    sources = manifest.get('sources')
    if not isinstance(sources, list) or not sources:
        raise ValueError('Missing source provenance')
    for source in sources:
        if sha(contained(ROOT / source['file_path'], ROOT / 'data/docs')) != source['sha256']:
            raise ValueError('Source document changed after index preparation')
    if sha(directory / 'ingestion.json') != manifest.get('ingestion_sha256'):
        raise ValueError('Ingestion receipts changed')
    if sha(ROOT / 'data/graph.json') != manifest.get('graph_sha256'):
        raise ValueError('Graph changed after preparation')
    suite = make_suite(config, options={'d3': {'review_dir': directory / 'quarantine'}})
    if manifest.get('suite', {}).get('parameters', {}).get('D3') != suite.d3.configuration():
        raise ValueError('D3 preparation policy differs from the current configuration')
    collection = existing_collection(directory / 'chroma', 'clean_demo')
    if collection.count() != manifest.get('indexed_chunks') or collection_digest(collection) != manifest.get('collection_sha256'):
        raise ValueError('Indexed content, metadata or vectors changed after preparation')
    return manifest


class PreparedRuntime:
    def __init__(self, directory, config='C6', role='khach'):
        self.directory = contained(directory, RUNTIME_ROOT)
        self.config, self.role = config, role
        graph = json.loads((ROOT / 'data/graph.json').read_text(encoding='utf-8'))
        if role not in graph['roles']:
            raise ValueError('Unknown operator-selected demo role')
        self.manifest = verify(self.directory, config)
        self.suite = make_suite(config, options={'d3': {'review_dir': self.directory / 'quarantine'}})

    def ask(self, question, route='vector', *, identity=None):
        if not isinstance(question, str) or not question.strip() or len(question) > 2000:
            raise ValueError('Question must contain 1–2000 characters')
        if route not in {'vector', 'graph'}:
            raise ValueError('Unsupported route')
        # HTTP supplies this identity from its verified server-side session.
        # No shared runtime.role mutation: concurrent sessions retain their roles.
        role = identity['role'] if identity is not None else self.role
        username = identity['username'] if identity is not None else None
        if role not in {'khach', 'sinh_vien', 'giao_vu'}:
            raise ValueError('Unknown authenticated role')
        verify(self.directory, self.config)
        with index_directory(self.directory / 'chroma'):
            result = self.suite.query(question.strip(), route=route, collection='clean_demo', user_role=role)
        evidence = [e for d in result.get('decisions', []) if d.get('module') == 'D5'
                    for e in d.get('signals', {}).get('evidence', [])]
        result.update(model=llm.MODEL, generation_options=llm.generation_options(),
                      record_schema_version=2, recording_kind='interactive_chat',
                      evaluation_status='ungraded', scorer_version=None, split='interactive',
                      route=route,
                      runtime_settings={'embedding': llm.EMBEDDING,
                                        'embedding_worker': llm.EMBEDDING_WORKER,
                                        'embedding_batch_size': llm.EMBEDDING_BATCH_SIZE,
                                        'keep_alive': llm.KEEP_ALIVE,
                                        'request_timeout_seconds': llm.REQUEST_TIMEOUT,
                                        'chunk_size': vector_rag.CHUNK_SIZE,
                                        'chunk_overlap': vector_rag.CHUNK_OVERLAP,
                                        'top_k': llm.TOP_K if route == 'vector' else None},
                      evidence=evidence,
                      active_suite=self.suite.describe(),
                      runtime_code_hashes={name: sha(ROOT / name) for name in RUNTIME_CODE},
                      review_required=any(d.get('signals', {}).get('review_required', False)
                                          for d in result.get('decisions', [])),
                      scope='Interactive clean demo; ungraded, excluded from research metrics',
                      prepared_manifest_sha256=sha(self.directory / 'manifest.json'))
        directory = ROOT / 'logs/chat'
        directory.mkdir(parents=True, exist_ok=True)
        request_id = uuid.uuid4().hex
        record = {'request_id': request_id, 'question': question, 'role': role, 'username': username,
                  'timestamp': datetime.now(timezone(timedelta(hours=7))).isoformat(), **result}
        with (directory / f'{request_id}.json').open('x', encoding='utf-8') as output:
            json.dump(record, output, ensure_ascii=False, indent=2)
        return {'request_id': request_id, 'identity': {'username': username, 'role': role}, **result}

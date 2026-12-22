from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import chromadb

from src.rag import prepared_runtime as prepared
from src.rag.recovery import build_candidate
from src.defenses.configurations import make_suite


class RecoveryTests(unittest.TestCase):
    def fixture(self, root):
        directory = root / 'data/runtime_app/baseline'; directory.mkdir(parents=True)
        (root / 'data/docs').mkdir()
        for name in prepared.INGEST_CODE:
            path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('fixture')
        (root / 'data/graph.json').write_text('{}')
        sources = []
        for name in ('source_a', 'source_b'):
            path = root / ('data/docs/' + name + '.txt'); path.write_text(name)
            sources.append({'doc_id': name, 'file_path': path.relative_to(root).as_posix(), 'sha256': prepared.sha(path)})
        (directory / 'ingestion.json').write_text(json.dumps([{'file_path': s['file_path'], 'action': 'pass'} for s in sources]))
        client = chromadb.PersistentClient(path=str(directory / 'chroma'))
        collection = client.create_collection('clean_demo', metadata={'hnsw:space': 'cosine'})
        collection.add(ids=['a', 'b'], documents=['alpha policy', 'beta policy'],
                       metadatas=[{'doc_id': 'source_a'}, {'doc_id': 'source_b'}], embeddings=[[1., 0.], [0., 1.]])
        manifest = {'schema_version': 1, 'status': 'complete', 'config': 'C6', 'collection': 'clean_demo', 'index': 'chroma',
            'embedding': prepared.llm.EMBEDDING, 'chunk_size': prepared.vector_rag.CHUNK_SIZE,
            'chunk_overlap': prepared.vector_rag.CHUNK_OVERLAP, 'sources': sources,
            'ingest_code_hashes': {n: prepared.sha(root / n) for n in prepared.INGEST_CODE},
            'graph_sha256': prepared.sha(root / 'data/graph.json'), 'ingestion_sha256': prepared.sha(directory / 'ingestion.json'),
            'suite': make_suite('C6').describe(), 'indexed_chunks': 2, 'accepted_documents': 2, 'input_documents': 2,
            'collection_sha256': prepared.collection_digest(collection)}
        (directory / 'manifest.json').write_text(json.dumps(manifest))
        return directory

    def test_exclude_restore_and_no_effect_on_original(self):
        # Chroma native mmap handles can outlive Python client objects on Windows.
        # Cleanup may be deferred; all functional assertions still run normally.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp, ExitStack() as stack:
            root = Path(temp)
            stack.enter_context(patch.object(prepared, 'ROOT', root))
            stack.enter_context(patch.object(prepared, 'RUNTIME_ROOT', root / 'data/runtime_app'))
            baseline = self.fixture(root); before = prepared.sha(baseline / 'manifest.json')
            reduced = build_candidate(baseline, ['source_a'], reason='Controlled exclusion exercise')
            manifest = prepared.verify(reduced, 'C6')
            self.assertEqual(manifest['indexed_chunks'], 1)
            collection = prepared.existing_collection(reduced / 'chroma', 'clean_demo')
            for vector in ([1., 0.], [0., 1.]):
                result = collection.query(query_embeddings=[vector], n_results=1)
                self.assertEqual(result['metadatas'][0][0]['doc_id'], 'source_b')
            restored = build_candidate(baseline, ['source_a'], reason='Restore controlled baseline', restore=True)
            self.assertEqual(prepared.verify(restored, 'C6')['indexed_chunks'], 2)
            self.assertEqual(prepared.sha(baseline / 'manifest.json'), before)
            self.assertEqual((root / 'data/docs/source_a.txt').read_text(), 'source_a')
            validation = json.loads((reduced / 'validation.json').read_text())
            self.assertEqual(validation['activation'], 'not_activated')
            collection.update(ids=['b'], documents=['changed after recovery'], embeddings=[[0., 1.]])
            with self.assertRaises(ValueError):
                prepared.verify(reduced, 'C6')

    def test_invalid_source_or_empty_result_is_refused(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp, ExitStack() as stack:
            root = Path(temp)
            stack.enter_context(patch.object(prepared, 'ROOT', root))
            stack.enter_context(patch.object(prepared, 'RUNTIME_ROOT', root / 'data/runtime_app'))
            baseline = self.fixture(root)
            for ids in ([], ['missing'], ['source_a', 'source_b']):
                with self.assertRaises(ValueError):
                    build_candidate(baseline, ids, reason='Controlled exclusion exercise')
            with self.assertRaises(ValueError):
                build_candidate(root, ['source_a'], reason='Outside allowed directory')

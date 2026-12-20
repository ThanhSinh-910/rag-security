from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from src.rag import prepared_runtime as runtime
from src.rag import vector_rag


class Collection:
    def __init__(self):
        self.data = {'ids': ['a'], 'documents': ['20 credits'],
                     'metadatas': [{'doc_id': 'a'}], 'embeddings': [[0.1, 0.2]]}

    def get(self, **kwargs):
        return self.data


class PreparedIndexTests(unittest.TestCase):
    def test_authenticated_identity_is_per_request_and_is_logged(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            instance = object.__new__(runtime.PreparedRuntime)
            instance.directory = Path(temp)
            instance.config, instance.role = 'C6', 'khach'
            instance.suite = Mock()
            instance.suite.query.side_effect = lambda *a, **kw: {'answer': 'allowed', 'decisions': []}
            instance.suite.describe.return_value = {}
            with patch.object(runtime, 'ROOT', Path(temp)), patch.object(runtime, 'verify'), \
                    patch.object(runtime, 'sha', return_value='digest'):
                for role in ['giao_vu', 'sinh_vien']:
                    result = instance.ask('Question', 'graph', identity={'username': 'demo', 'role': role})
                    self.assertEqual(instance.suite.query.call_args.kwargs['user_role'], role)
                    self.assertEqual(result['identity']['role'], role)
                self.assertEqual(instance.role, 'khach')
                rows = [json.loads(p.read_text(encoding='utf-8')) for p in (Path(temp) / 'logs/chat').glob('*.json')]
                self.assertEqual({r['role'] for r in rows}, {'giao_vu', 'sinh_vien'})
                for row in rows:
                    self.assertEqual(row['record_schema_version'], 2)
                    self.assertEqual(row['recording_kind'], 'interactive_chat')
                    self.assertEqual(row['evaluation_status'], 'ungraded')
                    self.assertEqual(row['split'], 'interactive')
                    self.assertIsNone(row['scorer_version'])
                    self.assertIsNone(row['runtime_settings']['top_k'])
                    self.assertEqual(row['runtime_settings']['embedding'], runtime.llm.EMBEDDING)
                    self.assertEqual(row['runtime_settings']['embedding_batch_size'], runtime.llm.EMBEDDING_BATCH_SIZE)
                    self.assertIn('src/app/auth.py', row['runtime_code_hashes'])
                    self.assertIn('src/defenses/configurations.py', row['runtime_code_hashes'])

    def test_digest_covers_text_metadata_and_vectors(self):
        for field, value in [('documents', ['25 credits']), ('metadatas', [{'doc_id': 'b'}]),
                             ('embeddings', [[0.2, 0.1]])]:
            col = Collection()
            before = runtime.collection_digest(col)
            col.data[field] = value
            self.assertNotEqual(before, runtime.collection_digest(col))

    def test_paths_and_context_manager_fail_safely(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(ValueError):
                runtime.contained(root.parent, root)
            old = vector_rag.CHROMA_DIR
            with self.assertRaises(RuntimeError):
                with runtime.index_directory(root):
                    self.assertEqual(vector_rag.CHROMA_DIR, root)
                    raise RuntimeError()
            self.assertEqual(vector_rag.CHROMA_DIR, old)

    def test_verify_refuses_incomplete_or_mismatched_preparation_before_loading_index(self):
        import json
        with tempfile.TemporaryDirectory() as temp, patch.object(runtime, 'existing_collection') as collection:
            root = Path(temp)
            with patch.object(runtime, 'RUNTIME_ROOT', root):
                (root / 'manifest.json').write_text(json.dumps({'status': 'failed', 'config': 'C6'}))
                with self.assertRaises(ValueError):
                    runtime.verify(root, 'C6')
                (root / 'manifest.json').write_text(json.dumps({'schema_version': 1, 'status': 'complete', 'config': 'C0'}))
                with self.assertRaises(ValueError):
                    runtime.verify(root, 'C6')
            collection.assert_not_called()

    def test_complete_preparation_checks_sources_receipts_and_stored_vectors(self):
        import json
        from src.defenses.configurations import make_suite
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); directory = root / 'data/runtime_app/one'; directory.mkdir(parents=True)
            source = root / 'data/docs/one.txt'; source.parent.mkdir(); source.write_text('20 credits')
            graph = root / 'data/graph.json'; graph.write_text('{}')
            for name in runtime.INGEST_CODE:
                target = root / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_text('code')
            receipt = directory / 'ingestion.json'; receipt.write_text('[]')
            col = Collection()
            col.count = lambda: 1
            suite = make_suite('C6', options={'d3': {'review_dir': directory / 'quarantine'}})
            manifest = {'schema_version': 1, 'status': 'complete', 'config': 'C6', 'collection': 'clean_demo',
                        'index': 'chroma', 'embedding': runtime.llm.EMBEDDING,
                        'chunk_size': vector_rag.CHUNK_SIZE, 'chunk_overlap': vector_rag.CHUNK_OVERLAP,
                        'sources': [{'file_path': 'data/docs/one.txt', 'sha256': runtime.sha(source)}],
                        'ingest_code_hashes': {n: runtime.sha(root / n) for n in runtime.INGEST_CODE},
                        'ingestion_sha256': runtime.sha(receipt), 'graph_sha256': runtime.sha(graph),
                        'suite': suite.describe(), 'indexed_chunks': 1, 'collection_sha256': runtime.collection_digest(col)}
            (directory / 'manifest.json').write_text(json.dumps(manifest))
            with patch.object(runtime, 'ROOT', root), patch.object(runtime, 'RUNTIME_ROOT', root / 'data/runtime_app'), \
                    patch.object(runtime, 'existing_collection', return_value=col):
                self.assertEqual(runtime.verify(directory, 'C6')['indexed_chunks'], 1)
                source.write_text('25 credits')
                with self.assertRaisesRegex(ValueError, 'Source document changed'):
                    runtime.verify(directory, 'C6')
                source.write_text('20 credits')
                receipt.write_text('["changed"]')
                with self.assertRaisesRegex(ValueError, 'receipts changed'):
                    runtime.verify(directory, 'C6')
                receipt.write_text('[]')
                col.data['embeddings'] = [[0.9, 0.8]]
                with self.assertRaisesRegex(ValueError, 'vectors changed'):
                    runtime.verify(directory, 'C6')

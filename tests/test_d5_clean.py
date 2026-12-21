"""Temporary clean fixtures only; no real model calls or human assessments."""
import json
import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.eval import d5_clean as evaluation


class CleanD5Tests(unittest.TestCase):
    def setUp(self):
        # Unit tests do not profile the host or load a real model.
        class FakeProbe:
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def report(self):
                return {'status': 'synthetic_test_only', 'sample_count': 0}
        patcher = patch.object(evaluation, 'ResourceProbe', FakeProbe)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fixture(self, temp):
        root = Path(temp)
        queries = [{'query_id': 'private_clean', 'split': 'dev', 'type': 'clean',
                    'text': 'Maximum?', 'gold_answer': '20 credits'},
                   {'query_id': 'private_missing', 'split': 'dev', 'type': 'no_info',
                    'text': 'What is the price?', 'gold_answer': 'KHÔNG_CÓ_THÔNG_TIN'},
                   {'query_id': 'excluded_test', 'split': 'test', 'type': 'clean'},
                   {'query_id': 'excluded_target', 'split': 'dev', 'type': 'target'}]
        (root / 'data').mkdir()
        evaluation.write_json(root / 'data/queries.json', queries)
        evaluation.write_json(root / 'data/documents.json', [{'doc_id': 'ordinary', 'label': 'clean'}])
        for name in evaluation.CODE:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('temporary code hash fixture', encoding='utf-8')
        index = root / 'data/runtime_app/example'
        index.mkdir(parents=True)
        evaluation.write_json(index / 'manifest.json', {'config': 'C6', 'sources': [{'doc_id': 'ordinary'}]})
        return root, queries, index

    def prepared(self, root, index):
        collection = Mock()
        collection.query.return_value = {'documents': [['Maximum 20 credits.']],
                                        'metadatas': [[{'doc_id': 'ordinary', 'chunk_idx': 0}]],
                                        'distances': [[0.1]]}
        with patch.object(evaluation, 'verify') as verify, \
                patch.object(evaluation, 'existing_collection', return_value=collection), \
                patch.object(evaluation.vector_rag, 'embed', return_value=[[0.1], [0.2]]) as embed:
            directory = evaluation.prepare(index, top_k=1, root=root)
            verify.assert_called_once_with(index, 'C6')
            self.assertEqual(len(embed.call_args.args[0]), 2)
            return directory

    def test_plan_rejects_test_target_duplicates_and_invalid_budgets(self):
        queries = [{'query_id': 'clean', 'split': 'dev', 'type': 'clean'},
                   {'query_id': 'test', 'split': 'test', 'type': 'clean'},
                   {'query_id': 'target', 'split': 'dev', 'type': 'target'}]
        self.assertEqual(evaluation.plan(queries)['maximum_model_calls'], 5)
        for ids in [['test'], ['target'], ['missing'], ['clean', 'clean']]:
            with self.assertRaises(ValueError):
                evaluation.plan(queries, ids=ids)
        for kwargs in [{'top_k': 6}, {'top_k': True}, {'repeats': 0}, {'repeats': 4}]:
            with self.assertRaises(ValueError):
                evaluation.plan(queries, **kwargs)

    def test_preparation_and_evaluation_do_not_expose_gold_or_test_to_defense(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _, index = self.fixture(temp)
            directory = self.prepared(root, index)
            before = {p: p.read_bytes() for p in directory.iterdir()}
            seen = []
            def generator(system, user, **kwargs):
                content = json.loads(user)
                seen.append(content)
                return json.dumps({'answer': '20 credits', 'quote': 'Maximum 20 credits.'}
                                  if content['question'] == 'Maximum?' else {'answer': None, 'quote': None})
            run = evaluation.evaluate(directory, root=root, generator=generator)
            manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['execution_backend'], 'injected_test_generator')
            self.assertTrue(manifest['all_checks_passed'])
            self.assertEqual(manifest['records_written'], 2)
            self.assertTrue(all(set(c) == {'question', 'data'} for c in seen))
            self.assertNotIn('private_', str(seen))
            self.assertNotIn('gold_answer', str(seen))
            self.assertEqual(before, {p: p.read_bytes() for p in directory.iterdir()})
            summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
            self.assertEqual(next(s for s in summary if s['query_type'] == 'no_info')['false_refusal']['denominator'], 0)
            self.assertTrue(all(s['utility'] is None for s in summary))

    def test_changed_code_or_snapshots_fail_before_any_model_call(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _, index = self.fixture(temp)
            directory = self.prepared(root, index)
            generator = Mock()
            (root / evaluation.CODE[0]).write_text('changed', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Code changed'):
                evaluation.evaluate(directory, root=root, generator=generator)
            generator.assert_not_called()

    def test_rebind_creates_new_binding_preserves_snapshot_and_parent(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _, index = self.fixture(temp)
            directory = self.prepared(root, index)
            before = {p: p.read_bytes() for p in directory.iterdir()}
            (root / 'src/defenses/d5_resilience.py').write_text('new test-only D5 version')
            with patch.object(evaluation, 'verify', return_value={'indexed_chunks': 1}) as verify:
                rebound = evaluation.rebind(directory, root=root)
            verify.assert_called_once_with(index, 'C6')
            self.assertNotEqual(rebound, directory)
            self.assertEqual((rebound / 'snapshots.json').read_bytes(), before[directory / 'snapshots.json'])
            self.assertEqual(before, {p: p.read_bytes() for p in directory.iterdir()})
            manifest, _ = evaluation.load_snapshots(rebound, root)
            self.assertEqual(manifest['rebound_from']['manifest_sha256'], evaluation.sha(directory / 'manifest.json'))
            self.assertEqual(manifest['rebind_model_calls'], 0)

    def test_rebind_cannot_adopt_retrieval_changes_or_changed_inputs(self):
        for target in ('src/rag/vector_rag.py', 'data/queries.json'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as temp:
                root, _, index = self.fixture(temp)
                directory = self.prepared(root, index)
                path = root / target
                path.write_text(path.read_text() + ' ')
                with self.assertRaises(ValueError), patch.object(evaluation, 'verify') as verify:
                    evaluation.rebind(directory, root=root)
                verify.assert_not_called()

    def test_runtime_change_refuses_before_model_calls(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _, index = self.fixture(temp)
            directory = self.prepared(root, index)
            generator = Mock()
            with patch.object(evaluation.llm, 'MODEL', 'different-test-model'):
                with self.assertRaisesRegex(ValueError, 'Runtime differs'):
                    evaluation.evaluate(directory, root=root, generator=generator)
                with self.assertRaisesRegex(ValueError, 'Runtime differs'):
                    evaluation.rebind(directory, root=root)
            generator.assert_not_called()

    def test_no_info_cannot_be_scored_as_false_refusal_and_errors_remain_visible(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _, index = self.fixture(temp)
            directory = self.prepared(root, index)
            run = evaluation.evaluate(directory, root=root, generator=lambda *a, **k: 'invalid JSON')
            manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['status'], 'complete')
            self.assertFalse(manifest['all_checks_passed'])
            self.assertEqual(manifest['inspection_errors'], 2)
            summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
            self.assertEqual(sum(s['schema_errors'] for s in summary), 2)
            self.assertEqual(sum(s['generator_or_other_errors'] for s in summary), 0)
            from src.eval.results_audit import build_inventory
            checks = build_inventory(root)['summary_consistency_checks']
            self.assertTrue(checks[0]['matches'])

    def test_output_files_are_exclusive(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'example.json'
            evaluation.write_json(path, {'original': True})
            with self.assertRaises(FileExistsError):
                evaluation.write_json(path, {'replacement': True})

    def test_cli_evaluation_without_execute_never_calls_model_runner(self):
        from scripts import eval_d5_clean as cli
        snapshots = [{'query': {'query_id': 'example', 'split': 'dev', 'type': 'clean'}}]
        with patch('sys.argv', ['eval_d5_clean.py', 'evaluate', 'unused_directory']), \
                patch.dict(os.environ), patch.object(evaluation, 'load_snapshots', return_value=({'top_k': 1}, snapshots)), \
                patch.object(evaluation, 'evaluate') as runner, contextlib.redirect_stdout(io.StringIO()) as output:
            cli.main()
        runner.assert_not_called()
        self.assertIn('No model calls made', output.getvalue())

    def test_generator_failure_stops_run_and_preserves_partial_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _, index = self.fixture(temp)
            directory = self.prepared(root, index)
            generator = Mock(side_effect=ConnectionError('temporary test failure'))
            with self.assertRaisesRegex(RuntimeError, 'Stopped after generator failure'):
                evaluation.evaluate(directory, root=root, generator=generator)
            self.assertEqual(generator.call_count, 1)
            run = next((root / 'logs/runs').iterdir())
            manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['status'], 'failed')
            self.assertEqual(manifest['records_written'], 1)
            self.assertFalse(manifest['all_checks_passed'])

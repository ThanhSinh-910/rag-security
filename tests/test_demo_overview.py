"""Read-only demo metadata: no model execution, expected answers or invented scores."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from src.app.demo import overview, d3_archive, D3_RUN, D2_RUN
from src.defenses.d5_resilience import D5_VERSION


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8')


class DemoOverviewTests(unittest.TestCase):
    def fixture(self, root):
        save(root / 'data/queries.json', [
            {'query_id': 'public', 'text': 'Neutral question?', 'split': 'dev', 'type': 'clean', 'gold_answer': 'SECRET_GOLD'},
            {'query_id': 'private', 'text': 'Who advises group X?', 'split': 'dev', 'type': 'access_legit', 'user_role': 'sinh_vien', 'gold_answer': 'SECRET_NAME'},
            {'query_id': 'excluded', 'text': 'SECRET_TEST', 'split': 'test', 'type': 'clean'}])
        directory = root / D3_RUN
        save(directory / 'manifest.json', {'status': 'complete', 'split': 'dev', 'label_status': 'synthetic_test_fixture'})
        for name in ('C0', 'C3_full'):
            rows = [{'config': name, 'split': 'dev', 'doc_id': 'a', 'format': 'txt', 'label': 'clean',
                     'detected': False, 'flagged': False, 'inspection_error': False},
                    {'config': name, 'split': 'dev', 'doc_id': 'b', 'format': 'txt', 'label': 'hidden_A3',
                     'detected': name == 'C3_full', 'flagged': name == 'C3_full', 'inspection_error': False}]
            (directory / (name + '.jsonl')).write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
        original = directory / 'quarantine/originals/example.txt'
        original.parent.mkdir(parents=True)
        original.write_text('benign receipt fixture')
        save(directory / 'quarantine/one.json', {'action': 'quarantine', 'source_path': str(root / 'data/docs/source.txt'),
                                                'source_sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
                                                'stored_original': str(original), 'status': 'pending_human_review'})
        return directory, original

    def test_examples_exclude_test_gold_and_graph_without_d4(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            for config, count in [('C6', 2), ('C0', 1)]:
                data = overview(SimpleNamespace(config=config), root=root)
                self.assertEqual(len(data['examples']), count)
                self.assertNotIn('SECRET', json.dumps(data))
                self.assertEqual(data['active_suite']['parameters']['D5']['version'], D5_VERSION)
                self.assertEqual(data['d2']['runtime_threshold'], .55)

    def test_archive_counts_recomputed_and_receipt_hash_is_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); _, original = self.fixture(root)
            data = d3_archive(root)
            self.assertEqual([r['detected'] for r in data['variants']], [0, 1])
            self.assertTrue(data['receipts'][0]['stored_copy_hash_matches'])
            original.write_text('changed fixture')
            self.assertFalse(d3_archive(root)['receipts'][0]['stored_copy_hash_matches'])

    def test_mismatched_pair_or_missing_archive_is_not_a_zero_result(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); directory, _ = self.fixture(root)
            path = directory / 'C3_full.jsonl'
            path.write_text(path.read_text().replace('"doc_id": "b"', '"doc_id": "c"'))
            data = overview(SimpleNamespace(config='C6'), root=root)
            self.assertEqual(data['d3']['status'], 'unavailable')
            self.assertNotIn('variants', data['d3'])

    def test_calibration_candidate_never_replaces_runtime_and_tamper_is_visible(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            calibration = root / D2_RUN / 'calibration.json'
            save(calibration, {'chosen_threshold': .4})
            save(root / D2_RUN / 'manifest.json', {'status': 'complete', 'chosen_threshold': .4,
                 'artifact_hashes': {'calibration.json': hashlib.sha256(calibration.read_bytes()).hexdigest()}})
            data = overview(SimpleNamespace(config='C6'), root=root)
            self.assertEqual(data['d2']['candidate_threshold'], .4)
            self.assertEqual(data['d2']['runtime_threshold'], .55)
            calibration.write_text('{"chosen_threshold": 0.1}')
            data = overview(SimpleNamespace(config='C6'), root=root)
            self.assertEqual(data['d2']['candidate_status'], 'unavailable')

    def test_receipt_cannot_read_a_stored_file_outside_quarantine(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); directory, _ = self.fixture(root)
            outside = root / 'outside.txt'; outside.write_text('not a quarantined copy')
            path = directory / 'quarantine/one.json'
            data = json.loads(path.read_text()); data['stored_original'] = str(outside)
            save(path, data)
            self.assertFalse(d3_archive(root)['receipts'][0]['stored_copy_hash_matches'])

"""All names/attestations here are temporary synthetic test fixtures only."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.defenses.base import Decision
from src.eval import d2_clean as calibration
from src.eval import d3_review


class CleanD2CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        source = self.root / 'data/docs/example.txt'
        source.parent.mkdir(parents=True)
        source.write_text('Maximum 20 credits.', encoding='utf-8')
        self.doc = {'doc_id': 'source', 'file_path': 'data/docs/example.txt', 'format': 'txt',
                    'source': 'nguoi_dong_gop_moi', 'added_at': '2026-12-06', 'label': 'clean', 'split': 'dev'}
        (self.root / 'data/documents.json').write_text(json.dumps([self.doc]), encoding='utf-8')
        self.snapshot_directory = self.root / 'snapshot'
        self.snapshot_directory.mkdir()
        (self.snapshot_directory / 'snapshots.json').write_text('synthetic snapshot hash fixture', encoding='utf-8')
        (self.snapshot_directory / 'manifest.json').write_text('{}', encoding='utf-8')
        self.snapshots = [{'query': {'query_id': 'private_query', 'type': 'clean', 'split': 'dev',
                                    'text': 'Maximum?', 'gold_answer': 'PRIVATE_GOLD'},
                           'chunks': [{'doc_id': 'source', 'chunk_idx': 0, 'rank': 1, 'score': 0.9,
                                       'text': 'Maximum 20 credits.'}]}]
        patcher = patch.object(calibration, 'load_snapshots', side_effect=lambda *a, **k: ({'top_k': 1}, self.snapshots))
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in calibration.CODE:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('synthetic source hash fixture', encoding='utf-8')

    def packet(self, *, locked=False, label='clean'):
        packet = calibration.prepare_review(self.snapshot_directory, root=self.root)
        if locked:
            with (packet / 'reviewer_packet/worksheet.csv').open('w', encoding='utf-8-sig', newline='') as target:
                writer = csv.DictWriter(target, fieldnames=d3_review.FIELDS)
                writer.writeheader()
                writer.writerow({'item_id': 'item_001', 'label': label,
                                 'display_extraction_difference': 'no' if label == 'clean' else 'yes',
                                 'reviewer': 'TEMPORARY_TEST_ONLY', 'viewer': 'synthetic_fixture',
                                 'reviewed_at': '2026-01-01T00:00:00+00:00', 'reviewed_manually': 'yes',
                                 'independent_of_author': 'yes', 'notes': 'Synthetic fixture; no real human review'})
            d3_review.lock_packet(packet, root=self.root)
        return packet

    def test_no_review_or_blank_review_cannot_select_threshold(self):
        for packets in [[], [self.packet()]]:
            with patch.object(calibration.D2Monitor, 'apply') as apply:
                with self.assertRaisesRegex(ValueError, 'manual source-review locks'):
                    calibration.calibrate(self.snapshot_directory, root=self.root, packets=packets)
                apply.assert_not_called()
            self.assertFalse((self.root / 'logs/runs').exists())

    def test_targeted_review_supports_text_without_changing_default_d3_scope(self):
        self.assertEqual(d3_review.eligible([self.doc]), [])
        packet = self.packet()
        public = packet / 'reviewer_packet'
        self.assertEqual((public / 'item_001/source.txt').read_text(encoding='utf-8'), 'Maximum 20 credits.')
        self.assertNotIn('PRIVATE_GOLD', (public / 'README.md').read_text(encoding='utf-8'))
        report = calibration.plan(self.snapshot_directory, packets=[packet], root=self.root)
        self.assertFalse(report['review_gate']['ready'])
        self.assertEqual(report['model_calls'], 0)
        self.assertEqual(report['unique_source_documents'], 1)

    def test_locked_clean_calibration_uses_actual_gate_without_labels_or_gold(self):
        packet = self.packet(locked=True)
        calls = []
        actual = calibration.D2Monitor.apply
        def observe(instance, ctx):
            calls.append(ctx)
            return actual(instance, ctx)
        with patch.object(calibration.D2Monitor, 'apply', new=observe):
            out = calibration.calibrate(self.snapshot_directory, packets=[packet], root=self.root)
        result = json.loads((out / 'calibration.json').read_text(encoding='utf-8'))
        self.assertEqual(result['chosen_threshold'], 0.4)
        manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['model_calls'], 0)
        self.assertFalse(manifest['runtime_updated'])
        self.assertEqual(manifest['label_status'], 'locked_self_reported_manual_review')
        self.assertTrue(all(r['false_positive_chunk_exposures'] == 0 for r in result['grid']))
        self.assertTrue(all(set(c) == {'query', 'chunks'} for c in calls))
        self.assertTrue(all(set(c['chunks'][0]['meta']) == {'source', 'added_at'} for c in calls))
        self.assertNotIn('PRIVATE_GOLD', str(calls))
        self.assertNotIn('private_query', str(calls))
        self.assertNotIn('label', str(calls))

    def test_infeasible_budget_never_falls_back_to_a_threshold(self):
        packet = self.packet(locked=True)
        with patch.object(calibration.D2Monitor, 'apply', return_value=Decision(
                action='quarantine', score=1.0, signals={}, payload=[])):
            out = calibration.calibrate(self.snapshot_directory, packets=[packet], root=self.root)
        result = json.loads((out / 'calibration.json').read_text(encoding='utf-8'))
        self.assertEqual(result['status'], 'infeasible')
        self.assertIsNone(result['chosen_threshold'])

    def test_conflicting_or_changed_reviews_prevent_calibration(self):
        first = self.packet(locked=True)
        second = self.packet(locked=True, label='hidden_A3')
        gate = calibration.plan(self.snapshot_directory, packets=[first, second], root=self.root)['review_gate']
        self.assertFalse(gate['ready'])
        self.assertTrue(any('Conflicting' in error for error in gate['errors']))
        (self.root / self.doc['file_path']).write_text('changed', encoding='utf-8')
        self.assertFalse(calibration.plan(self.snapshot_directory, packets=[first], root=self.root)['review_gate']['ready'])

    def test_test_queries_and_invalid_grid_are_rejected(self):
        packet = self.packet(locked=True)
        for grid in [(), (0.6, 0.4), (float('nan'),), (True,)]:
            with self.assertRaises(ValueError):
                calibration.calibrate(self.snapshot_directory, packets=[packet], root=self.root, grid=grid)
        self.snapshots[0]['query']['split'] = 'test'
        with self.assertRaisesRegex(ValueError, 'clean DEV'):
            calibration.plan(self.snapshot_directory, root=self.root)

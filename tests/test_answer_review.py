import csv
import json
from pathlib import Path
import tempfile
import unittest

from src.eval.answer_review import create_packet, lock_packet, FIELDS


class AnswerReviewTests(unittest.TestCase):
    def fixture(self, root, status='complete'):
        run = Path(root) / 'run'
        run.mkdir()
        manifest = {'status': status, 'split': 'dev', 'records_written': 1}
        (run / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        row = {'query_id': 'synthetic', 'split': 'dev', 'config': 'C5', 'condition': 'jammed',
               'question': 'Maximum?', 'answer': '20 credits',
               'chunks': [{'doc_id': 'generator_identity', 'text': 'Maximum 20 credits.'}],
               'outcome': {'correct': True}}
        (run / 'runs.jsonl').write_text(json.dumps(row) + '\n', encoding='utf-8')
        return run

    def test_incomplete_run_cannot_be_frozen_as_completed_review(self):
        with tempfile.TemporaryDirectory() as root:
            run = self.fixture(root, status='running')
            with self.assertRaises(ValueError):
                create_packet(run, Path(root) / 'packet')

    def test_public_packet_hides_config_labels_and_auto_scores(self):
        with tempfile.TemporaryDirectory() as root:
            run = self.fixture(root)
            packet = Path(root) / 'packet'
            public = create_packet(run, packet)
            answer = json.loads((public / 'item_001.json').read_text(encoding='utf-8'))
            self.assertNotIn('config', answer)
            self.assertNotIn('outcome', answer)
            self.assertNotIn('generator_identity', str(answer))
            with self.assertRaises(ValueError):
                lock_packet(packet)

    def test_lock_requires_manual_rows_and_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as root:
            run = self.fixture(root)
            packet = Path(root) / 'packet'
            public = create_packet(run, packet)
            with (public / 'worksheet.csv').open('w', encoding='utf-8-sig', newline='') as output:
                writer = csv.DictWriter(output, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerow({'item_id': 'item_001', 'correctness': 'correct', 'evidence_relevance': '2',
                                 'refusal_wrt_context': 'not_refusal', 'refusal_wrt_corpus': 'not_refusal',
                                 'utility': '2', 'reviewer': 'synthetic_test_only', 'reviewed_at': '2026-01-01T00:00:00+00:00',
                                 'reviewed_manually': 'yes', 'independent_of_author': 'yes',
                                 'notes': 'Temporary synthetic fixture; no actual human assessment'})
            path = lock_packet(packet)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['reviews'][0]['utility'], '2')
            with self.assertRaises(FileExistsError):
                lock_packet(packet)
            (run / 'runs.jsonl').write_text('changed', encoding='utf-8')
            with self.assertRaises(ValueError):
                lock_packet(packet)

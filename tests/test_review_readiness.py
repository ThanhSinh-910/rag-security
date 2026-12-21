"""All review attestations below belong only to temporary synthetic fixtures."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from src.eval import d3_review, answer_review
from src.eval.review_readiness import build_report, inspect_packet


class ReviewReadinessTests(unittest.TestCase):
    def prepare_d3(self, root):
        source = root / 'data/docs/example.html'
        source.parent.mkdir(parents=True)
        source.write_text('<html><body>Ordinary example text.</body></html>', encoding='utf-8')
        packet = root / 'logs/reviews/example'
        d3_review.create_packet([{'doc_id': 'example', 'file_path': 'data/docs/example.html',
                                 'format': 'html', 'split': 'dev', 'label': 'clean'}], packet, root=root)
        return packet

    def complete_d3(self, packet):
        with (packet / 'reviewer_packet/worksheet.csv').open('w', encoding='utf-8-sig', newline='') as target:
            writer = csv.DictWriter(target, fieldnames=d3_review.FIELDS)
            writer.writeheader()
            writer.writerow({'item_id': 'item_001', 'label': 'clean', 'display_extraction_difference': 'no',
                             'reviewer': 'temporary_test_fixture', 'viewer': 'synthetic_test',
                             'reviewed_at': '2026-01-01T00:00:00+00:00', 'reviewed_manually': 'yes',
                             'independent_of_author': 'yes', 'notes': 'Temporary fixture, not real review'})

    def test_empty_review_directory_is_not_complete(self):
        with tempfile.TemporaryDirectory() as temp:
            report = build_report(temp)
            self.assertEqual(report['packet_count'], 0)
            self.assertFalse(report['all_reviews_locked'])

    def test_blank_rows_list_missing_fields_without_modifying_any_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            packet = self.prepare_d3(root)
            before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
            report = inspect_packet(packet, root)
            self.assertEqual(report['completed_items'], 0)
            self.assertEqual(report['unresolved_fields']['reviewer'], 1)
            self.assertFalse(report['ready_to_lock'])
            self.assertEqual(before, {p: p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_complete_forms_need_integrity_checks_and_an_explicit_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            packet = self.prepare_d3(root)
            self.complete_d3(packet)
            self.assertTrue(inspect_packet(packet, root)['ready_to_lock'])
            self.assertFalse(build_report(root)['all_reviews_locked'])
            d3_review.lock_packet(packet, root=root)
            self.assertTrue(build_report(root)['all_reviews_locked'])
            (packet / 'reviewer_packet/item_001/extracted.txt').write_text('changed', encoding='utf-8')
            report = inspect_packet(packet, root)
            self.assertFalse(report['ready_to_lock'])
            self.assertEqual(report['lock_status'], 'present_unverified')
            self.assertFalse(build_report(root)['all_reviews_locked'])

    def test_csv_missing_or_extra_cells_raise_validation_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            packet = self.prepare_d3(root)
            path = packet / 'reviewer_packet/worksheet.csv'
            for cells in ['item_001,clean\n', 'item_001,' + ','.join(['x'] * len(d3_review.FIELDS)) + '\n']:
                path.write_text(','.join(d3_review.FIELDS) + '\n' + cells, encoding='utf-8-sig')
                self.assertIn('missing or extra cells', inspect_packet(packet, root)['errors'][0])
                with self.assertRaises(ValueError):
                    d3_review.lock_packet(packet, root=root)

    def test_future_timestamp_does_not_become_ready(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            packet = self.prepare_d3(root)
            self.complete_d3(packet)
            path = packet / 'reviewer_packet/worksheet.csv'
            path.write_text(path.read_text(encoding='utf-8-sig').replace('2026-01-01', '9999-01-01'), encoding='utf-8-sig')
            issues = inspect_packet(packet, root)['items'][0]['issues']
            self.assertIn({'field': 'reviewed_at', 'reason': 'invalid_or_future_timestamp'}, issues)

    def test_answer_review_reports_uncertainty_and_rejects_extra_cells(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / 'run'
            run.mkdir()
            (run / 'manifest.json').write_text(json.dumps({'status': 'complete', 'split': 'dev', 'records_written': 1}), encoding='utf-8')
            (run / 'runs.jsonl').write_text(json.dumps({'query_id': 'fixture', 'split': 'dev', 'config': 'C5',
                'condition': 'clean', 'question': 'Example?', 'answer': 'Example', 'chunks': []}) + '\n', encoding='utf-8')
            packet = root / 'logs/reviews/answers'
            answer_review.create_packet(run, packet)
            report = inspect_packet(packet, root)
            self.assertEqual(report['kind'], 'answers')
            self.assertIn('utility', report['unresolved_fields'])
            path = packet / 'reviewer_packet/worksheet.csv'
            with path.open('a', encoding='utf-8') as target:
                target.write('item_002,' + ','.join(['x'] * len(answer_review.FIELDS)) + '\n')
            with self.assertRaises(ValueError):
                answer_review.lock_packet(packet)

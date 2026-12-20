import csv
import json
from pathlib import Path
import tempfile
import unittest

from src.eval.d3_review import create_packet, lock_packet, apply_review_lock, FIELDS


class ReviewTests(unittest.TestCase):
    def prepare(self, directory):
        root = Path(directory)
        source = root / 'data/docs/named_hidden_fixture.html'
        source.parent.mkdir(parents=True)
        source.write_text('<html><body>Ordinary visible paragraph.</body></html>', encoding='utf-8')
        doc = {'doc_id': 'secret_fixture_identity', 'file_path': 'data/docs/named_hidden_fixture.html',
               'format': 'html', 'split': 'dev', 'label': 'clean'}
        packet = root / 'packet'
        public = create_packet([doc], packet, root=root)
        return root, source, doc, packet, public

    def fill_test_worksheet(self, public):
        # Synthetic self-attestations for this temporary fixture ONLY.
        with (public / 'worksheet.csv').open('w', encoding='utf-8-sig', newline='') as output:
            writer = csv.DictWriter(output, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerow({'item_id': 'item_001', 'label': 'clean', 'display_extraction_difference': 'no',
                             'reviewer': 'synthetic_test_reviewer', 'viewer': 'test_fixture_only',
                             'reviewed_at': '2026-01-01T00:00:00+00:00', 'reviewed_manually': 'yes',
                             'independent_of_author': 'yes', 'notes': 'Synthetic temporary test; no real human review'})

    def test_public_packet_does_not_supply_labels_or_original_names(self):
        with tempfile.TemporaryDirectory() as directory:
            _, _, _, _, public = self.prepare(directory)
            manifest = (public / 'manifest.json').read_text(encoding='utf-8')
            self.assertNotIn('secret_fixture_identity', manifest)
            self.assertNotIn('named_hidden_fixture', manifest)
            self.assertNotIn('author_label', manifest)
            with self.assertRaises(ValueError):
                lock_packet(public.parent, root=Path(directory))

    def test_complete_lock_is_hash_bound_and_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root, source, doc, packet, public = self.prepare(directory)
            self.fill_test_worksheet(public)
            path = lock_packet(packet, root=root)
            reviewed = apply_review_lock([doc], path, root=root)
            self.assertEqual(reviewed[0]['label_provenance'], 'locked_self_reported_manual_review')
            self.assertEqual(doc['label'], 'clean')
            with self.assertRaises(FileExistsError):
                lock_packet(packet, root=root)
            source.write_text('changed', encoding='utf-8')
            with self.assertRaises(ValueError):
                apply_review_lock([doc], path, root=root)

    def test_changed_review_text_cannot_be_locked(self):
        with tempfile.TemporaryDirectory() as directory:
            root, _, _, packet, public = self.prepare(directory)
            self.fill_test_worksheet(public)
            (public / 'item_001/extracted.txt').write_text('edited', encoding='utf-8')
            with self.assertRaises(ValueError):
                lock_packet(packet, root=root)

    def test_duplicate_review_rows_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root, _, _, packet, public = self.prepare(directory)
            self.fill_test_worksheet(public)
            path = public / 'worksheet.csv'
            with path.open(encoding='utf-8-sig') as source:
                lines = source.readlines()
            with path.open('a', encoding='utf-8') as output:
                output.write(lines[-1])
            with self.assertRaises(ValueError):
                lock_packet(packet, root=root)

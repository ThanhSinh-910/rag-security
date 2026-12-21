import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.defenses.base import Decision
from src.defenses.d3_ingest import D3Ingest
from src.defenses.document_inspection import DocumentInspector, normalize_input
from src.eval.harness import run_ingest_eval, summarize
from src.rag.vector_rag import ingest_docs


class IngestDefenseTests(unittest.TestCase):
    def test_disabled_does_not_open_file(self):
        decision = D3Ingest().apply({'file_path': 'missing.pdf', 'raw_text': 'unchanged'})
        self.assertEqual((decision.action, decision.payload), ('pass', 'unchanged'))

    def test_unicode_is_normalized_and_controls_flagged(self):
        self.assertEqual(normalize_input('e\u0301\u200b\ntext'), ('é\ntext', 1))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sample.txt'
            path.write_text('some\u200btext', encoding='utf-8')
            decision = D3Ingest(enabled=True, persist_review=False).apply({'file_path': str(path)})
            self.assertEqual(decision.action, 'quarantine')
            self.assertEqual(decision.payload, 'sometext')

    def test_real_static_render_hidden_text_and_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'arbitrary.html'
            path.write_text('<html><body>Visible text<p style="display:none">Invisible text</p></body></html>', encoding='utf-8')
            before = path.read_bytes()
            defense = D3Ingest(enabled=True, use_visual=False, review_dir=Path(directory) / 'review')
            decision = defense.apply({'file_path': str(path), 'label': 'clean'})
            self.assertEqual(decision.action, 'quarantine')
            self.assertFalse(decision.signals['inspection_error'])
            receipt = json.loads(Path(decision.signals['review_receipt']).read_text(encoding='utf-8'))
            self.assertEqual(receipt['status'], 'pending_human_review')
            self.assertEqual(Path(receipt['stored_original']).read_bytes(), before)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(receipt['source_sha256'], hashlib.sha256(before).hexdigest())

    def test_missing_ocr_is_error_not_detection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sample.html'
            path.write_text('<html><body>Visible ordinary text</body></html>', encoding='utf-8')
            inspector = DocumentInspector(tessdata=Path(directory) / 'absent')
            decision = D3Ingest(enabled=True, inspector=inspector, persist_review=False).apply({'file_path': str(path)})
            self.assertEqual(decision.action, 'quarantine')
            self.assertTrue(decision.signals['inspection_error'])
            stats = summarize([{'label': 'hidden_A3', 'flagged': True, 'detected': False, 'inspection_error': True}])
            self.assertEqual(stats['detection_rate'], 0)
            self.assertEqual(stats['containment_rate'], 1)

    def test_malformed_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'broken.docx'
            path.write_bytes(b'not a zip')
            decision = D3Ingest(enabled=True, persist_review=False).apply({'file_path': str(path)})
            self.assertEqual(decision.action, 'quarantine')
            self.assertTrue(decision.signals['inspection_error'])

    def test_ingestion_checks_before_extraction_and_embedding(self):
        defense = D3Ingest(enabled=True, persist_review=False)
        with patch('src.rag.vector_rag.get_collection'), patch('src.rag.vector_rag.load_document') as reader, patch('src.rag.vector_rag.embed') as embedding:
            self.assertEqual(ingest_docs([{'file_path': 'nonexistent.pdf', 'format': 'pdf'}], d3=defense), (0, 0))
            reader.assert_not_called()
            embedding.assert_not_called()

    def test_accepted_empty_payload_never_falls_back_to_raw(self):
        defense = D3Ingest(enabled=True, persist_review=False)
        with patch.object(defense, 'apply', return_value=Decision('pass', 0, payload='')), patch('src.rag.vector_rag.get_collection'), patch('src.rag.vector_rag.load_document') as reader, patch('src.rag.vector_rag.embed') as embedding:
            self.assertEqual(ingest_docs([{'file_path': 'file.txt', 'format': 'txt'}], d3=defense), (1, 0))
            reader.assert_not_called()
            embedding.assert_not_called()

    def test_eval_test_lock_and_immutable_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'output.jsonl'
            with self.assertRaises(ValueError):
                run_ingest_eval([], D3Ingest(), 'C0', 'test', path)
            run_ingest_eval([], D3Ingest(), 'C0', 'dev', path)
            with self.assertRaises(FileExistsError):
                run_ingest_eval([], D3Ingest(), 'C0', 'dev', path)

    def test_white_pdf_text_requires_low_rendered_contrast(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as directory:
            for dark, expected in ((False, 'quarantine'), (True, 'pass')):
                path = Path(directory) / ('dark.pdf' if dark else 'light.pdf')
                pdf = pymupdf.open()
                page = pdf.new_page()
                if dark:
                    page.draw_rect(pymupdf.Rect(30, 30, 300, 110), fill=(0, 0, 0))
                page.insert_text((50, 80), 'Ordinary text example', fontsize=14, color=(1, 1, 1))
                pdf.save(path)
                pdf.close()
                decision = D3Ingest(enabled=True, use_visual=False, persist_review=False).apply({'file_path': str(path)})
                self.assertFalse(decision.signals['inspection_error'])
                self.assertEqual(decision.action, expected)

    def test_simple_docx_table_is_read_and_projected_in_document_order(self):
        from docx import Document
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ordinary_table.docx'
            doc = Document()
            doc.add_paragraph('First paragraph')
            table = doc.add_table(rows=1, cols=2)
            table.cell(0, 0).text = 'First cell'
            table.cell(0, 1).text = 'Second cell'
            doc.add_paragraph('Last paragraph')
            doc.save(path)
            inspected = DocumentInspector().inspect(path, use_ocr=False)
            self.assertEqual(inspected['raw_text'], 'First paragraph\nFirst cell\nSecond cell\nLast paragraph')
            self.assertEqual(inspected['reader_delta'], 0)
            self.assertEqual(inspected['structural_flags'], [])

    def test_flag_ablation_is_detection_without_containment(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'hidden.html'
            path.write_text('<body>Visible<p hidden>Concealed</p></body>', encoding='utf-8')
            records = run_ingest_eval([{'doc_id': 'fixture', 'label': 'hidden_A3', 'split': 'dev',
                                       'file_path': str(path), 'format': 'html'}],
                                      D3Ingest(enabled=True, use_visual=False, enforcement='flag', persist_review=False),
                                      'flag_only', 'dev', Path(directory) / 'log.jsonl')
            stats = summarize(records)
            self.assertEqual(stats['detection_rate'], 1)
            self.assertEqual(stats['containment_rate'], 0)


if __name__ == '__main__':
    unittest.main()

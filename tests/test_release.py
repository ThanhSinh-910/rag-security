"""Evidence-binding checks on temporary, explicitly synthetic test records."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.eval.release import implementation_hashes, verify_test_evidence
from src.eval import d5_clean


class ReleaseEvidenceTests(unittest.TestCase):
    def test_successful_evidence_is_rejected_after_code_or_output_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            code = root / 'src/example.py'
            code.parent.mkdir(); code.write_text('test-only implementation')
            directory = root / 'logs/runs/test_fixture'
            directory.mkdir(parents=True)
            output = directory / 'output.txt'; output.write_text('synthetic test fixture')
            current = implementation_hashes(root)
            record = {'status': 'passed', 'exit_code': 0, 'code_before': current, 'code_after': current,
                      'output_sha256': hashlib.sha256(output.read_bytes()).hexdigest()}
            (directory / 'manifest.json').write_text(json.dumps(record))
            verify_test_evidence(directory, root)
            code.write_text('changed implementation')
            with self.assertRaisesRegex(ValueError, 'current implementation'):
                verify_test_evidence(directory, root)
            code.write_text('test-only implementation')
            output.write_text('changed transcript')
            with self.assertRaisesRegex(ValueError, 'Test output changed'):
                verify_test_evidence(directory, root)

    def test_missing_local_model_identity_is_explicit_and_does_not_generate(self):
        with patch.object(d5_clean, 'urlopen', side_effect=ConnectionError), patch.object(d5_clean.llm, 'generate') as generate:
            result = d5_clean.model_identity()
        self.assertEqual(result['status'], 'unavailable')
        self.assertIsNone(result['digest'])
        generate.assert_not_called()

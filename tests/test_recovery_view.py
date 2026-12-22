import json
from pathlib import Path
import tempfile
import unittest
from src.app.recovery_view import overview
from src.rag.prepared_runtime import sha


class RecoveryViewTests(unittest.TestCase):
    def test_missing_evidence_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(overview(Path(temp))['status'], 'unavailable')

    def test_hash_change_and_path_escape_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / 'data/runtime_app/one/validation.json'
            artifact.parent.mkdir(parents=True); artifact.write_text('{}')
            summary = root / 'logs/runs/recovery_acceptance_01/summary.json'
            summary.parent.mkdir(parents=True)
            data = {'status': 'passed', 'model_calls': 0, 'input_hashes': {
                artifact.relative_to(root).as_posix(): sha(artifact)}, 'steps': [], 'checks': [], 'limits': []}
            summary.write_text(json.dumps(data))
            self.assertEqual(overview(root)['status'], 'available')
            artifact.write_text('changed')
            self.assertEqual(overview(root)['status'], 'unavailable')
            data['input_hashes'] = {'../outside': 'unused'}
            summary.write_text(json.dumps(data))
            self.assertEqual(overview(root)['status'], 'unavailable')

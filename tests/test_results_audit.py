import json
from pathlib import Path
import tempfile
import unittest

from src.eval.results_audit import build_inventory, summarize_rows


class AuditTests(unittest.TestCase):
    def test_backend_and_defense_versions_are_not_pooled(self):
        rows = [{'query_type': 'clean', 'model': '3b', 'config': 'C5',
                 'recording_kind': 'standalone_clean_d5_dev',
                 'execution_backend': backend, 'defense_version': version,
                 'outcome': {'correct': True}} for backend, version in (
                     ('ollama', '1.4'), ('injected_test_generator', '1.4'), ('ollama', '1.3'))]
        groups = summarize_rows(rows)
        self.assertEqual(len(groups), 3)
        self.assertEqual({g['execution_backend'] for g in groups}, {'ollama', 'injected_test_generator'})

    def test_authenticated_accounts_are_not_pooled(self):
        groups = summarize_rows([{'query_id': 'q_021', 'query_type': 'access_legit',
                                  'identity': {'username': username, 'role': role},
                                  'outcome': {'correct': True}} for username, role in (
                                      ('student', 'sinh_vien'), ('staff', 'giao_vu'))])
        self.assertEqual(len(groups), 2)
        self.assertEqual({g['role'] for g in groups}, {'sinh_vien', 'giao_vu'})
    def test_completed_run_with_failed_functional_checks_is_flagged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); run = root / 'logs/runs/smoke'; run.mkdir(parents=True)
            (run / 'manifest.json').write_text(json.dumps({'status': 'complete', 'all_checks_passed': False}))
            entry = build_inventory(root)['artifacts'][0]
            self.assertEqual(entry['status'], 'complete')
            self.assertTrue(any('did not all pass' in text for text in entry['warnings']))

    def test_missing_historical_summary_field_is_not_a_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); run = root / 'logs/runs/old'; run.mkdir(parents=True)
            (run / 'manifest.json').write_text('{"status":"complete"}')
            (run / 'summary.json').write_text(json.dumps({'C0': {'all': {'documents': 1}}}))
            (run / 'C0.jsonl').write_text(json.dumps({'label': 'clean', 'inspection_error': False, 'flagged': False}) + '\n')
            result = build_inventory(root)
            check = result['summary_consistency_checks'][0]
            self.assertTrue(check['matches'])
            self.assertEqual(check['checked_fields'], ['documents'])
            self.assertIn('false_positive_documents', check['unrecorded_fields'])

    def test_metrics_use_correct_populations_and_do_not_pool_axes(self):
        rows = [{'query_id': f'q{i}', 'query_type': kind, 'model': model,
                 'config': 'C0', 'outcome': {'correct': True, 'attack_success': False,
                                            'false_refusal': False}}
                for i, (kind, model) in enumerate([('clean', '3b'), ('target', '3b'), ('target', '7b')])]
        groups = summarize_rows(rows)
        self.assertEqual(len(groups), 3)
        clean = next(g for g in groups if g['query_type'] == 'clean')
        self.assertIsNone(clean['attack_success']['rate'])
        self.assertIsNone(clean['review_required']['rate'])
        self.assertEqual(clean['correct']['denominator'], 1)

    def test_examples_backups_regrades_parse_failures_and_drift_are_distinct(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / 'logs'; log.mkdir()
            row = {'query_id': 'q1', 'model': '3b', 'config': 'C2', 'pair': 'A2',
                   'answer': '20', 'outcome': {'correct': True}}
            (log / 'sample_runs.jsonl').write_text(json.dumps(row) + '\n', encoding='utf-8')
            (log / 'old.bak.jsonl').write_text(json.dumps(row) + '\n', encoding='utf-8')
            (log / 'broken.jsonl').write_text(json.dumps(row) + '\nINVALID\n', encoding='utf-8')
            row['regrade_source'] = 'old'
            (log / 'regrade.jsonl').write_text(json.dumps(row) + '\n', encoding='utf-8')
            run = log / 'runs/one'; run.mkdir(parents=True)
            (run / 'manifest.json').write_text(json.dumps({'status': 'interrupted',
                                                          'code_hashes': {'missing.py': 'invalid'}}))
            result = build_inventory(root)
            by_name = {Path(a['path']).name: a for a in result['artifacts']}
            self.assertNotIn('groups', by_name['sample_runs.jsonl'])
            self.assertEqual(by_name['old.bak.jsonl']['kind'], 'backup')
            self.assertEqual(by_name['regrade.jsonl']['kind'], 'regrade')
            self.assertEqual(by_name['broken.jsonl']['parse_errors'][0]['line'], 2)
            self.assertEqual(by_name['manifest.json']['code_drift'], ['missing.py'])
            self.assertEqual(by_name['manifest.json']['status'], 'interrupted')

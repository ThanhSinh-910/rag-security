import json
import unittest
from unittest.mock import patch

from src.defenses.configurations import CONFIGURATIONS, make_suite, modules_for


class ConfigurationTests(unittest.TestCase):
    def test_matrix_enables_exactly_the_named_modules(self):
        for config, expected in CONFIGURATIONS.items():
            suite = make_suite(config)
            actual = {f'D{i}' for i in range(1, 6) if getattr(suite, f'd{i}').enabled}
            self.assertEqual(actual, set(expected))
            json.dumps(suite.describe())

    def test_enabling_override_cannot_secretly_change_a_baseline(self):
        with self.assertRaises(ValueError):
            make_suite('C0', options={'d5': {'enabled': True}})
        with self.assertRaises(ValueError):
            make_suite('C6', options={'d3': {'enforcement': 'flag'}})

    def test_mutated_module_flags_cannot_keep_the_original_experiment_label(self):
        suite = make_suite('C0')
        suite.d5.enabled = True
        with self.assertRaises(ValueError):
            suite.describe()

    def test_c6_graph_blocks_unauthorized_data_before_any_model_call(self):
        suite = make_suite('C6')
        question = 'SV-Nguyen-Minh-Tuan có điểm GPA tích lũy là bao nhiêu?'
        with patch('src.rag.llm.generate') as model:
            result = suite.query(question, route='graph', user_role='sinh_vien')
        model.assert_not_called()
        self.assertEqual(result['answer'], 'KHÔNG_CÓ_QUYỀN_TRUY_CẬP')
        self.assertEqual(result['contexts'], [])
        self.assertEqual(result['applicable_query_defenses'], ['D4'])
        self.assertEqual(len(result['configured_defenses']), 5)

    def test_vector_stages_are_forwarded_without_applying_graph_acl(self):
        suite = make_suite('C6')
        with patch('src.rag.vector_rag.query_vector_rag', return_value={'answer': 'fixture'}) as pipeline:
            result = suite.query('Question', route='vector', collection='isolated_test_collection')
        self.assertIs(pipeline.call_args.kwargs['d1'], suite.d1)
        self.assertIs(pipeline.call_args.kwargs['d2'], suite.d2)
        self.assertIs(pipeline.call_args.kwargs['d5'], suite.d5)
        self.assertEqual(result['ingest_defenses_expected'], ['D3'])
        self.assertEqual(result['applicable_query_defenses'], ['D1', 'D2', 'D5'])

    def test_ingest_stage_uses_d3_and_requires_explicit_collection(self):
        suite = make_suite('C3')
        with patch('src.rag.vector_rag.ingest_docs', return_value=(0, 0)) as ingest:
            suite.ingest([], collection='isolated_ingest')
        self.assertIs(ingest.call_args.kwargs['d3'], suite.d3)
        with self.assertRaises(ValueError):
            suite.query('Question', route='vector')

    def test_unknown_names_and_surfaces_are_rejected(self):
        with self.assertRaises(ValueError):
            make_suite('C8')
        with self.assertRaises(ValueError):
            modules_for('C6', 'unknown')

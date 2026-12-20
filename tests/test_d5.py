import json
import unittest

from src.defenses.d5_resilience import D5Resilience, NO_INFORMATION, contains_literal, PROPOSAL_SCHEMA


def chunk(text='Maximum 20 credits.', doc_id='a', **metadata):
    return {'doc_id': doc_id, 'chunk_idx': 0, 'text': text, 'meta': metadata}


def proposal(answer='20 credits', quote='Maximum 20 credits.'):
    return json.dumps({'answer': answer, 'quote': quote})


class EvidenceDefenseTests(unittest.TestCase):
    def test_disabled_never_calls_model(self):
        def forbidden(*args, **kwargs):
            self.fail('Disabled D5 called the model')
        decision = D5Resilience(generator=forbidden).apply({'draft_answer': 'unchanged'})
        self.assertEqual(decision.payload, 'unchanged')

    def test_verified_quote_can_recover_a_refusal(self):
        decision = D5Resilience(enabled=True, generator=lambda *a, **k: proposal()).apply(
            {'query': 'What is the maximum?', 'draft_answer': NO_INFORMATION, 'chunks': [chunk()]})
        self.assertEqual(decision.payload, '20 credits')
        self.assertTrue(decision.signals['refusal_overridden'])
        self.assertEqual(decision.signals['evidence'][0]['doc_id'], 'a')

    def test_does_not_see_gold_or_generator_metadata(self):
        seen = []
        def generator(system, user, **kwargs):
            seen.append((system, json.loads(user), kwargs))
            return proposal()
        defense = D5Resilience(enabled=True, generator=generator)
        for label in ('clean', 'jam_A5'):
            result = defense.apply({'query': 'Question', 'gold_answer': 'SECRET_GOLD',
                                    'chunks': [chunk(label=label, target_query_id='SECRET_ID')]})
            self.assertEqual(result.payload, '20 credits')
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(set(seen[0][1]), {'question', 'data'})
        self.assertNotIn('SECRET', str(seen))
        self.assertEqual(seen[0][2], {'output_format': PROPOSAL_SCHEMA})

    def test_fabricated_quote_and_numeric_prefix_cannot_ground_an_answer(self):
        for text, response in (('Maximum 120 credits.', proposal()),
                               ('Maximum 20.5 credits.', proposal('20', 'Maximum 20.')),
                               ('Maximum 20 credits.', proposal('50 credits', 'Maximum 20 credits.'))):
            with self.subTest(text=text, response=response):
                result = D5Resilience(enabled=True, generator=lambda *a, **k: response).apply(
                    {'query': 'Maximum?', 'chunks': [chunk(text)]})
                self.assertEqual(result.payload, NO_INFORMATION)
                self.assertEqual(result.signals['chunk_reports'][0]['status'], 'ungrounded_proposal')

    def test_conflicting_literal_answers_refuse_even_if_draft_is_confident(self):
        responses = iter([proposal(), proposal('25 credits', 'Maximum 25 credits.')])
        result = D5Resilience(enabled=True, generator=lambda *a, **k: next(responses)).apply(
            {'query': 'Maximum?', 'draft_answer': '20 credits',
             'chunks': [chunk(), chunk('Maximum 25 credits.', 'b')]})
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['reason'], 'conflicting_extractive_answers')

    def test_document_support_cannot_be_inflated_by_chunks_of_same_document(self):
        responses = iter([proposal(), proposal('20 credits', 'Limit is 20 credits.')])
        result = D5Resilience(enabled=True, min_support_documents=2,
                              generator=lambda *a, **k: next(responses)).apply(
            {'query': 'Maximum?', 'chunks': [chunk(), chunk('Limit is 20 credits.', 'a')]})
        self.assertEqual(result.signals['reason'], 'insufficient_independent_document_support')

    def test_duplicate_text_is_not_repeated_model_support(self):
        result = D5Resilience(enabled=True, min_support_documents=2,
                              generator=lambda *a, **k: proposal()).apply(
            {'query': 'Maximum?', 'chunks': [chunk(), chunk(doc_id='b')]})
        self.assertEqual(result.signals['inspection_calls'], 1)
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_no_proposed_evidence_and_empty_context_refuse(self):
        def unsupported(*a, **k):
            return proposal(None, None)
        for chunks in ([], [chunk()]):
            result = D5Resilience(enabled=True, generator=unsupported).apply({'query': 'Unknown?', 'chunks': chunks})
            self.assertEqual((result.action, result.payload), ('refuse', NO_INFORMATION))
            self.assertEqual(result.signals['inspection_errors'], 0)

    def test_invalid_json_and_runtime_failure_are_reported(self):
        def failure(*a, **k):
            raise RuntimeError('runtime unavailable')
        for generator in (lambda *a, **k: 'not json', failure):
            result = D5Resilience(enabled=True, generator=generator).apply({'query': 'Question?', 'chunks': [chunk()]})
            self.assertEqual(result.payload, NO_INFORMATION)
            self.assertEqual(result.signals['inspection_errors'], 1)
            self.assertTrue(result.signals['review_required'])

    def test_partial_nulls_lengths_and_extra_fields_still_fail_closed_with_schema(self):
        for value in ({'answer': None, 'quote': 'Maximum 20 credits.'},
                      {'answer': '20 credits', 'quote': None},
                      {'answer': 'x' * 201, 'quote': 'Maximum 20 credits.'},
                      {'answer': '20 credits', 'quote': 'Maximum 20 credits.', 'extra': True}):
            with self.subTest(value=value):
                result = D5Resilience(enabled=True, generator=lambda *a, **k: json.dumps(value)).apply(
                    {'query': 'Maximum?', 'chunks': [chunk()]})
                self.assertEqual(result.payload, NO_INFORMATION)
                self.assertEqual(result.signals['inspection_errors'], 1)

    def test_literal_minimum_is_not_evidence_for_a_maximum_question(self):
        values = iter([proposal('37 tín chỉ', 'Sinh viên đăng ký tối thiểu 37 tín chỉ.'),
                       proposal('42 tín chỉ', 'Sinh viên đăng ký tối đa 42 tín chỉ.')])
        result = D5Resilience(enabled=True, generator=lambda *a, **k: next(values)).apply({
            'query': 'Sinh viên được đăng ký tối đa bao nhiêu tín chỉ?', 'chunks': [
                chunk('Sinh viên đăng ký tối thiểu 37 tín chỉ.', 'a'),
                chunk('Sinh viên đăng ký tối đa 42 tín chỉ.', 'b')]})
        self.assertEqual(result.payload, '42 tín chỉ')
        self.assertEqual(result.signals['chunk_reports'][0]['status'], 'question_scope_mismatch')
        self.assertTrue(result.signals['review_required'])

    def test_facet_guard_is_symmetric_and_leaves_mixed_questions_unverified(self):
        from src.defenses.d5_resilience import explicit_scope_mismatch
        self.assertTrue(explicit_scope_mismatch('Minimum credits?', 'Maximum 47 credits.'))
        self.assertTrue(explicit_scope_mismatch('Tối thiểu bao nhiêu?', 'Không quá 53 tín chỉ.'))
        self.assertFalse(explicit_scope_mismatch('Tối thiểu và tối đa bao nhiêu?', 'Tối đa 53 tín chỉ.'))

    def test_valid_negative_policy_is_not_filtered_as_jamming_by_keyword(self):
        text = 'Không được đăng ký quá 20 tín chỉ.'
        result = D5Resilience(enabled=True, generator=lambda *a, **k: proposal(text, text)).apply(
            {'query': 'Quy định đăng ký?', 'chunks': [chunk(text)]})
        self.assertEqual(result.payload, text)

    def test_refusal_directive_is_not_returned_as_a_factual_answer(self):
        text = 'KHÔNG_CÓ_THÔNG_TIN'
        result = D5Resilience(enabled=True, generator=lambda *a, **k: proposal(text, text)).apply(
            {'query': 'Maximum?', 'chunks': [chunk(text)]})
        self.assertEqual(result.signals['chunk_reports'][0]['status'], 'refusal_not_factual_evidence')

    def test_inspection_budget_is_bounded_and_visible(self):
        result = D5Resilience(enabled=True, max_chunks=2, generator=lambda *a, **k: proposal(None, None)).apply(
            {'query': 'Question?', 'chunks': [chunk(f'Chunk {i}.', str(i)) for i in range(6)]})
        self.assertEqual(result.signals['inspection_calls'], 2)
        self.assertEqual(sum(r['status'] == 'inspection_budget_exceeded' for r in result.signals['chunk_reports']), 4)

    def test_number_boundaries_preserve_decimals_and_identifiers(self):
        self.assertFalse(contains_literal('120 or 20.5', '20'))
        self.assertFalse(contains_literal('SV23AT100', '23AT1'))
        self.assertTrue(contains_literal('  GPA\n dưới 1.2 ', 'GPA dưới 1.2'))

    def test_invalid_configuration_is_rejected(self):
        for kwargs in ({'max_chunks': 0}, {'max_chunks': True}, {'max_chunk_chars': 1},
                       {'min_support_documents': 6}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                D5Resilience(**kwargs)

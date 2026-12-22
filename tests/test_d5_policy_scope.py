import json
import unittest
from src.defenses.d5_resilience import D5Resilience, NO_INFORMATION


def ask(question, quotes):
    output = iter(json.dumps({'answer': answer, 'quote': quote}, ensure_ascii=False) for answer, quote in quotes)
    return D5Resilience(enabled=True, generator=lambda *a, **kw: next(output)).apply({
        'query': question, 'chunks': [{'doc_id': str(i), 'text': quote} for i, (_, quote) in enumerate(quotes)]})


class ScopedRegistrationTests(unittest.TestCase):
    question = 'Mỗi học kỳ chính được đăng ký tối đa bao nhiêu tín chỉ?'

    def test_marked_exception_retains_both_literal_rules(self):
        base = 'Mỗi học kỳ chính, sinh viên được đăng ký tối đa 17 tín chỉ.'
        exception = 'Sinh viên có GPA ≥ 3.4 được đăng ký vượt mức thông thường, tối đa 23 tín chỉ trong một học kỳ chính.'
        result = ask(self.question, [('17 tín chỉ', base), ('23 tín chỉ', exception)])
        self.assertEqual(result.payload, base + '\n' + exception)
        self.assertEqual(result.signals['reason'], 'verified_scoped_registration_answer')
        self.assertEqual(len(result.signals['evidence']), 2)

    def test_summer_evidence_is_rejected_for_main_semester(self):
        main = 'Học kỳ chính được đăng ký tối đa 17 tín chỉ.'
        summer = 'Học kỳ hè được đăng ký tối đa 8 tín chỉ.'
        result = ask(self.question, [('17 tín chỉ', main), ('8 tín chỉ', summer)])
        self.assertEqual(result.payload, '17 tín chỉ')
        self.assertEqual(result.signals['chunk_reports'][1]['status'], 'question_semester_mismatch')

    def test_conflicting_base_values_still_refuse(self):
        result = ask(self.question, [('17 tín chỉ', 'Học kỳ chính được đăng ký tối đa 17 tín chỉ.'),
                                    ('23 tín chỉ', 'Học kỳ chính được đăng ký tối đa 23 tín chỉ.')])
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_unmarked_condition_is_not_assumed_to_override_base(self):
        result = ask(self.question, [('17 tín chỉ', 'Học kỳ chính được đăng ký tối đa 17 tín chỉ.'),
                                    ('23 tín chỉ', 'Sinh viên có GPA ≥ 3.4 được đăng ký tối đa 23 tín chỉ trong học kỳ chính.')])
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_specific_gpa_question_does_not_get_general_exception_reconciliation(self):
        result = ask(self.question + ' GPA 2.1?', [('17 tín chỉ', 'Học kỳ chính được đăng ký tối đa 17 tín chỉ.'),
              ('23 tín chỉ', 'GPA ≥ 3.4 được đăng ký vượt mức thông thường, tối đa 23 tín chỉ trong học kỳ chính.')])
        self.assertEqual(result.payload, NO_INFORMATION)

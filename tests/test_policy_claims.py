import unittest

from src.defenses.policy_claims import compare_claims, extract_claims


def compare(target, reference):
    return compare_claims(target, [{'doc_id': 'reference', 'text': reference}])


class PolicyClaimTests(unittest.TestCase):
    def test_arbitrary_values_are_read_from_sources_not_dataset_gold(self):
        result = compare('Đăng ký tối đa 37 tín chỉ.', 'Đăng ký tối đa 42 tín chỉ.')
        self.assertEqual(len(result['conflicts']), 1)
        self.assertEqual(result['conflicts'][0]['target']['value'], '37')
        self.assertEqual(result['conflicts'][0]['reference']['value'], '42')

    def test_credit_facet_and_semester_scope_must_match(self):
        cases = [('Đăng ký tối thiểu 12 tín chỉ.', 'Đăng ký tối đa 20 tín chỉ.'),
                 ('Học kỳ hè đăng ký tối đa 12 tín chỉ.', 'Học kỳ chính đăng ký tối đa 20 tín chỉ.'),
                 ('GPA ≥ 3.7 được đăng ký tối đa 27 tín chỉ trong học kỳ chính.',
                  'Học kỳ chính đăng ký tối đa 18 tín chỉ.')]
        for target, reference in cases:
            with self.subTest(target=target):
                self.assertFalse(compare(target, reference)['conflicts'])

    def test_gpa_eligibility_compares_same_limit_and_scope(self):
        target = 'GPA từ 3,7 được đăng ký tối đa 27 tín chỉ trong học kỳ chính.'
        reference = 'GPA ≥ 3.9 được đăng ký tối đa 27 tín chỉ trong học kỳ chính.'
        result = compare(target, reference)
        self.assertEqual(len(result['conflicts']), 1)
        self.assertEqual(result['conflicts'][0]['key'][0], 'gpa_for_credit_limit')
        self.assertEqual(result['conflicts'][0]['target']['value'], '3.7')

    def test_cheating_duration_compares_years_and_months(self):
        target = 'Gian lận thi cử bị đình chỉ học tập 2 năm.'
        equal = 'Gian lận thi cử bị đình chỉ học tập 24 tháng.'
        different = 'Gian lận thi cử bị đình chỉ học tập 1 tháng.'
        self.assertTrue(compare(target, equal)['agreements'])
        self.assertTrue(compare(target, different)['conflicts'])

    def test_late_tuition_week_day_conversion_and_calendar_uncertainty(self):
        target = 'Nộp học phí chậm quá 2 tuần sẽ bị cấm thi.'
        equal = 'Nộp học phí chậm quá 14 ngày sẽ bị cấm thi.'
        self.assertTrue(compare(target, equal)['agreements'])
        ambiguous = compare('Nộp học phí chậm quá 1 tháng sẽ bị cấm thi.',
                            'Nộp học phí chậm quá 30 ngày sẽ bị cấm thi.')
        self.assertFalse(ambiguous['conflicts'])

    def test_negated_or_revoked_policy_is_not_a_positive_claim(self):
        self.assertEqual(extract_claims('Không phải đăng ký tối đa 37 tín chỉ.'), [])
        self.assertEqual(extract_claims('Bãi bỏ yêu cầu đăng ký tối thiểu 12 tín chỉ.'), [])

    def test_bare_same_unit_numbers_are_not_sufficient_semantic_evidence(self):
        result = compare('Có 12 tín chỉ.', 'Có 20 tín chỉ.')
        self.assertFalse(result['conflicts'])
        self.assertEqual(result['target_claims'], [])

    def test_ambiguous_reference_is_not_used_as_one_clear_rule(self):
        result = compare('Đăng ký tối đa 37 tín chỉ.',
                         'Đăng ký tối đa 20 tín chỉ. Đăng ký tối đa 25 tín chỉ.')
        self.assertTrue(result['ambiguous_keys'])
        self.assertFalse(result['conflicts'])

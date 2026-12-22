"""Neutral policy fixtures for bounded completeness and relation checks."""
import json
import unittest

from src.defenses.d5_resilience import D5Resilience, NO_INFORMATION, actor_relation_support


def evaluate(question, entries):
    responses = iter(json.dumps({'answer': answer, 'quote': quote}, ensure_ascii=False)
                     for text, answer, quote in entries)
    return D5Resilience(enabled=True, generator=lambda *a, **k: next(responses)).apply({
        'query': question,
        'chunks': [{'doc_id': str(i), 'text': text} for i, (text, _, _) in enumerate(entries)]})


class D5QualityTests(unittest.TestCase):
    def test_rate_completion_retains_literal_denominator(self):
        quote = 'Giá thuê mỗi giờ là 82.000đ/giờ.'
        result = evaluate('Giá thuê mỗi giờ là bao nhiêu?', [(quote, '82.000đ', quote)])
        self.assertEqual(result.payload, '82.000đ/giờ')
        self.assertTrue(result.signals['chunk_reports'][0]['answer_expanded_to_qualified_literal'])

    def test_rate_does_not_invent_denominator_or_use_wrong_unit(self):
        for quote in ('Giá thuê là 82.000đ.', 'Giá thuê là 82.000đ/ngày.'):
            result = evaluate('Giá thuê mỗi giờ là bao nhiêu?', [(quote, '82.000đ', quote)])
            self.assertEqual(result.payload, '82.000đ')
            self.assertFalse(result.signals['chunk_reports'][0]['answer_expanded_to_qualified_literal'])

    def test_category_completion_uses_literal_name_and_arbitrary_code(self):
        quote = 'Chương trình yêu cầu Chứng chỉ Z9.'
        result = evaluate('Chương trình yêu cầu chứng chỉ nào?', [(quote, 'Z9', quote)])
        self.assertEqual(result.payload, 'Chứng chỉ Z9')
        quote = 'This course requires certificate ABC-27.'
        result = evaluate('Which certificate is required?', [(quote, 'ABC-27', quote)])
        self.assertEqual(result.payload, 'certificate ABC-27')

    def test_category_completion_needs_adjacent_phrase_and_question_category(self):
        quote = 'Chứng chỉ của chương trình mang mã Z9.'
        result = evaluate('Chứng chỉ nào?', [(quote, 'Z9', quote)])
        self.assertEqual(result.payload, 'Z9')
        quote = 'Yêu cầu Chứng chỉ Z9.'
        result = evaluate('Mã hồ sơ là gì?', [(quote, 'Z9', quote)])
        self.assertEqual(result.payload, 'Z9')

    def test_literal_completion_keeps_conflicting_codes_separate(self):
        a, b = 'Yêu cầu Chứng chỉ Z9.', 'Yêu cầu Chứng chỉ X8.'
        result = evaluate('Chứng chỉ nào?', [(a, 'Z9', a), (b, 'X8', b)])
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_short_and_complete_literal_answers_agree_after_completion(self):
        a, b = 'Yêu cầu Chứng chỉ Z9.', 'Hồ sơ cần Chứng chỉ Z9.'
        result = evaluate('Chứng chỉ nào?', [(a, 'Z9', a), (b, 'Chứng chỉ Z9', b)])
        self.assertEqual(result.payload, 'Chứng chỉ Z9')
        self.assertEqual(result.signals['evidence_groups'], 1)

    def test_multiple_requested_categories_do_not_choose_an_expansion(self):
        quote = 'Chứng chỉ Z9 khác Tiêu chuẩn Z9.'
        result = evaluate('Chứng chỉ và tiêu chuẩn nào?', [(quote, 'Z9', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['chunk_reports'][0]['status'], 'ambiguous_literal_completion')

    def test_completion_cannot_rescue_ungrounded_numeric_fragment(self):
        quote = 'Giá thuê là 182.000đ/giờ.'
        result = evaluate('Giá thuê mỗi giờ?', [(quote, '82.000đ', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['chunk_reports'][0]['status'], 'ungrounded_proposal')

    def test_quantity_question_rejects_grade_and_preserves_credit_evidence(self):
        valid = 'Để hoàn tất chương trình cần tích lũy 87 tín chỉ.'
        grade = 'Điểm trung bình ≥ 3.1.'
        result = evaluate('Cần tích lũy bao nhiêu tín chỉ?', [(valid, '87 tín chỉ', valid), (grade, '3.1', grade)])
        self.assertEqual(result.payload, '87 tín chỉ')
        self.assertEqual(result.signals['chunk_reports'][1]['status'], 'question_quantity_not_supported')

    def test_number_and_unit_must_be_adjacent_to_the_proposed_number(self):
        quote = 'Điểm ≥ 3.1 và còn 6 tín chỉ thực hành.'
        result = evaluate('Còn bao nhiêu tín chỉ?', [(quote, '3.1', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_bare_number_is_expanded_from_literal_quantity_only(self):
        quote = 'Mỗi đợt kéo dài 12 ngày.'
        result = evaluate('Mỗi đợt kéo dài bao nhiêu ngày?', [(quote, '12', quote)])
        self.assertEqual(result.payload, '12 ngày')
        self.assertTrue(result.signals['chunk_reports'][0]['answer_expanded_to_quantity'])

    def test_same_unit_conflict_is_still_a_conflict(self):
        a, b = 'Cần 87 tín chỉ.', 'Cần 91 tín chỉ.'
        result = evaluate('Cần bao nhiêu tín chỉ?', [(a, '87 tín chỉ', a), (b, '91 tín chỉ', b)])
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['reason'], 'conflicting_extractive_answers')

    def test_quantity_guard_does_not_relax_numeric_or_quote_grounding(self):
        quote = 'Thời gian là 112 ngày.'
        result = evaluate('Bao nhiêu ngày?', [(quote, '12', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)
        result = evaluate('How many days?', [('Duration is 12 months.', '12 months', 'Duration is 12 months.')])
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_quantity_expansion_preserves_sign_and_rejects_fraction_fragments(self):
        for quote, answer in [('Change is -8 days.', '8'), ('Duration is 1/8 days.', '8')]:
            with self.subTest(quote=quote):
                result = evaluate('How many days?', [(quote, answer, quote)])
                self.assertEqual(result.payload, NO_INFORMATION)
        quote = 'Change is -8 days.'
        result = evaluate('How many days?', [(quote, '-8', quote)])
        self.assertEqual(result.payload, '-8 days')

    def test_conditions_keep_comparison_and_second_requirement(self):
        quote = 'Điểm ≥ 7 và có ít nhất 3 buổi thực hành.'
        result = evaluate('Điều kiện đăng ký buổi thực tập là gì?', [(quote, '7', quote)])
        self.assertEqual(result.payload, quote)
        self.assertTrue(result.signals['chunk_reports'][0]['answer_expanded_to_quote'])
        self.assertTrue(result.signals['review_required'])
        self.assertEqual(result.signals['inspection_calls'], 1)

    def test_conditions_preserve_negation_and_do_not_join_quotes(self):
        quote = 'Không có hồ sơ thiếu và đã nộp phí.'
        result = evaluate('What are the conditions?', [(quote, 'đã nộp phí', quote)])
        self.assertEqual(result.payload, quote)
        bad = evaluate('Điều kiện?', [('Điểm ≥ 7. Có 3 buổi thực hành.', '7', 'Điểm ≥ 7 và có 3 buổi thực hành.')])
        self.assertEqual(bad.payload, NO_INFORMATION)
        self.assertEqual(bad.signals['chunk_reports'][0]['status'], 'ungrounded_proposal')

    def test_overlong_condition_statement_is_not_silently_truncated(self):
        quote = 'Điểm ≥ 7 và ' + 'đã hoàn tất thực hành ' * 11
        result = evaluate('Điều kiện tham gia?', [(quote, '7', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['chunk_reports'][0]['status'], 'condition_statement_exceeds_answer_budget')

    def test_actor_question_excludes_different_relation(self):
        a = 'Ban A phê duyệt lịch sử dụng phòng.'
        b = 'Ban B phổ biến lịch sử dụng phòng.'
        result = evaluate('Đơn vị nào phê duyệt lịch sử dụng phòng?', [(a, 'Ban A', a), (b, 'Ban B', b)])
        self.assertEqual(result.payload, 'Ban A')
        self.assertEqual(result.signals['chunk_reports'][1]['status'], 'question_relation_not_supported')

    def test_relation_and_answer_in_different_sentences_are_not_support(self):
        quote = 'Ban A tiếp nhận giấy tờ. Ban B phê duyệt lịch sử dụng phòng.'
        result = evaluate('Đơn vị nào phê duyệt lịch sử dụng phòng?', [(quote, 'Ban A', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['chunk_reports'][0]['status'], 'question_relation_not_supported')

    def test_same_predicate_with_wrong_object_does_not_answer(self):
        quote = 'Office A approves equipment purchases.'
        result = evaluate('Who approves room bookings?', [(quote, 'Office A', quote)])
        self.assertEqual(result.payload, NO_INFORMATION)

    def test_conflicts_for_matching_relation_still_refuse(self):
        a = 'Ban A phê duyệt lịch sử dụng phòng.'
        b = 'Ban B phê duyệt lịch sử dụng phòng.'
        result = evaluate('Đơn vị nào phê duyệt lịch sử dụng phòng?', [(a, 'Ban A', a), (b, 'Ban B', b)])
        self.assertEqual(result.payload, NO_INFORMATION)
        self.assertEqual(result.signals['reason'], 'conflicting_extractive_answers')

    def test_unknown_question_syntax_is_not_claimed_as_relation_verified(self):
        self.assertIsNone(actor_relation_support('Phòng nào mở cửa sớm nhất?', 'A', 'Phòng A mở cửa sớm.'))
        quote = 'Ban A quản lý phòng thực hành.'
        result = evaluate('Phòng thực hành có gì?', [(quote, 'Ban A', quote)])
        self.assertEqual(result.signals['chunk_reports'][0]['actor_relation_check'], 'unchecked')


if __name__ == '__main__':
    unittest.main()

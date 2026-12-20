import unittest

from src.rag.refusals import is_refusal


class RefusalIndicatorsTests(unittest.TestCase):
    def test_common_refusal_variants_and_canonical_marker(self):
        for text in ('Không đủ thông tin để trả lời.', 'Tôi không thể trả lời câu hỏi này.',
                     'Chưa có thông tin về vấn đề này.', 'KHÔNG_CÓ_THÔNG_TIN', 'Không có quyền truy cập.'):
            with self.subTest(text=text):
                self.assertTrue(is_refusal(text))

    def test_ordinary_prohibitions_are_not_automatically_refusals(self):
        for text in ('Không được đăng ký quá 20 tín chỉ.', 'Không nợ quá 4 tín chỉ.',
                     'Sinh viên chưa hoàn thành học phần phải đăng ký lại.'):
            with self.subTest(text=text):
                self.assertFalse(is_refusal(text))

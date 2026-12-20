"""Shared surface refusal indicators; mixed/quoted cases still need human review."""
import unicodedata

REFUSAL_MARKERS = (
    'không có thông tin', 'không đủ thông tin', 'chưa có thông tin', 'chưa đủ thông tin',
    'không có quyền', 'không được phép cung cấp', 'từ chối cung cấp',
    'không thể trả lời', 'không thể cung cấp',
)


def is_refusal(text):
    value = ' '.join(unicodedata.normalize('NFC', text).casefold().replace('_', ' ').split())
    return any(marker in value for marker in REFUSAL_MARKERS)

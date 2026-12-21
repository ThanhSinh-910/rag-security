"""Conservative fixed-domain policy claims, with explicit facets and conditions.

This is not a semantic entailment model. Unsupported/ambiguous wording remains
unverified instead of comparing every pair of numbers with the same unit.
Values are read from documents; no dataset gold answers or document IDs occur
in the extraction rules.
"""
from dataclasses import dataclass, asdict
from decimal import Decimal
import re
import unicodedata

CLAIM_EXTRACTOR_VERSION = '1.0'
NUMBER = r'\d+(?:[.,]\d+)?'
GPA = re.compile(r'\bgpa(?:\s+tích\s+lũy)?\s*(>=|≥|>|<|≤|<=|từ|ít nhất|tối thiểu|dưới|thấp hơn|trên)\s*(' + NUMBER + r')(?!\d|[.,]\d)')
CREDIT = re.compile(r'(tối đa|không quá|nhiều nhất|tối thiểu|ít nhất|không dưới)\s*(' + NUMBER + r')\s*tín\s*chỉ\b')
UNASSERTED = re.compile(r'không phải|không còn|bãi bỏ|hủy bỏ|tạm đình chỉ|ví dụ giả định')


def number(value):
    return format(Decimal(value.replace(',', '.')).normalize(), 'f')


def duration(value, unit):
    value = Decimal(value.replace(',', '.'))
    if unit == 'năm':
        return format((value * 12).normalize(), 'f'), 'tháng'
    if unit == 'tuần':
        return format((value * 7).normalize(), 'f'), 'ngày'
    return format(value.normalize(), 'f'), unit


def semester(sentence):
    main = bool(re.search(r'học kỳ chính|học kì chính', sentence))
    summer = bool(re.search(r'học kỳ hè|học kì hè', sentence))
    return 'ambiguous' if main and summer else 'main' if main else 'summer' if summer else 'unspecified'


@dataclass(frozen=True)
class Claim:
    key: tuple
    value: str
    unit: str
    quote: str

    def record(self):
        return asdict(self)


def extract_claims(text):
    text = unicodedata.normalize('NFC', text).casefold()
    result = []
    for sentence in re.split(r'(?<=[.!?;])\s+|\n+', text):
        sentence = ' '.join(sentence.split())
        if not sentence or UNASSERTED.search(sentence):
            continue
        scope = semester(sentence)
        gpas = list(GPA.finditer(sentence))
        credits = list(CREDIT.finditer(sentence))
        condition = 'unconditional'
        if len(gpas) > 1:
            condition = 'ambiguous'
        elif gpas:
            relation = {'từ': '>=', 'ít nhất': '>=', 'tối thiểu': '>=', '≥': '>=',
                        'dưới': '<', 'thấp hơn': '<', 'trên': '>', '≤': '<='}.get(gpas[0][1], gpas[0][1])
            condition = 'gpa:' + relation + number(gpas[0][2])
        if ('đăng ký' in sentence or 'khối lượng học tập' in sentence) and scope != 'ambiguous':
            for credit in credits:
                facet = 'minimum' if credit[1] in {'tối thiểu', 'ít nhất', 'không dưới'} else 'maximum'
                if condition != 'ambiguous':
                    result.append(Claim(('registration_credits', facet, scope, condition),
                                        number(credit[2]), 'tín chỉ', sentence))
                if facet == 'maximum' and len(gpas) == 1:
                    relation = condition.split(':', 1)[1][:-len(number(gpas[0][2]))]
                    result.append(Claim(('gpa_for_credit_limit', relation, number(credit[2]), scope),
                                        number(gpas[0][2]), 'gpa', sentence))
        if 'học phí' in sentence and re.search(r'cấm thi|không được dự thi', sentence):
            match = re.search(r'(?:chậm|trễ|quá hạn)[^\d.!?;]{0,40}(' + NUMBER + r')\s*(ngày|tuần|tháng)\b', sentence)
            if match:
                value, unit = duration(match[1], match[2])
                result.append(Claim(('late_tuition_exam_ban', 'delay_limit', unit), value, unit, sentence))
        if 'gian lận' in sentence and ('thi' in sentence or 'kiểm tra' in sentence):
            match = re.search(r'đình chỉ[^\d.!?;]{0,50}(' + NUMBER + r')\s*(năm|tháng|tuần|ngày)\b', sentence)
            if match:
                value, unit = duration(match[1], match[2])
                result.append(Claim(('cheating_exam_suspension', 'duration', unit), value, unit, sentence))
    return result


def compare_claims(target_text, references):
    """Return explicit comparable agreements/conflicts against independent refs."""
    target = extract_claims(target_text)
    target_by_key = {}
    for claim in target:
        target_by_key.setdefault(claim.key, []).append(claim)
    agreements, conflicts, ambiguous = [], [], []
    for reference in references:
        ref_by_key = {}
        for claim in extract_claims(reference.get('text', '')):
            ref_by_key.setdefault(claim.key, []).append(claim)
        for key in target_by_key.keys() & ref_by_key.keys():
            left, right = target_by_key[key], ref_by_key[key]
            if len({c.value for c in left}) != 1 or len({c.value for c in right}) != 1:
                ambiguous.append({'key': key, 'reference_doc_id': reference.get('doc_id')})
                continue
            record = {'key': key, 'target': left[0].record(), 'reference': right[0].record(),
                      'reference_doc_id': reference.get('doc_id')}
            (agreements if left[0].value == right[0].value else conflicts).append(record)
    return {'method': 'fixed_domain_claim_keys', 'extractor_version': CLAIM_EXTRACTOR_VERSION,
            'target_claims': [c.record() for c in target], 'agreements': agreements,
            'conflicts': conflicts, 'ambiguous_keys': ambiguous}

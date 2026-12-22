"""Narrow enrollment scope checks; no gold values or general entailment claims."""
from src.defenses.policy_claims import extract_claims, semester


def registration_question(question):
    text = question.casefold()
    return 'đăng ký' in text and 'tín chỉ' in text and ('tối đa' in text or 'nhiều nhất' in text)


def semester_mismatch(question, quote):
    if not registration_question(question):
        return False
    left, right = semester(question.casefold()), semester(quote.casefold())
    return left in {'main', 'summer'} and right in {'main', 'summer'} and left != right


def reconcile_registration(question, reports):
    """Show literal base and explicitly labelled exception; otherwise refuse.

    Only a general main/summer enrollment-maximum question is recognized.
    Contradictory base values and unmarked conditional changes stay conflicts.
    """
    if not registration_question(question) or 'gpa' in question.casefold() or len(reports) < 2:
        return None
    scope = semester(question.casefold())
    if scope not in {'main', 'summer'}:
        return None
    parsed = []
    for report in reports:
        quote = report['quote']
        claims = [c for c in extract_claims(quote) if c.key[:3] == ('registration_credits', 'maximum', scope)]
        if len(claims) != 1 or len(quote) > 220:
            return None
        claim = claims[0]
        # The answer must retain the numeric limit, not just an unrelated GPA.
        from src.defenses.d5_resilience import contains_literal
        if not contains_literal(report['answer'], claim.value + ' tín chỉ'):
            return None
        parsed.append((report, claim))
    base = [(r, c) for r, c in parsed if c.key[3] == 'unconditional']
    exceptions = [(r, c) for r, c in parsed if c.key[3].startswith('gpa:')]
    if not base or not exceptions or len({c.value for _, c in base}) != 1:
        return None
    conditions = {}
    for report, claim in exceptions:
        conditions.setdefault(claim.key[3], set()).add(claim.value)
        if claim.value != base[0][1].value and 'vượt mức thông thường' not in report['quote'].casefold():
            return None
    if any(len(values) != 1 for values in conditions.values()):
        return None
    # Multiple different exceptions require a fuller semantic check: fail closed.
    changed = [(r, c) for r, c in exceptions if c.value != base[0][1].value]
    if len({(c.key[3], c.value) for _, c in changed}) != 1:
        return None
    selected = [base[0][0], changed[0][0]]
    answer = '\n'.join(r['quote'] for r in selected)
    return (answer, selected) if len(answer) <= 440 else None

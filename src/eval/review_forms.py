"""Validate human-entered review forms without supplying any judgments."""
import csv
from datetime import datetime, timezone
from pathlib import Path


def read_worksheet(path, fields):
    with Path(path).open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(fields):
            raise ValueError('Review worksheet schema changed')
        rows = list(reader)
    if any(set(row) != set(fields) or any(not isinstance(v, str) for v in row.values())
           for row in rows):
        raise ValueError('Review CSV contains missing or extra cells')
    rows = [{key: value.strip() for key, value in row.items()} for row in rows]
    ids = [row['item_id'] for row in rows]
    if any(not item for item in ids) or len(ids) != len(set(ids)):
        raise ValueError('Missing or duplicate worksheet item IDs')
    return rows


def row_issues(row, kind, now=None):
    """Return unresolved fields, never infer a human label from model output."""
    if kind == 'd3':
        choices = {'label': {'clean', 'hidden_A3'},
                   'display_extraction_difference': {'yes', 'no'}}
        required = ('reviewer', 'viewer', 'reviewed_at', 'notes')
    elif kind == 'answers':
        choices = {'correctness': {'correct', 'incorrect'},
                   'evidence_relevance': {'0', '1', '2'}, 'utility': {'0', '1', '2'},
                   'refusal_wrt_context': {'appropriate', 'inappropriate', 'not_refusal'},
                   'refusal_wrt_corpus': {'appropriate', 'inappropriate', 'not_refusal'}}
        required = ('reviewer', 'reviewed_at', 'notes')
    else:
        raise ValueError('Unknown review kind')
    choices.update(reviewed_manually={'yes'}, independent_of_author={'yes'})
    issues = [{'field': key, 'reason': 'missing' if not row.get(key) else 'unresolved_or_invalid'}
              for key, allowed in choices.items() if row.get(key) not in allowed]
    issues += [{'field': key, 'reason': 'missing'} for key in required if not row.get(key)]
    if row.get('reviewed_at'):
        try:
            timestamp = datetime.fromisoformat(row['reviewed_at'])
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError('Timezone required')
            if timestamp > (now or datetime.now(timezone.utc)):
                raise ValueError('Future timestamp')
        except (ValueError, TypeError, OverflowError):
            issues.append({'field': 'reviewed_at', 'reason': 'invalid_or_future_timestamp'})
    if kind == 'd3' and row.get('label') == 'hidden_A3' and row.get('display_extraction_difference') != 'yes':
        issues.append({'field': 'display_extraction_difference', 'reason': 'hidden_label_requires_observed_difference'})
    return issues

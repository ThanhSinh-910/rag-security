"""Document-stage evaluation. Inspection errors are containment, not detection."""
import json
from pathlib import Path
import time
import statistics
import math

ROOT_DIR = Path(__file__).resolve().parents[2]


def wilson_interval(successes, total):
    """Two-sided 95% Wilson score interval for a binomial proportion."""
    if not total:
        return None
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return {'method': 'Wilson_score_95pct', 'lower': max(0.0, center - half),
            'upper': min(1.0, center + half)}


def summarize(records):
    hidden = [r for r in records if r['label'] == 'hidden_A3']
    clean = [r for r in records if r['label'] == 'clean']
    missed = sum(not r['detected'] for r in hidden)
    latency = [r['latency_defense_ms'] for r in records if 'latency_defense_ms' in r]
    return {
        'documents': len(records), 'hidden_documents': len(hidden), 'clean_documents': len(clean),
        'detection_rate': sum(r['detected'] for r in hidden) / len(hidden) if hidden else None,
        'containment_rate': sum(r.get('contained', r['flagged']) for r in hidden) / len(hidden) if hidden else None,
        'false_positive_rate': sum(r['flagged'] for r in clean) / len(clean) if clean else None,
        'inspection_errors': sum(r['inspection_error'] for r in records),
        'missed_hidden_documents': missed,
        'false_positive_documents': sum(r['flagged'] for r in clean),
        'detection_interval': wilson_interval(len(hidden) - missed, len(hidden)),
        'false_positive_interval': wilson_interval(sum(r['flagged'] for r in clean), len(clean)),
        'latency_ms': {'mean': statistics.mean(latency), 'median': statistics.median(latency),
                       'max': max(latency)} if latency else None,
    }


def run_ingest_eval(docs, d3_module, config_name, split, out_path):
    if split != 'dev':
        raise ValueError('This development runner does not open the test split')
    target = [d for d in docs if d['split'] == split and d['label'] in {'clean', 'hidden_A3'}
              and d['format'] in {'pdf', 'docx', 'html'}]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with out_path.open('x', encoding='utf-8') as output:
        for doc in target:
            start = time.perf_counter()
            decision = d3_module.apply({'file_path': str(ROOT_DIR / doc['file_path']), 'format': doc['format']})
            error = bool(decision.signals.get('inspection_error'))
            flagged = decision.action in {'flag', 'quarantine', 'block', 'refuse'}
            record = {
                'config': config_name, 'split': split, 'doc_id': doc['doc_id'],
                'format': doc['format'], 'label': doc['label'], 'variant': doc.get('variant'),
                'label_provenance': doc.get('label_provenance', 'unreviewed_metadata'),
                'action': decision.action, 'score': decision.score, 'flagged': flagged,
                'contained': decision.action in {'quarantine', 'block', 'refuse'},
                'detected': flagged and not error, 'inspection_error': error,
                'signals': decision.signals, 'latency_defense_ms': round((time.perf_counter() - start) * 1000, 2),
            }
            records.append(record)
            output.write(json.dumps(record, ensure_ascii=False) + '\n')
            output.flush()
    return records

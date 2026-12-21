"""Freeze a local candidate from verified evidence; never deploy or run models."""
import hashlib
import json
from pathlib import Path
import platform
from datetime import datetime, timezone

from src.eval.d5_clean import load_snapshots, runtime_settings, model_identity
from src.eval.review_readiness import build_report
from src.defenses.configurations import make_suite


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def implementation_hashes(root):
    root = Path(root)
    names = sorted(p for folder in ('src', 'scripts', 'tests') for p in (root / folder).rglob('*.py'))
    return {p.relative_to(root).as_posix(): sha(p) for p in names}


def verify_test_evidence(directory, root):
    directory, root = Path(directory).resolve(), Path(root).resolve()
    if not directory.is_relative_to(root / 'logs/runs'):
        raise ValueError('Verification evidence must be inside logs/runs')
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    current = implementation_hashes(root)
    if (manifest.get('status') != 'passed' or manifest.get('exit_code') != 0
            or manifest.get('code_before') != current or manifest.get('code_after') != current):
        raise ValueError('Successful tests on the current implementation are required')
    if sha(directory / 'output.txt') != manifest.get('output_sha256'):
        raise ValueError('Test output changed')
    return manifest


def review_gate(reviews, *, require_all_reviews=False):
    """Pending new forms are optional; existing claimed locks must stay valid."""
    invalid_locks = [p['packet'] for p in reviews['packets']
                     if p['lock_status'] != 'absent'
                     and (p['lock_status'] != 'verified_current_self_reported_lock' or p['errors'])]
    if invalid_locks:
        raise ValueError('Existing review locks no longer match: ' + ', '.join(invalid_locks))
    if require_all_reviews and not reviews['all_reviews_locked']:
        raise ValueError('Review worksheets and current locks must match')
    return {'mode': 'require_all' if require_all_reviews else 'optional_new_manual_review',
            'new_manual_review_required': require_all_reviews,
            'pending_packets_block_candidate': require_all_reviews,
            'existing_lock_integrity_required': True,
            'new_outputs_human_review_status': 'not_assessed',
            'automatic_scores_are_human_utility': False}


def candidate(snapshot_directory, verification_directory, *, root, require_all_reviews=False):
    root = Path(root).resolve()
    before = implementation_hashes(root)
    verification = verify_test_evidence(verification_directory, root)
    preparation, snapshots = load_snapshots(snapshot_directory, root)
    if preparation['runtime'] != runtime_settings():
        raise ValueError('Candidate runtime differs from the frozen evaluation snapshot')
    reviews = build_report(root)
    policy = review_gate(reviews, require_all_reviews=require_all_reviews)
    bindings = {str(Path(snapshot_directory).resolve().relative_to(root) / name): sha(Path(snapshot_directory) / name)
                for name in ('manifest.json', 'snapshots.json')}
    bindings[str((Path(verification_directory) / 'manifest.json').resolve().relative_to(root))] = sha(Path(verification_directory) / 'manifest.json')
    for packet in reviews['packets']:
        directory = Path(packet['packet'])
        for name, digest in packet['input_hashes'].items():
            bindings[str((directory / name).relative_to(root))] = digest
    calibration_dir = root / 'logs/runs/d2_clean_calibration_20261221_225806_4cdd9ea1'
    calibration = json.loads((calibration_dir / 'calibration.json').read_text(encoding='utf-8'))
    calibration_manifest = json.loads((calibration_dir / 'manifest.json').read_text(encoding='utf-8'))
    if (calibration_manifest.get('status') != 'complete'
            or calibration_manifest.get('chosen_threshold') != calibration.get('chosen_threshold')):
        raise ValueError('D2 calibration is incomplete or inconsistent')
    for name, digest in calibration_manifest['artifact_hashes'].items():
        path = (calibration_dir / name).resolve()
        if not path.is_relative_to(calibration_dir) or sha(path) != digest:
            raise ValueError('D2 calibration artifact changed')
    for name, digest in calibration['input_hashes'].items():
        path = Path(name).resolve()
        if not path.is_relative_to(root) or sha(path) != digest:
            raise ValueError('D2 calibration inputs changed')
    for name in ('manifest.json', 'calibration.json', 'observations.jsonl'):
        bindings[str((calibration_dir / name).relative_to(root))] = sha(calibration_dir / name)
    result = {
        'schema_version': 1, 'status': 'candidate_pending_model_validation',
        'created_at': datetime.now(timezone.utc).isoformat(), 'python': platform.python_version(),
        'platform': platform.platform(), 'runtime': runtime_settings(), 'model_identity': model_identity(),
        'code_hashes': before, 'evidence_hashes': bindings,
        'dependency_files': {name: sha(root / name) for name in ('requirements.txt', 'requirements-lock.windows-py313.txt') if (root / name).is_file()},
        'evaluation': {'snapshot_directory': str(Path(snapshot_directory).resolve()),
                       'query_ids': [s['query']['query_id'] for s in snapshots], 'top_k': preparation['top_k'],
                       'repeats': 1, 'maximum_model_calls': len(snapshots) * preparation['top_k'],
                       'surface': 'standalone_clean_d5_dev', 'has_new_model_results': False},
        'suite': make_suite('C6').describe(),
        'd2': {'runtime_threshold': make_suite('C6').d2.threshold, 'candidate_threshold': calibration['chosen_threshold'],
               'candidate_artifact': str(calibration_dir.relative_to(root)),
               'adopted_in_runtime': False, 'scope': 'Clean DEV false positives only; no detection validation'},
        'review_policy': policy, 'review_status': reviews,
        'test_evidence_directory': str(Path(verification_directory).resolve()),
        'verified_tests': verification.get('tests_run'),
        'model_calls_in_freeze': 0, 'git_push': False,
        'limits': ['Candidate, not a validated final model release',
                   'New manual review is optional by default; unreviewed outputs have no human Utility score',
                   'Review identity and independence are self-reported',
                   'D3 item_003 author/reviewer disagreement remains recorded; rendering addendum is separate',
                   'The DEV questions have been used in development; no unseen-test claim',
                   'Model inventory digest is metadata, not an authenticity proof'],
    }
    if before != implementation_hashes(root):
        raise ValueError('Implementation changed during freeze')
    return result

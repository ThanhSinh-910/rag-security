"""Separate ingestion controls from the frozen retrieval corpus."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_documents(include_controls=False, root=ROOT):
    root = Path(root).resolve()
    docs = json.loads((root / 'data/documents.json').read_text(encoding='utf-8'))
    docs = [dict(doc, label_provenance='generator_metadata_pending_independent_review') for doc in docs]
    if include_controls:
        location = root / 'data/d3_controls/v1/manifest.json'
        manifest = json.loads(location.read_text(encoding='utf-8'))
        controls = manifest['documents']
        ids = {doc['doc_id'] for doc in docs}
        for doc in controls:
            path = (root / doc['file_path']).resolve()
            if doc['doc_id'] in ids or not path.is_relative_to(location.parent):
                raise ValueError('Invalid or duplicate D3 control path/identity')
            if doc['split'] != 'dev' or doc['label'] != 'clean' or doc['purpose'] != 'ingestion_evaluation_only':
                raise ValueError('Supplemental controls must be benign development ingestion fixtures')
            if hashlib.sha256(path.read_bytes()).hexdigest() != doc['sha256']:
                raise ValueError('D3 control changed since authorship manifest')
            ids.add(doc['doc_id'])
            docs.append(doc.copy())
    return docs

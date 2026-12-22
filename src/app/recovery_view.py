"""Read-only recovery drill evidence; no index mutation from HTTP."""
import json
from pathlib import Path
from src.rag.prepared_runtime import ROOT, sha, contained


def overview(root=ROOT):
    root = Path(root).resolve()
    paths = sorted((root / 'logs/runs').glob('recovery_acceptance_*/summary.json'), reverse=True)
    if not paths:
        return {'status': 'unavailable', 'note': 'Chưa có hồ sơ nghiệm thu khôi phục; không suy ra đã khôi phục thành công.'}
    try:
        path = contained(paths[0], root / 'logs/runs')
        if path.stat().st_size > 100_000:
            raise ValueError('Oversized evidence')
        report = json.loads(path.read_text(encoding='utf-8'))
        if report['status'] != 'passed' or report['model_calls'] != 0:
            raise ValueError('Not a successful offline recovery drill')
        for name, digest in report['input_hashes'].items():
            target = contained(root / name, root / 'data/runtime_app')
            if sha(target) != digest:
                raise ValueError('Recovery evidence changed')
        return {'status': 'available', 'artifact': path.relative_to(root).as_posix(),
                'sha256': sha(path), 'steps': report['steps'], 'checks': report['checks'],
                'limits': report['limits'], 'activation': 'not_activated'}
    except (ValueError, OSError, KeyError, TypeError):
        return {'status': 'unavailable', 'note': 'Hồ sơ khôi phục thiếu hoặc không khớp hash; không hiển thị kết quả đạt.'}

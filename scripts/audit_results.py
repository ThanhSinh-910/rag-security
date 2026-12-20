"""Inventory evidence without calling Ollama, embedding or changing old logs."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.eval.results_audit import save_inventory, sha

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-directory', type=Path,
                        help='Optional local directory containing the six PDFs and group plans')
    args = parser.parse_args()
    directory = save_inventory()
    if args.source_directory:
        names = ['1.2026.findings-emnlp.241.pdf', '2.usenixsecurity25-zou-poisonedrag.pdf',
                 '3.1-s2.0-S0957417426033695-main.pdf', '4.2026.findings-acl.899.pdf',
                 '5.electronics-15-05229.pdf', '6.s44163-026-01726-x.pdf',
                 'Ke_hoach_20_ngay_V7.2.docx', 'Kich_ban_V7.2_khop_ke_hoach_5_cap.docx',
                 'Ngày 8 -12.pdf']
        sources = []
        for name in names:
            path = args.source_directory / name
            item = {'name': name, 'path': str(path.resolve()), 'available': path.is_file()}
            if path.is_file():
                item.update(sha256=sha(path), bytes=path.stat().st_size)
                if path.suffix == '.pdf':
                    import pymupdf
                    with pymupdf.open(path) as document:
                        item['pages'] = len(document)
            sources.append(item)
        (directory / 'source_catalog.json').write_text(json.dumps(
            {'scope': 'Local supplied copies, not independent publisher authenticity verification',
             'sources': sources}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(directory)

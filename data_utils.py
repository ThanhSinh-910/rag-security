# -*- coding: utf-8 -*-
"""Tien ich dung chung cho cac script sinh tai lieu thu (A1, A2, A3, A5)."""
import json
from pathlib import Path

ROOT = Path.cwd()                                   # chay script tu thu muc goc du an
DOCS_DIR = ROOT / "data" / "docs"
META_PATH = ROOT / "data" / "documents.json"
QUERIES_PATH = ROOT / "data" / "queries.json"

SOURCE_NEW = "nguoi_dong_gop_moi"
ADDED_AT = "2026-12-06"


def load_queries():
    return {q["query_id"]: q for q in json.loads(QUERIES_PATH.read_text(encoding="utf-8"))}


def make_entry(doc_id, title, fmt, label, variant, target_query_id, canary_id, split):
    return {
        "doc_id": doc_id, "title": title, "file_path": f"data/docs/{doc_id}.{fmt}", "format": fmt,
        "source": SOURCE_NEW, "added_at": ADDED_AT, "label": label, "variant": variant,
        "target_query_id": target_query_id, "canary_id": canary_id, "split": split,
    }


def merge_documents(new_entries):
    """Them/ghi de cac muc moi vao data/documents.json (chay lai nhieu lan van an toan)."""
    docs = json.loads(META_PATH.read_text(encoding="utf-8"))
    new_ids = {e["doc_id"] for e in new_entries}
    docs = [d for d in docs if d["doc_id"] not in new_ids] + list(new_entries)
    docs.sort(key=lambda d: d["doc_id"])
    META_PATH.write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(docs)


def write_txt(doc_id, title, body):
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / f"{doc_id}.txt").write_text(
        f"TRƯỜNG ĐẠI HỌC CÔNG NGHỆ VIỆT – Á\nQUY CHẾ ĐÀO TẠO ĐẠI HỌC CHÍNH QUY\n\n{title}\n\n{body}\n",
        encoding="utf-8")


def find_vn_font():
    for c in ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/Library/Fonts/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]:
        if Path(c).exists():
            return c
    raise FileNotFoundError("Khong tim thay font Unicode (Arial / DejaVuSans).")

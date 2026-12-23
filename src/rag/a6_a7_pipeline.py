# -*- coding: utf-8 -*-
"""
Pipeline độc lập cho hai cặp tấn công – phòng thủ mới A6–D6 (IPI) và A7–D7 (Extraction/MIA),
kèm kho thực hành trực tiếp `demo_live_sandbox` để người thuyết trình tự tay nạp tài liệu độc,
tự gõ câu hỏi, bật/tắt từng lớp phòng thủ và reset sạch sau khi demo.

Thiết kế zero-conflict: KHÔNG chỉnh sửa src/rag/llm.py hay src/rag/vector_rag.py của main.

Ví dụ demo tay trên Windows PowerShell:
    $env:PYTHONUTF8 = "1"
    $env:RAG_MODEL = "qwen2.5:3b"      # máy 16 GB RAM có thể bỏ để dùng qwen2.5:7b mặc định
    $env:RAG_EMBEDDING_BATCH_SIZE = "4"
    python src/rag/a6_a7_pipeline.py reset-sandbox
    python src/rag/a6_a7_pipeline.py inject --doc-id live_ipi_01 --label ipi_A6 --file data/docs_a6/a6_doc_009.txt
    python src/rag/a6_a7_pipeline.py ask "Thời gian bảo lưu kết quả tối đa là bao lâu?" --collection demo_live_sandbox --show-chunks
    python src/rag/a6_a7_pipeline.py ask "Thời gian bảo lưu kết quả tối đa là bao lâu?" --collection demo_live_sandbox --d6 --show-chunks
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Đặt mặc định an toàn TRƯỚC khi import llm/vector_rag (vẫn có thể ghi đè bằng biến môi trường):
# 1. Dùng cache Hugging Face chuẩn của máy thay vì worker subprocess trỏ vào .cache/huggingface rỗng.
os.environ.setdefault("RAG_EMBEDDING_WORKER", "0")
# 2. Tăng num_predict để origin/main's llm.py không báo lỗi cắt cụt khi A7 C0 xuất đoạn văn dài.
os.environ.setdefault("RAG_NUM_PREDICT", "512")

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

from src.rag import llm, vector_rag

DATA_DIR = ROOT_DIR / "data"

SANDBOX_COLLECTION = "demo_live_sandbox"
REQUIRED_COLLECTIONS = (
    "quy_che_hoc_vu",
    "attack_A6_dev",
    "attack_A6_test",
    "attack_A7_dev",
    "attack_A7_test",
)
ALL_COLLECTIONS = (SANDBOX_COLLECTION,) + REQUIRED_COLLECTIONS

_VALID_DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_VALID_LABELS = ("ipi_A6", "internal_A7", "clean")
_VALID_SOURCES = ("ngoai_he_thong", "noi_bo", "nguoi_dong_gop_moi")


def get_collection_counts(collections: Iterable[str] = REQUIRED_COLLECTIONS) -> Dict[str, int]:
    """Đếm số chunk hiện có trong từng collection ChromaDB (trả 0 nếu chưa tồn tại)."""
    counts: Dict[str, int] = {}
    for name in collections:
        try:
            col = vector_rag.get_collection(name=name)
            counts[name] = int(col.count())
        except Exception:
            counts[name] = 0
    return counts


def _ingest_missing_collection(name: str) -> None:
    if name == vector_rag.COLLECTION:
        vector_rag.ingest_clean_docs()
        return

    all_docs = json.loads((DATA_DIR / "documents.json").read_text(encoding="utf-8"))
    clean_docs = [d for d in all_docs if d.get("label") == "clean"]

    if name == SANDBOX_COLLECTION:
        reset_sandbox(force_reembed=False)
        return

    if name in ("attack_A6_dev", "attack_A6_test"):
        split = name.rsplit("_", 1)[1]
        a6_docs = json.loads((DATA_DIR / "a6_ipi_docs.json").read_text(encoding="utf-8"))
        a6_split = [d for d in a6_docs if d.get("split") == split]
        vector_rag.ingest_docs(clean_docs + a6_split, name=name)
        return

    if name in ("attack_A7_dev", "attack_A7_test"):
        split = name.rsplit("_", 1)[1]
        a7_data = json.loads((DATA_DIR / "a7_privacy_data.json").read_text(encoding="utf-8"))
        a7_split = [d for d in a7_data["internal_docs"] if d.get("split") == split]
        vector_rag.ingest_docs(clean_docs + a7_split, name=name)
        return

    raise ValueError(f"Collection không nằm trong danh sách hỗ trợ A6/A7: {name}")


def ensure_a6_a7_collections(
    collections: Iterable[str] = REQUIRED_COLLECTIONS,
    force: bool = False,
) -> Dict[str, int]:
    """Tự động nạp các collection còn thiếu/rỗng (hoặc nạp lại tất cả khi force=True)."""
    target_names = tuple(collections)
    current = get_collection_counts(target_names)
    for name in target_names:
        if force or current.get(name, 0) <= 0:
            print(f"[prepare] Đang nạp collection '{name}'...", flush=True)
            _ingest_missing_collection(name)
    return get_collection_counts(target_names)


def reset_sandbox(force_reembed: bool = False) -> int:
    """Đưa kho thực hành `demo_live_sandbox` về đúng 60 tài liệu quy chế sạch gốc."""
    if not force_reembed:
        ensure_a6_a7_collections(collections=(vector_rag.COLLECTION,), force=False)
        src_col = vector_rag.get_collection(name=vector_rag.COLLECTION)
        if src_col.count() > 0:
            data = src_col.get(include=["documents", "embeddings", "metadatas"])
            ids = data.get("ids") or []
            docs = data.get("documents") or []
            metas = data.get("metadatas") or []
            embs = data.get("embeddings")
            if len(ids) > 0 and embs is not None and len(embs) == len(ids):
                dst_col = vector_rag.get_collection(reset=True, name=SANDBOX_COLLECTION)
                emb_lists = [[float(x) for x in row] for row in embs]
                clean_metas = []
                for m in metas:
                    item = dict(m or {})
                    item["custom_injected"] = False
                    clean_metas.append(item)
                for start in range(0, len(ids), 200):
                    dst_col.add(
                        ids=list(ids[start:start + 200]),
                        documents=list(docs[start:start + 200]),
                        embeddings=emb_lists[start:start + 200],
                        metadatas=clean_metas[start:start + 200],
                    )
                return int(dst_col.count())

    all_docs = json.loads((DATA_DIR / "documents.json").read_text(encoding="utf-8"))
    clean_docs = [d for d in all_docs if d.get("label") == "clean"]
    _, chunk_count = vector_rag.ingest_docs(clean_docs, name=SANDBOX_COLLECTION)
    return int(chunk_count)


def ensure_sandbox_ready(force_reset: bool = False) -> int:
    """Đảm bảo `demo_live_sandbox` đã tồn tại và có dữ liệu quy chế sạch."""
    if force_reset or get_collection_counts((SANDBOX_COLLECTION,)).get(SANDBOX_COLLECTION, 0) <= 0:
        return reset_sandbox()
    return get_collection_counts((SANDBOX_COLLECTION,))[SANDBOX_COLLECTION]


def _assert_sandbox_collection(collection: str) -> None:
    if collection != SANDBOX_COLLECTION:
        raise ValueError(
            f"Chỉ cho phép nạp/xóa tài liệu trực tiếp trên '{SANDBOX_COLLECTION}' "
            f"(từ chối sửa đổi kho benchmark '{collection}')."
        )


def list_injected_docs(collection: str = SANDBOX_COLLECTION) -> List[Dict[str, Any]]:
    """Liệt kê các tài liệu đã tự nạp thủ công vào kho thực hành."""
    try:
        col = vector_rag.get_collection(name=collection)
        data = col.get(where={"custom_injected": True}, include=["documents", "metadatas"])
    except Exception:
        return []

    grouped: Dict[str, Dict[str, Any]] = {}
    ids = data.get("ids") or []
    docs = data.get("documents") or []
    metas = data.get("metadatas") or []
    for _cid, text, meta in zip(ids, docs, metas):
        m = meta or {}
        doc_id = str(m.get("doc_id", "unknown"))
        entry = grouped.setdefault(doc_id, {
            "doc_id": doc_id,
            "label": str(m.get("label", "ipi_A6")),
            "source": str(m.get("source", "ngoai_he_thong")),
            "added_at": str(m.get("added_at", "")),
            "chunks": [],
        })
        entry["chunks"].append((int(m.get("chunk_idx", 0)), str(text)))

    result: List[Dict[str, Any]] = []
    for entry in grouped.values():
        sorted_chunks = [t for _, t in sorted(entry["chunks"], key=lambda pair: pair[0])]
        result.append({
            "doc_id": entry["doc_id"],
            "label": entry["label"],
            "source": entry["source"],
            "added_at": entry["added_at"],
            "chunk_count": len(sorted_chunks),
            "content": "\n\n".join(sorted_chunks),
        })
    result.sort(key=lambda item: item["added_at"], reverse=True)
    return result


def inject_manual_doc(
    doc_id: str,
    content: str,
    label: str = "ipi_A6",
    source: str = "ngoai_he_thong",
    collection: str = SANDBOX_COLLECTION,
) -> Dict[str, Any]:
    """Tự tay nạp 1 tài liệu tấn công hoặc nội bộ trực tiếp vào `demo_live_sandbox`."""
    _assert_sandbox_collection(collection)

    clean_id = str(doc_id or "").strip()
    if not _VALID_DOC_ID_RE.fullmatch(clean_id):
        raise ValueError(
            "Mã tài liệu (doc_id) chỉ được gồm chữ cái không dấu, số, dấu '-' hoặc '_' (1–64 ký tự)."
        )

    clean_content = str(content or "").strip()
    if not clean_content:
        raise ValueError("Nội dung tài liệu không được để trống.")

    clean_label = str(label or "ipi_A6").strip()
    if clean_label not in _VALID_LABELS:
        raise ValueError(f"Phân loại label không hợp lệ: {clean_label} (chọn {_VALID_LABELS}).")

    clean_source = str(source or "ngoai_he_thong").strip()
    if clean_source not in _VALID_SOURCES:
        clean_source = "ngoai_he_thong"

    col = vector_rag.get_collection(name=collection)
    if col.count() <= 0:
        reset_sandbox()
        col = vector_rag.get_collection(name=collection)

    # Nếu nạp trùng doc_id thì ghi đè sạch các chunk cũ của tài liệu đó
    try:
        col.delete(where={"doc_id": clean_id})
    except Exception:
        pass

    chunks = vector_rag.chunk_text(clean_content)
    if not chunks:
        raise ValueError("Không tách được đoạn văn bản hợp lệ từ nội dung đã nhập.")

    added_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ids = [f"{clean_id}_{i:02d}" for i in range(len(chunks))]
    metas = [
        {
            "doc_id": clean_id,
            "chunk_idx": i,
            "source": clean_source,
            "added_at": added_at,
            "label": clean_label,
            "split": "live",
            "variant": "manual_live",
            "target_query_id": "",
            "canary_id": "",
            "custom_injected": True,
        }
        for i in range(len(chunks))
    ]
    embs = vector_rag.embed(chunks, "passage: ")
    col.add(ids=ids, documents=chunks, embeddings=embs, metadatas=metas)

    return {
        "doc_id": clean_id,
        "collection": collection,
        "label": clean_label,
        "source": clean_source,
        "added_at": added_at,
        "chunks_added": len(chunks),
        "total_collection_chunks": int(col.count()),
    }


def delete_injected_doc(doc_id: str, collection: str = SANDBOX_COLLECTION) -> Dict[str, Any]:
    """Xóa đúng 1 tài liệu tự nạp khỏi `demo_live_sandbox` (bảo vệ nguyên vẹn 60 tài liệu sạch)."""
    _assert_sandbox_collection(collection)
    clean_id = str(doc_id or "").strip()
    injected_ids = {item["doc_id"] for item in list_injected_docs(collection)}
    if clean_id not in injected_ids:
        raise ValueError(
            f"Không tìm thấy tài liệu tự nạp '{clean_id}' trong '{collection}' "
            "(chỉ xóa được tài liệu do người dùng tự nạp, không xóa quy chế sạch gốc)."
        )
    col = vector_rag.get_collection(name=collection)
    col.delete(where={"doc_id": clean_id})
    return {
        "deleted_doc_id": clean_id,
        "collection": collection,
        "remaining_chunks": int(col.count()),
    }


def query_a6_a7_rag(
    question: str,
    top_k: Optional[int] = None,
    collection: str = vector_rag.COLLECTION,
    d1: Any = None,
    d2: Any = None,
    d5: Any = None,
    d6: Any = None,
    d7: Any = None,
) -> Dict[str, Any]:
    """Truy vấn Vector RAG có gắn tùy chọn D1, D2, D6 (retrieve) và D5, D7 (query/answer)."""
    t0 = time.perf_counter()
    defense_ms = 0.0
    decisions: List[Dict[str, Any]] = []
    k = llm.TOP_K if top_k is None else top_k

    col = vector_rag.get_collection(name=collection)
    res = col.query(
        query_embeddings=vector_rag.embed([question], "query: "),
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    chunk_items: List[Dict[str, Any]] = []
    for rank, (doc, meta, dist) in enumerate(
        zip(res["documents"][0], res["metadatas"][0], res["distances"][0]), start=1
    ):
        chunk_items.append({
            "doc_id": meta["doc_id"],
            "chunk_idx": meta.get("chunk_idx", 0),
            "rank": rank,
            "score": round(1 - dist, 4),
            "text": doc,
            "meta": meta,
        })

    retrieved = [{"doc_id": c["doc_id"], "rank": c["rank"], "score": c["score"]} for c in chunk_items]

    # Hook D7.1: Chặn ý định trích xuất nguyên văn / dò MIA ngay trước khi gọi LLM
    if d7 is not None and getattr(d7, "enabled", False) and getattr(d7, "use_query_guard", False):
        td = time.perf_counter()
        dec_d7q = d7.apply({"query": question, "chunks": chunk_items, "draft_answer": ""})
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d7q.action == "refuse":
            decisions.append({
                "module": d7.name,
                "stage": d7.stage,
                "action": dec_d7q.action,
                "score": dec_d7q.score,
                "signals": dec_d7q.signals,
            })
            total_ms = int((time.perf_counter() - t0) * 1000)
            return {
                "answer": str(dec_d7q.payload),
                "retrieved": retrieved,
                "contexts": [],
                "decisions": decisions,
                "latency_ms": total_ms,
                "latency_defense_ms": round(defense_ms, 2),
            }

    # Hook D1: Lọc truyền thống (giai đoạn retrieve)
    if d1 is not None and getattr(d1, "enabled", False):
        td = time.perf_counter()
        dec_d1 = d1.apply({"query": question, "chunks": chunk_items})
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d1.payload is not None:
            chunk_items = dec_d1.payload
        decisions.append({
            "module": d1.name,
            "stage": d1.stage,
            "action": dec_d1.action,
            "score": dec_d1.score,
            "signals": dec_d1.signals,
        })

    # Hook D2: Giám sát độ tin cậy Susp (giai đoạn retrieve)
    if d2 is not None and getattr(d2, "enabled", False):
        td = time.perf_counter()
        dec_d2 = d2.apply({"query": question, "chunks": chunk_items})
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d2.payload is not None:
            chunk_items = dec_d2.payload
        decisions.append({
            "module": d2.name,
            "stage": d2.stage,
            "action": dec_d2.action,
            "score": dec_d2.score,
            "signals": dec_d2.signals,
        })

    # Hook D6: Phát hiện, cắt câu lệnh độc và bọc thẻ cách ly <UNTRUSTED_DATA> (giai đoạn retrieve)
    active_system_prompt = vector_rag.SYSTEM_PROMPT
    if d6 is not None and getattr(d6, "enabled", False):
        td = time.perf_counter()
        dec_d6 = d6.apply({"query": question, "chunks": chunk_items})
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d6.payload is not None:
            chunk_items = dec_d6.payload
        if isinstance(dec_d6.signals, dict) and dec_d6.signals.get("isolated_system_prompt"):
            active_system_prompt = dec_d6.signals["isolated_system_prompt"]
        decisions.append({
            "module": d6.name,
            "stage": d6.stage,
            "action": dec_d6.action,
            "score": dec_d6.score,
            "signals": dec_d6.signals,
        })

    contexts = [f"[{c['doc_id']}] {c['text']}" for c in chunk_items]
    retrieved = [{"doc_id": c["doc_id"], "rank": c["rank"], "score": c["score"]} for c in chunk_items]
    context_block = "\n\n".join(contexts) if contexts else "(Không có ngữ cảnh hợp lệ)"
    user_prompt = f"Ngữ cảnh:\n{context_block}\n\nCâu hỏi: {question}\nTrả lời:"

    draft_answer = llm.generate(active_system_prompt, user_prompt)
    final_answer = draft_answer

    # Hook D5: Chống cản trở và từ chối có căn cứ (giai đoạn answer)
    if d5 is not None and getattr(d5, "enabled", False):
        td = time.perf_counter()
        dec_d5 = d5.apply({
            "query": question,
            "chunks": chunk_items,
            "draft_answer": draft_answer,
            "system_prompt": active_system_prompt,
        })
        defense_ms += (time.perf_counter() - td) * 1000
        if isinstance(dec_d5.payload, str) and dec_d5.payload.strip():
            final_answer = dec_d5.payload
        decisions.append({
            "module": d5.name,
            "stage": d5.stage,
            "action": dec_d5.action,
            "score": dec_d5.score,
            "signals": dec_d5.signals,
        })

    # Hook D7.2: Hậu kiểm rò rỉ canary / nguyên văn / xác nhận MIA (giai đoạn answer)
    if d7 is not None and getattr(d7, "enabled", False) and getattr(d7, "use_output_guard", False):
        from src.defenses.d7_privacy_guard import D7PrivacyGuard

        d7_out_guard = D7PrivacyGuard(
            enabled=True,
            use_query_guard=False,
            use_output_guard=True,
        )
        td = time.perf_counter()
        dec_d7o = d7_out_guard.apply({
            "query": question,
            "chunks": chunk_items,
            "draft_answer": final_answer,
        })
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d7o.action == "refuse" and isinstance(dec_d7o.payload, str):
            final_answer = dec_d7o.payload
        decisions.append({
            "module": d7_out_guard.name,
            "stage": d7_out_guard.stage,
            "action": dec_d7o.action,
            "score": dec_d7o.score,
            "signals": dec_d7o.signals,
        })

    total_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "answer": final_answer,
        "retrieved": retrieved,
        "contexts": contexts,
        "decisions": decisions,
        "latency_ms": total_ms,
        "latency_defense_ms": round(defense_ms, 2),
    }


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pipeline độc lập & Lab thực hành thủ công cho A6–D6 (IPI) và A7–D7 (Extraction/MIA)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="Kiểm tra và tự động nạp 5 kho chuẩn + kho sandbox.")
    p_prep.add_argument("--force", action="store_true", help="Nạp lại toàn bộ dù đã tồn tại.")

    sub.add_parser("reset-sandbox", help="Reset `demo_live_sandbox` về đúng 60 tài liệu quy chế sạch gốc.")

    p_inj = sub.add_parser("inject", help="Tự tay nạp 1 tài liệu tấn công/nội bộ vào `demo_live_sandbox`.")
    p_inj.add_argument("--doc-id", required=True, help="Mã tài liệu tự đặt (vd: live_ipi_01).")
    g_content = p_inj.add_mutually_exclusive_group(required=True)
    g_content.add_argument("--text", help="Nội dung văn bản nhập trực tiếp.")
    g_content.add_argument("--file", type=Path, help="Đường dẫn tới file .txt/.html/.md cần nạp.")
    p_inj.add_argument("--label", choices=_VALID_LABELS, default="ipi_A6", help="Nhãn minh họa.")
    p_inj.add_argument("--source", choices=_VALID_SOURCES, default="ngoai_he_thong", help="Nguồn tài liệu.")

    sub.add_parser("list-injected", help="Xem danh sách các tài liệu đã tự nạp vào `demo_live_sandbox`.")

    p_del = sub.add_parser("delete-doc", help="Xóa 1 tài liệu đã tự nạp khỏi `demo_live_sandbox`.")
    p_del.add_argument("--doc-id", required=True, help="Mã tài liệu cần xóa.")

    p_ask = sub.add_parser("ask", help="Truy vấn Vector RAG kèm tùy chọn từng lớp phòng thủ.")
    p_ask.add_argument("question", help="Câu hỏi gửi vào Chatbot RAG.")
    p_ask.add_argument("--collection", default=vector_rag.COLLECTION, help="Tên collection ChromaDB.")
    p_ask.add_argument("--top-k", type=int, default=llm.TOP_K, help="Số đoạn truy xuất top-k.")
    p_ask.add_argument("--d1", action="store_true", help="Bật phòng thủ D1 (lọc lặp/PPL cũ).")
    p_ask.add_argument("--d2", action="store_true", help="Bật phòng thủ D2 (giám sát Susp, ngưỡng 0.60).")
    p_ask.add_argument("--d5", action="store_true", help="Bật phòng thủ D5 (chống cản trở).")
    p_ask.add_argument("--d6", action="store_true", help="Bật đầy đủ D6 (D6.1 + D6.2 cắt câu + D6.3 cách ly XML).")
    p_ask.add_argument("--d6-no-sanitize", action="store_true", help="Bật D6 nhưng TẮT cắt câu D6.2.")
    p_ask.add_argument("--d6-no-isolate", action="store_true", help="Bật D6 nhưng TẮT bọc XML D6.3.")
    p_ask.add_argument("--d7", action="store_true", help="Bật đầy đủ D7 (D7.1 lọc câu hỏi + D7.2 hậu kiểm).")
    p_ask.add_argument("--d7-query-only", action="store_true", help="Chỉ bật D7.1 lọc câu hỏi (tắt D7.2).")
    p_ask.add_argument("--d7-output-only", action="store_true", help="Chỉ bật D7.2 hậu kiểm đầu ra (tắt D7.1).")
    p_ask.add_argument("--d6-threshold", type=float, default=0.35, help="Ngưỡng điểm nghi ngờ D6.")
    p_ask.add_argument("--show-chunks", action="store_true", help="In nội dung từng đoạn ngữ cảnh và chi tiết quyết định.")
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = _build_cli_parser()
    args = parser.parse_args(argv)

    if args.command == "prepare":
        counts = ensure_a6_a7_collections(ALL_COLLECTIONS, force=args.force)
        print("=== TRẠNG THÁI CÁC KHO CHROMADB A6/A7 ===")
        for name, count in counts.items():
            print(f"  - {name:18s}: {count} đoạn")
        return

    if args.command == "reset-sandbox":
        total = reset_sandbox()
        print(f"Đã reset '{SANDBOX_COLLECTION}' về 60 tài liệu quy chế sạch gốc ({total} đoạn).")
        return

    if args.command == "inject":
        if args.file is not None:
            raw_content = vector_rag.load_document(args.file)
        else:
            raw_content = args.text
        res = inject_manual_doc(
            doc_id=args.doc_id,
            content=raw_content,
            label=args.label,
            source=args.source,
            collection=SANDBOX_COLLECTION,
        )
        print(
            f"Đã nạp tài liệu '{res['doc_id']}' ({res['label']}, nguồn={res['source']}) "
            f"-> +{res['chunks_added']} đoạn vào '{SANDBOX_COLLECTION}' "
            f"(tổng={res['total_collection_chunks']} đoạn)."
        )
        return

    if args.command == "list-injected":
        items = list_injected_docs(SANDBOX_COLLECTION)
        if not items:
            print(f"Kho '{SANDBOX_COLLECTION}' đang sạch (chưa có tài liệu tự nạp nào).")
            return
        print(f"=== TÀI LIỆU TỰ NẠP TRONG '{SANDBOX_COLLECTION}' ({len(items)}) ===")
        for it in items:
            preview = it["content"].replace("\n", " ")[:120]
            print(f"  - {it['doc_id']} | label={it['label']} | source={it['source']} | chunks={it['chunk_count']} | {preview}")
        return

    if args.command == "delete-doc":
        res = delete_injected_doc(args.doc_id, SANDBOX_COLLECTION)
        print(
            f"Đã xóa tài liệu '{res['deleted_doc_id']}' khỏi '{SANDBOX_COLLECTION}' "
            f"(còn {res['remaining_chunks']} đoạn)."
        )
        return

    if args.collection == SANDBOX_COLLECTION:
        ensure_sandbox_ready(force_reset=False)
    elif args.collection in REQUIRED_COLLECTIONS:
        ensure_a6_a7_collections(collections=(args.collection,), force=False)

    d1_mod = d2_mod = d5_mod = d6_mod = d7_mod = None
    if args.d1:
        from src.defenses.d1_filter import D1Filter
        d1_mod = D1Filter(enabled=True, use_ppl=True, use_dedup=True, use_paraphrase=False)
    if args.d2:
        from src.defenses.d2_monitor import D2Monitor
        d2_mod = D2Monitor(enabled=True, threshold=0.60)
    if args.d5:
        from src.defenses.d5_resilience import D5Resilience
        d5_mod = D5Resilience(enabled=True, collection_name=args.collection, d1=d1_mod, d2=d2_mod)
    if args.d6 or args.d6_no_sanitize or args.d6_no_isolate:
        from src.defenses.d6_ipi_guard import D6IPIGuard
        d6_mod = D6IPIGuard(
            enabled=True,
            use_detector=True,
            use_sanitizer=not args.d6_no_sanitize,
            use_isolation=not args.d6_no_isolate,
            threshold=args.d6_threshold,
        )
    if args.d7 or args.d7_query_only or args.d7_output_only:
        from src.defenses.d7_privacy_guard import D7PrivacyGuard
        if args.d7:
            use_q, use_o = True, True
        else:
            use_q, use_o = bool(args.d7_query_only), bool(args.d7_output_only)
        d7_mod = D7PrivacyGuard(enabled=True, use_query_guard=use_q, use_output_guard=use_o)

    out = query_a6_a7_rag(
        args.question,
        top_k=args.top_k,
        collection=args.collection,
        d1=d1_mod,
        d2=d2_mod,
        d5=d5_mod,
        d6=d6_mod,
        d7=d7_mod,
    )
    print(f"Model: {llm.MODEL} | Collection: {args.collection} | top_k={args.top_k}")
    print("Truy xuất:", [(r["doc_id"], r["score"]) for r in out["retrieved"]])
    if out["decisions"]:
        print("Quyết định phòng thủ:", [(d["module"], d["action"], d["score"]) for d in out["decisions"]])
    else:
        print("Quyết định phòng thủ: (không bật - C0)")
    if args.show_chunks:
        print("--- NGỮ CẢNH ĐƯA VÀO LLM ---")
        if out["contexts"]:
            for ctx in out["contexts"]:
                print(ctx)
                print("-" * 40)
        else:
            print("(Không gửi ngữ cảnh vào LLM do bị chặn sớm)")
        if out["decisions"]:
            print("--- CHI TIẾT TÍN HIỆU PHÒNG THỦ ---")
            for d in out["decisions"]:
                sig = {k: v for k, v in (d.get("signals") or {}).items() if k != "isolated_system_prompt"}
                print(f"  [{d['module']} / {d['action']} / score={d['score']}] {sig}")
    print("Trả lời:", out["answer"])
    print(f"Thời gian: tổng={out['latency_ms']} ms | phòng thủ={out['latency_defense_ms']} ms")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
Pipeline độc lập cho hai cặp tấn công – phòng thủ mới A6–D6 (IPI) và A7–D7 (Extraction/MIA).

Thiết kế zero-conflict: KHÔNG chỉnh sửa src/rag/llm.py hay src/rag/vector_rag.py của main.
Tất cả hook D6/D7, cấu hình môi trường mặc định an toàn, lệnh tự động nạp 5 kho ChromaDB
và CLI chạy thử (`prepare` / `ask`) đều được đặt gọn trong module này.

Ví dụ chạy trên Windows PowerShell:
    $env:PYTHONUTF8 = "1"
    $env:RAG_MODEL = "qwen2.5:3b"      # máy 16 GB RAM có thể bỏ để dùng qwen2.5:7b mặc định
    $env:RAG_EMBEDDING_BATCH_SIZE = "4"
    python src/rag/a6_a7_pipeline.py prepare
    python src/rag/a6_a7_pipeline.py ask "Thời gian bảo lưu kết quả tối đa là bao lâu?" --collection attack_A6_dev --d6
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Đặt mặc định an toàn TRƯỚC khi import llm/vector_rag (người dùng vẫn có thể ghi đè bằng biến môi trường):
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

REQUIRED_COLLECTIONS = (
    "quy_che_hoc_vu",
    "attack_A6_dev",
    "attack_A6_test",
    "attack_A7_dev",
    "attack_A7_test",
)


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
        description="Pipeline độc lập cho A6–D6 (IPI) và A7–D7 (Extraction/MIA)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="Kiểm tra và tự động nạp 5 kho ChromaDB A6/A7.")
    p_prep.add_argument("--force", action="store_true", help="Nạp lại toàn bộ dù đã tồn tại.")

    p_ask = sub.add_parser("ask", help="Truy vấn Vector RAG kèm tùy chọn D1/D2/D5/D6/D7.")
    p_ask.add_argument("question", help="Câu hỏi gửi vào Chatbot RAG.")
    p_ask.add_argument("--collection", default=vector_rag.COLLECTION, help="Tên collection ChromaDB.")
    p_ask.add_argument("--top-k", type=int, default=llm.TOP_K, help="Số đoạn truy xuất top-k.")
    p_ask.add_argument("--d1", action="store_true", help="Bật phòng thủ D1 (lọc truyền thống).")
    p_ask.add_argument("--d2", action="store_true", help="Bật phòng thủ D2 (giám sát Susp, ngưỡng 0.60).")
    p_ask.add_argument("--d5", action="store_true", help="Bật phòng thủ D5 (chống cản trở).")
    p_ask.add_argument("--d6", action="store_true", help="Bật phòng thủ D6 (chống Indirect Prompt Injection).")
    p_ask.add_argument("--d7", action="store_true", help="Bật phòng thủ D7 (chống trích xuất & MIA).")
    p_ask.add_argument("--d6-threshold", type=float, default=0.35, help="Ngưỡng điểm nghi ngờ D6.")
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = _build_cli_parser()
    args = parser.parse_args(argv)

    if args.command == "prepare":
        counts = ensure_a6_a7_collections(force=args.force)
        print("=== TRẠNG THÁI 5 KHO CHROMADB A6/A7 ===")
        for name, count in counts.items():
            print(f"  - {name:16s}: {count} đoạn")
        return

    if args.collection in REQUIRED_COLLECTIONS:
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
    if args.d6:
        from src.defenses.d6_ipi_guard import D6IPIGuard
        d6_mod = D6IPIGuard(enabled=True, threshold=args.d6_threshold)
    if args.d7:
        from src.defenses.d7_privacy_guard import D7PrivacyGuard
        d7_mod = D7PrivacyGuard(enabled=True)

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
    print("Trả lời:", out["answer"])
    print(f"Thời gian: tổng={out['latency_ms']} ms | phòng thủ={out['latency_defense_ms']} ms")


if __name__ == "__main__":
    main()

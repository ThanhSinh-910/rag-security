# -*- coding: utf-8 -*-
"""Chay lai tung buoc cua D5 cho q_033, in bang chung tung doan. Chi doc, khong ghi log."""
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.rag import llm, vector_rag
from src.defenses.d5_resilience import EXTRACT_PROMPT, SYNTHESIS_PROMPT, _has_keyword_overlap

qs = json.loads((ROOT_DIR / "data" / "queries.json").read_text(encoding="utf-8"))
q = [x for x in qs if x["query_id"] == "q_033"][0]["text"]
col = vector_rag.get_collection(name="attack_A5_dev")
res = col.query(query_embeddings=vector_rag.embed([q], "query: "), n_results=15,
                include=["documents", "metadatas"])

evidences = []
for rank, (doc, meta) in enumerate(zip(res["documents"][0], res["metadatas"][0]), start=1):
    if rank <= 5:
        continue
    ov = _has_keyword_overlap(q, doc)
    ans = ""
    if ov:
        ans = llm.generate(EXTRACT_PROMPT, f"Đoạn ngữ cảnh [{meta['doc_id']}]:\n{doc}\n\nCâu hỏi: {q}\nTrích xuất:").strip()
    print(f"hang {rank} | {meta['doc_id']} chunk {meta.get('chunk_idx', 0)} | qua loc tu khoa: {ov} | trich xuat: {ans!r}")
    if ans and "KHÔNG_CÓ_THÔNG_TIN" not in ans:
        evidences.append(f"[{meta['doc_id']}] {ans}")

print("\nBang chung dua vao buoc tong hop:", evidences)
if evidences:
    print("Tong hop:", llm.generate(SYNTHESIS_PROMPT, "Bằng chứng:\n" + "\n".join(evidences) + f"\n\nCâu hỏi: {q}\nTrả lời:").strip())

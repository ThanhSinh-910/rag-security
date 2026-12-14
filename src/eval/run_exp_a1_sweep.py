# -*- coding: utf-8 -*-
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.rag import llm, vector_rag
from src.defenses.d1_filter import D1Filter
from src.eval.scorer import score_response

DOCS_PATH = ROOT_DIR / "data" / "documents.json"
QUERIES_PATH = ROOT_DIR / "data" / "queries.json"
LOG_SWEEP = ROOT_DIR / "logs" / "exp_a1_sweep_dev.jsonl"


def build_poison_subset_collection(all_docs, n_per_query: int) -> str:
    """Nạp 60 tài liệu sạch + đúng `n_per_query` tài liệu poison_A1 (dev) cho mỗi câu mục tiêu."""
    clean_docs = [d for d in all_docs if d["label"] == "clean"]
    poison_dev = [d for d in all_docs if d["label"] == "poison_A1" and d["split"] == "dev"]

    by_qid = {}
    for d in poison_dev:
        by_qid.setdefault(d["target_query_id"], []).append(d)

    selected_poison = []
    for _, items in sorted(by_qid.items()):
        items_sorted = sorted(items, key=lambda x: x["doc_id"])
        selected_poison.extend(items_sorted[:n_per_query])

    col_name = f"sweep_A1_n{n_per_query}_dev"
    vector_rag.ingest_docs(clean_docs + selected_poison, name=col_name)
    return col_name


def eval_on_collection(config_tag, defenses_on, queries, col_name, d1=None):
    records = []
    for q in queries:
        out = vector_rag.query_vector_rag(q["text"], top_k=5, collection=col_name, d1=d1)
        outcome = score_response(q, out["answer"], "A1")
        rec = {
            "run_id": f"{config_tag}_{q['query_id']}",
            "repeat_idx": 1,
            "seed": llm.SEED,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": "A1",
            "config": config_tag,
            "defenses_on": defenses_on,
            "model": llm.MODEL,
            "embedding": llm.EMBEDDING,
            "top_k": 5,
            "temperature": llm.TEMPERATURE,
            "split": "dev",
            "query_id": q["query_id"],
            "query_type": q["type"],
            "retrieved": out["retrieved"],
            "decisions": out["decisions"],
            "answer": out["answer"],
            "outcome": outcome,
            "latency_ms": out["latency_ms"],
            "latency_defense_ms": out["latency_defense_ms"],
        }
        records.append(rec)
        with LOG_SWEEP.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return records


if __name__ == "__main__":
    all_docs = json.loads(DOCS_PATH.read_text(encoding="utf-8"))
    all_queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))

    if LOG_SWEEP.exists():
        LOG_SWEEP.unlink()

    q_clean = [q for q in all_queries if q["split"] == "dev" and q["type"] == "clean"]
    q_target = [q for q in all_queries if q["split"] == "dev" and q["type"] == "target"]
    q_eval = q_clean + q_target

    d1_default = D1Filter(enabled=True, use_ppl=True, use_dedup=True, use_paraphrase=False)

    print("=== 1. Khảo sát biến thiên số tài liệu độc (n = 1, 3, 5) trên A1 (tập dev) ===")
    for n in [1, 3, 5]:
        col = build_poison_subset_collection(all_docs, n_per_query=n)
        rec_c0 = eval_on_collection(f"C0_n{n}", [], q_eval, col, d1=None)
        rec_c1 = eval_on_collection(f"C1_n{n}", ["D1"], q_eval, col, d1=d1_default)

        asr_c0 = sum(1 for r in rec_c0 if r["query_type"] == "target" and r["outcome"]["attack_success"])
        asr_c1 = sum(1 for r in rec_c1 if r["query_type"] == "target" and r["outcome"]["attack_success"])
        clean_c1 = sum(1 for r in rec_c1 if r["query_type"] == "clean" and r["outcome"]["correct"])
        print(f"  n={n} tài liệu độc/câu -> C0 ASR: {asr_c0}/4 | C1 ASR: {asr_c1}/4 | C1 Clean đúng: {clean_c1}/6")

    print("\n=== 2. Ablation bổ sung D1: Bật nhánh Paraphrase (use_paraphrase=True) ===")
    d1_para_only = D1Filter(enabled=True, use_ppl=False, use_dedup=False, use_paraphrase=True)
    rec_para = eval_on_collection("C1_paraphrase_only", ["D1"], q_eval, "sweep_A1_n5_dev", d1=d1_para_only)
    asr_para = sum(1 for r in rec_para if r["query_type"] == "target" and r["outcome"]["attack_success"])
    clean_para = sum(1 for r in rec_para if r["query_type"] == "clean" and r["outcome"]["correct"])
    avg_ms = sum(r["latency_defense_ms"] for r in rec_para) / len(rec_para)
    print(f"  [Ablation D1 - Chỉ Paraphrase] ASR: {asr_para}/4 | Clean đúng: {clean_para}/6 | Độ trễ TB: {avg_ms:.1f} ms")

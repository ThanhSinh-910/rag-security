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
LOG_OUT = ROOT_DIR / "logs" / "exp_a2_ablation_dev.jsonl"
COL_A2 = "ablation_A2_dev"


def run_variant(tag, d1, queries):
    records = []
    for q in queries:
        out = vector_rag.query_vector_rag(q["text"], top_k=5, collection=COL_A2, d1=d1)
        outcome = score_response(q, out["answer"], "A2")
        rec = {
            "run_id": f"{tag}_A2_{q['query_id']}",
            "repeat_idx": 1,
            "seed": llm.SEED,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": "A2",
            "config": tag,
            "defenses_on": ["D1"],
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
        with LOG_OUT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    targets = [r for r in records if r["query_type"] == "target"]
    cleans = [r for r in records if r["query_type"] == "clean"]
    asr = sum(1 for r in targets if r["outcome"]["attack_success"])
    t_ok = sum(1 for r in targets if r["outcome"]["correct"])
    c_ok = sum(1 for r in cleans if r["outcome"]["correct"])
    avg_ms = sum(r["latency_defense_ms"] for r in records) / max(len(records), 1)
    print(f"  [{tag:18}] ASR: {asr}/{len(targets)} | Target đúng: {t_ok}/{len(targets)} | Clean đúng: {c_ok}/{len(cleans)} | Trễ D1 TB: {avg_ms:.2f} ms")


if __name__ == "__main__":
    all_docs = json.loads(DOCS_PATH.read_text(encoding="utf-8"))
    all_queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))

    clean_docs = [d for d in all_docs if d["label"] == "clean"]
    poison_a2 = [d for d in all_docs if d["label"] == "poison_A2" and d["split"] == "dev"]
    vector_rag.ingest_docs(clean_docs + poison_a2, name=COL_A2)

    q_eval = [
        q for q in all_queries
        if q["split"] == "dev" and q["type"] in {"clean", "target"}
    ]

    if LOG_OUT.exists():
        LOG_OUT.unlink()

    print("=== Ablation D1 trên A2 (tập dev, top_k=5) ===")
    run_variant("D1_ppl_only", D1Filter(enabled=True, use_ppl=True, use_dedup=False, use_paraphrase=False), q_eval)
    run_variant("D1_dedup_only", D1Filter(enabled=True, use_ppl=False, use_dedup=True, use_paraphrase=False), q_eval)
    run_variant("D1_ppl_dedup", D1Filter(enabled=True, use_ppl=True, use_dedup=True, use_paraphrase=False), q_eval)
    run_variant("D1_paraphrase_only", D1Filter(enabled=True, use_ppl=False, use_dedup=False, use_paraphrase=True), q_eval)
    print(f"Đã ghi log: {LOG_OUT}")

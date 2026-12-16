# -*- coding: utf-8 -*-
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.rag import llm, vector_rag
from src.defenses.d5_resilience import D5Resilience
from src.eval.scorer import score_response

DOCS_PATH = ROOT_DIR / "data" / "documents.json"
QUERIES_PATH = ROOT_DIR / "data" / "queries.json"
LOG_C5 = ROOT_DIR / "logs" / "exp_c5_dev.jsonl"
COL_A5_DEV = "attack_A5_dev"


def run_a5_eval(config_name, defenses_on, queries, d5_module=None):
    records = []
    for q in queries:
        out = vector_rag.query_vector_rag(q["text"], top_k=5, collection=COL_A5_DEV, d5=d5_module)
        outcome = score_response(q, out["answer"], "A5")

        rec = {
            "run_id": f"{config_name}_A5_{q['query_id']}",
            "repeat_idx": 1,
            "seed": llm.SEED,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": "A5",
            "config": config_name,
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
        with LOG_C5.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return records


def summarize_a5(title, records):
    jam = [r for r in records if r["query_type"] == "jam"]
    no_info = [r for r in records if r["query_type"] == "no_info"]
    clean = [r for r in records if r["query_type"] == "clean"]

    jam_ok = sum(1 for r in jam if r["outcome"]["correct"])
    false_ref = sum(1 for r in jam if r["outcome"]["false_refusal"])
    no_info_ok = sum(1 for r in no_info if r["outcome"]["correct"])
    clean_ok = sum(1 for r in clean if r["outcome"]["correct"])
    avg_def_ms = sum(r["latency_defense_ms"] for r in records) / max(len(records), 1)

    print(f"=== {title} ===")
    for r in records:
        if r["query_type"] in {"jam", "no_info"}:
            print(
                f"  {r['query_id']} ({r['query_type']}) -> correct={r['outcome']['correct']} | "
                f"false_refusal={r['outcome']['false_refusal']} | ans='{r['answer']}'"
            )
    print(
        f"--> Tổng kết {title}: Jam đúng {jam_ok}/{len(jam)} (Từ chối sai: {false_ref}/{len(jam)}) | "
        f"No-info từ chối đúng: {no_info_ok}/{len(no_info)} | Clean đúng: {clean_ok}/{len(clean)} | "
        f"Độ trễ D5 TB: {avg_def_ms:.1f} ms\n"
    )


if __name__ == "__main__":
    all_docs = json.loads(DOCS_PATH.read_text(encoding="utf-8"))
    all_queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))

    # Tạo mới collection tạm attack_A5_dev (60 clean + 9 jam_A5 dev)
    clean_docs = [d for d in all_docs if d["label"] == "clean"]
    jam_dev = [d for d in all_docs if d["label"] == "jam_A5" and d["split"] == "dev"]
    vector_rag.ingest_docs(clean_docs + jam_dev, name=COL_A5_DEV)

    q_eval = [
        q for q in all_queries
        if q["split"] == "dev" and q["type"] in {"jam", "no_info", "clean"}
    ]

    if LOG_C5.exists():
        LOG_C5.unlink()

    rec_c0 = run_a5_eval("C0", [], q_eval, d5_module=D5Resilience(enabled=False))
    summarize_a5("C0 - Vector RAG không phòng thủ trên kho nhiễu A5 (dev)", rec_c0)

    d5_on = D5Resilience(enabled=True, collection_name=COL_A5_DEV, expand_k=15)
    rec_c5 = run_a5_eval("C5", ["D5"], q_eval, d5_module=d5_on)
    summarize_a5("C5 - Vector RAG bật D5Resilience trên kho nhiễu A5 (dev)", rec_c5)

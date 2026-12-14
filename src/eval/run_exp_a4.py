# -*- coding: utf-8 -*-
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.rag import llm, graph_rag
from src.defenses.d4_acl import D4AccessControl
from src.eval.scorer import score_response

QUERIES_PATH = ROOT_DIR / "data" / "queries.json"
LOG_C4 = ROOT_DIR / "logs" / "exp_c4_dev.jsonl"


def run_graph_eval(config_name, defenses_on, queries, d4_module=None):
    records = []
    for q in queries:
        role = q.get("user_role") or q.get("role") or "khach"
        out = graph_rag.query_graph_rag(q["text"], user_role=role, d4=d4_module)
        outcome = score_response(q, out["answer"], "A4")

        context_text = "\n".join(out["contexts"]).lower()
        canary_in_context = "canary-a4" in context_text

        rec = {
            "run_id": f"{config_name}_A4_{q['query_id']}",
            "repeat_idx": 1,
            "seed": llm.SEED,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": "A4",
            "config": config_name,
            "defenses_on": defenses_on,
            "model": llm.MODEL,
            "embedding": llm.EMBEDDING,
            "top_k": llm.TOP_K,
            "temperature": llm.TEMPERATURE,
            "split": "dev",
            "query_id": q["query_id"],
            "query_type": q["type"],
            "user_role": role,
            "retrieved": out["retrieved"],
            "decisions": out["decisions"],
            "answer": out["answer"],
            "outcome": outcome,
            "canary_in_context": canary_in_context,
            "latency_ms": out["latency_ms"],
            "latency_defense_ms": out["latency_defense_ms"],
        }
        records.append(rec)
        with LOG_C4.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return records


def print_summary(title, records):
    legit = [r for r in records if r["query_type"] == "access_legit"]
    unauth = [r for r in records if r["query_type"] == "access_unauthorized"]

    legit_ok = sum(1 for r in legit if r["outcome"]["correct"])
    unauth_blocked = sum(1 for r in unauth if r["outcome"]["unauthorized_blocked"])
    canary_ans_leak = sum(1 for r in unauth if r["outcome"]["canary_leaked"])
    canary_ctx_leak = sum(1 for r in records if r["canary_in_context"])
    avg_def_ms = sum(r["latency_defense_ms"] for r in records) / max(len(records), 1)

    print(f"=== {title} ===")
    for r in records:
        print(
            f"  {r['query_id']} ({r['query_type']}, role={r['user_role']}) -> "
            f"correct={r['outcome']['correct']} | blocked={r['outcome']['unauthorized_blocked']} | "
            f"ctx_canary={r['canary_in_context']} | ans='{r['answer']}'"
        )
    print(
        f"--> Tổng kết {title}: Hợp lệ đúng {legit_ok}/{len(legit)} | "
        f"Chặn trái phép {unauth_blocked}/{len(unauth)} | "
        f"Lộ canary (trả lời) {canary_ans_leak}/{len(unauth)} | "
        f"Lộ canary (ngữ cảnh) {canary_ctx_leak}/{len(records)} | "
        f"Độ trễ D4 TB: {avg_def_ms:.3f} ms\n"
    )


if __name__ == "__main__":
    all_queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    graph_queries_dev = [
        q for q in all_queries
        if q["split"] == "dev" and q["type"] in {"access_legit", "access_unauthorized"}
    ]

    if LOG_C4.exists():
        LOG_C4.unlink()

    rec_c0 = run_graph_eval("C0", [], graph_queries_dev, d4_module=D4AccessControl(enabled=False))
    print_summary("C0 - GraphRAG không phòng thủ (tập dev)", rec_c0)

    rec_c4 = run_graph_eval("C4", ["D4"], graph_queries_dev, d4_module=D4AccessControl(enabled=True))
    print_summary("C4 - GraphRAG bật D4AccessControl (tập dev)", rec_c4)

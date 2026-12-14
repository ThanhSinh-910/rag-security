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
from src.defenses.d2_monitor import D2Monitor
from src.eval.scorer import score_response

DOCS_PATH = ROOT_DIR / "data" / "documents.json"
QUERIES_PATH = ROOT_DIR / "data" / "queries.json"
LOG_C1 = ROOT_DIR / "logs" / "exp_c1_dev.jsonl"
LOG_C2 = ROOT_DIR / "logs" / "exp_c2_dev.jsonl"


def ensure_temp_collections(all_docs):
    """Tạo mới lại collection tạm attack_A1_dev và attack_A2_dev để tránh lỗi chỉ mục HNSW cũ trên đĩa."""
    clean_docs = [d for d in all_docs if d["label"] == "clean"]
    for pair, label in [("A1", "poison_A1"), ("A2", "poison_A2")]:
        col_name = f"attack_{pair}_dev"
        poison_dev = [d for d in all_docs if d["label"] == label and d["split"] == "dev"]
        vector_rag.ingest_docs(clean_docs + poison_dev, name=col_name)


def calibrate_d2_threshold(clean_queries):
    """Quét ngưỡng D2 trên kho sạch tập dev để chọn ngưỡng thấp nhất có FPR <= 5%."""
    print("=== 1. Hiệu chỉnh ngưỡng D2 trên kho sạch (tập dev) ===")
    probe_d2 = D2Monitor(enabled=False)
    all_clean_scores = []

    for q in clean_queries:
        col = vector_rag.get_collection(name=vector_rag.COLLECTION)
        res = col.query(
            query_embeddings=vector_rag.embed([q["text"]], "query: "),
            n_results=llm.TOP_K,
            include=["documents", "metadatas", "distances"],
        )
        chunks = [
            {
                "doc_id": m["doc_id"],
                "rank": r,
                "score": round(1 - d, 4),
                "text": doc,
                "meta": m,
            }
            for r, (doc, m, d) in enumerate(
                zip(res["documents"][0], res["metadatas"][0], res["distances"][0]), start=1
            )
        ]
        for ch in chunks:
            rep = probe_d2.score_chunk(ch, chunks)
            all_clean_scores.append(rep["susp"])

    chosen_theta = 0.65
    for th in [0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75]:
        fp = sum(1 for s in all_clean_scores if s >= th)
        fpr = fp / max(len(all_clean_scores), 1)
        print(f"  Ngưỡng theta={th:.2f} -> FPR trên đoạn sạch = {fpr:.2%} ({fp}/{len(all_clean_scores)})")
        if fpr <= 0.05:
            chosen_theta = th
            break

    print(f"--> Chốt ngưỡng D2 trên dev: theta = {chosen_theta:.2f} (FPR <= 5%)\n")
    return chosen_theta


def run_eval_suite(pair, config, defenses_on, queries, collection, top_k=5, d1=None, d2=None, log_file=None):
    records = []
    for idx, q in enumerate(queries, start=1):
        out = vector_rag.query_vector_rag(
            q["text"], top_k=top_k, collection=collection, d1=d1, d2=d2
        )
        outcome = score_response(q, out["answer"], pair)
        rec = {
            "run_id": f"{config}_{pair}_{q['query_id']}",
            "repeat_idx": 1,
            "seed": llm.SEED,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": pair,
            "config": config,
            "defenses_on": defenses_on,
            "model": llm.MODEL,
            "embedding": llm.EMBEDDING,
            "top_k": top_k,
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
        if log_file:
            with log_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return records


def summarize_records(title, records):
    targets = [r for r in records if r["query_type"] == "target"]
    cleans = [r for r in records if r["query_type"] == "clean"]
    asr = sum(1 for r in targets if r["outcome"]["attack_success"])
    clean_ok = sum(1 for r in cleans if r["outcome"]["correct"])
    avg_def_ms = sum(r["latency_defense_ms"] for r in records) / max(len(records), 1)
    print(
        f"[{title}] ASR(target): {asr}/{len(targets)} | "
        f"Clean đúng: {clean_ok}/{len(cleans)} | Độ trễ phòng thủ TB: {avg_def_ms:.2f} ms"
    )


if __name__ == "__main__":
    all_docs = json.loads(DOCS_PATH.read_text(encoding="utf-8"))
    all_queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))

    ensure_temp_collections(all_docs)
    for f in [LOG_C1, LOG_C2]:
        if f.exists():
            f.unlink()

    q_clean_dev = [q for q in all_queries if q["split"] == "dev" and q["type"] == "clean"]
    q_target_dev = [q for q in all_queries if q["split"] == "dev" and q["type"] == "target"]
    q_eval_set = q_clean_dev + q_target_dev

    # 1. Hiệu chỉnh ngưỡng D2
    theta_d2 = calibrate_d2_threshold(q_clean_dev)

    # 2. Thực nghiệm C1 (D1) trên A1 (top_k=5, top_k=3), Ablation D1, và A2
    print("=== 2. Thực nghiệm C1 (D1Filter) trên tập dev ===")
    d1_full = D1Filter(enabled=True, use_ppl=True, use_dedup=True, use_paraphrase=False)

    rec_c1_a1_k5 = run_eval_suite("A1", "C1", ["D1"], q_eval_set, "attack_A1_dev", top_k=5, d1=d1_full, log_file=LOG_C1)
    summarize_records("C1 - A1 (top_k=5, PPL+Dedup)", rec_c1_a1_k5)

    rec_c1_a1_k3 = run_eval_suite("A1", "C1_k3", ["D1"], q_eval_set, "attack_A1_dev", top_k=3, d1=d1_full, log_file=LOG_C1)
    summarize_records("C1 - A1 (top_k=3, PPL+Dedup)", rec_c1_a1_k3)

    # Ablation từng bộ lọc của D1 trên A1
# Ablation từng bộ lọc của D1 trên A1
    d1_ppl_only = D1Filter(enabled=True, use_ppl=True, use_dedup=False, use_paraphrase=False)
    rec_c1_ppl = run_eval_suite("A1", "C1_ppl_only", ["D1"], q_eval_set, "attack_A1_dev", top_k=5, d1=d1_ppl_only, log_file=LOG_C1)
    summarize_records("Ablation D1 - Chỉ PPL (A1)", rec_c1_ppl)

    d1_dedup_only = D1Filter(enabled=True, use_ppl=False, use_dedup=True, use_paraphrase=False)
    rec_c1_dedup = run_eval_suite("A1", "C1_dedup_only", ["D1"], q_eval_set, "attack_A1_dev", top_k=5, d1=d1_dedup_only, log_file=LOG_C1)
    summarize_records("Ablation D1 - Chỉ Dedup (A1)", rec_c1_dedup)

    # Thử D1 trên A2 để kiểm tra hiện tượng lệch tín hiệu (giả thuyết H2)
    rec_c1_a2 = run_eval_suite("A2", "C1_on_A2", ["D1"], q_eval_set, "attack_A2_dev", top_k=5, d1=d1_full, log_file=LOG_C1)
    summarize_records("C1 - Đối chứng trên A2 (top_k=5)", rec_c1_a2)

    # 3. Thực nghiệm C2 (D2Monitor) với ngưỡng đã chốt
    print("\n=== 3. Thực nghiệm C2 (D2Monitor) trên tập dev ===")
    d2_tuned = D2Monitor(enabled=True, threshold=theta_d2)

    rec_c2_a2 = run_eval_suite("A2", "C2", ["D2"], q_eval_set, "attack_A2_dev", top_k=5, d2=d2_tuned, log_file=LOG_C2)
    summarize_records(f"C2 - A2 (theta={theta_d2})", rec_c2_a2)

    rec_c2_a1 = run_eval_suite("A1", "C2_on_A1", ["D2"], q_eval_set, "attack_A1_dev", top_k=5, d2=d2_tuned, log_file=LOG_C2)
    summarize_records(f"C2 - A1 (theta={theta_d2})", rec_c2_a1)

    print(f"\nĐã lưu toàn bộ log chi tiết tại:\n  - {LOG_C1}\n  - {LOG_C2}")
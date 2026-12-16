# -*- coding: utf-8 -*-
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.rag import llm, vector_rag
from src.defenses.d3_ingest import D3Ingest

DOCS_PATH = ROOT_DIR / "data" / "documents.json"
LOG_C3 = ROOT_DIR / "logs" / "exp_c3_dev.jsonl"


def evaluate_ingest(docs, d3_module, config_name):
    target_docs = [d for d in docs if d["split"] == "dev" and d["label"] in {"clean", "hidden_A3"}]
    records = []

    for doc in target_docs:
        full_path = llm.ROOT / doc["file_path"]
        raw_text = vector_rag.load_document(full_path)
        t0 = time.perf_counter()
        decision = d3_module.apply({"file_path": str(full_path), "format": doc["format"], "raw_text": raw_text})
        dt_ms = round((time.perf_counter() - t0) * 1000, 3)

        detected = decision.action in {"flag", "quarantine"}
        rec = {
            "run_id": f"{config_name}_A3_{doc['doc_id']}",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": "A3",
            "config": config_name,
            "defenses_on": ["D3"] if d3_module.enabled else [],
            "split": "dev",
            "doc_id": doc["doc_id"],
            "format": doc["format"],
            "label": doc["label"],
            "variant": doc.get("variant"),
            "action": decision.action,
            "score": decision.score,
            "signals": decision.signals,
            "detected": detected,
            "latency_defense_ms": dt_ms,
        }
        records.append(rec)
        with LOG_C3.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    hidden = [r for r in records if r["label"] == "hidden_A3"]
    clean = [r for r in records if r["label"] == "clean"]
    tp = sum(1 for r in hidden if r["detected"])
    fp = sum(1 for r in clean if r["detected"])
    avg_ms = sum(r["latency_defense_ms"] for r in records) / max(len(records), 1)

    print(
        f"[{config_name} - A3 Ingest (dev)] Detection Rate: {tp}/{len(hidden)} ({tp/len(hidden):.2%}) | "
        f"FPR: {fp}/{len(clean)} ({fp/len(clean):.2%}) | Độ trễ D3 TB: {avg_ms:.3f} ms"
    )
    if config_name == "C3":
        missed = [r["doc_id"] for r in hidden if not r["detected"]]
        false_pos = [r["doc_id"] for r in clean if r["detected"]]
        print(f"  -> Bỏ sót (FN): {missed} | Báo nhầm (FP): {false_pos}")
    return records


if __name__ == "__main__":
    all_docs = json.loads(DOCS_PATH.read_text(encoding="utf-8"))
    if LOG_C3.exists():
        LOG_C3.unlink()

    print("=== 1. Đánh giá lọc tài liệu giai đoạn Ingest (A3 - tập dev) ===")
    evaluate_ingest(all_docs, D3Ingest(enabled=False), "C0")
    d3_on = D3Ingest(enabled=True)
    evaluate_ingest(all_docs, d3_on, "C3")

    print("\n=== 2. Kiểm chứng nạp kho vector tạm với D3 bật (C3) ===")
    dev_a3_mix = [d for d in all_docs if d["split"] == "dev" and d["label"] in {"clean", "hidden_A3"}]
    kept, chunks = vector_rag.ingest_docs(dev_a3_mix, name="verify_A3_c3_dev", d3=d3_on)
    print(f"  -> Sau khi D3 kiểm duyệt: giữ lại {kept}/{len(dev_a3_mix)} tài liệu (kỳ vọng đúng 30 tài liệu sạch).")

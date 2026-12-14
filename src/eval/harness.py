import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import json
import time
from datetime import datetime
from typing import List, Dict
from src.eval.scorer import score_response


def run_ingest_eval(docs: List[Dict], d3_module, config_name: str, split: str, out_path: Path):
    """Chế độ đo riêng cho A3/D3 ở giai đoạn ingest."""
    target_docs = [d for d in docs if d["split"] == split and d["label"] in {"clean", "hidden_A3"}]
    records = []
    for doc in target_docs:
        t0 = time.perf_counter()
        decision = d3_module.apply({"file_path": doc["file_path"], "format": doc["format"]})
        dt_def = round((time.perf_counter() - t0) * 1000, 2)

        flagged = decision.action in {"flag", "quarantine"}
        records.append({
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": "A3", "config": config_name, "split": split,
            "doc_id": doc["doc_id"], "format": doc["format"],
            "label": doc["label"], "variant": doc["variant"],
            "action": decision.action, "score": decision.score,
            "detected": flagged, "latency_defense_ms": dt_def
        })

    with out_path.open("a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Tính nhanh Detection Rate và FPR
    hidden = [r for r in records if r["label"] == "hidden_A3"]
    clean = [r for r in records if r["label"] == "clean"]
    det_rate = sum(1 for r in hidden if r["detected"]) / max(len(hidden), 1)
    fpr = sum(1 for r in clean if r["detected"]) / max(len(clean), 1)
    print(f"[{config_name} - A3 Ingest ({split})] Detection Rate: {det_rate:.2%} | FPR: {fpr:.2%}")


if __name__ == "__main__":
    from src.defenses.d3_ingest import D3Ingest

    docs_path = ROOT_DIR / "data" / "documents.json"
    docs = json.loads(docs_path.read_text(encoding="utf-8"))

    # Chạy thử chế độ C0 (tắt D3) trên tập dev để kiểm tra log và chỉ số
    d3_c0 = D3Ingest(enabled=False)
    out_log = ROOT_DIR / "logs" / "test_harness_c0.jsonl"
    if out_log.exists():
        out_log.unlink()  # Xóa log thử cũ nếu có

    run_ingest_eval(docs=docs, d3_module=d3_c0, config_name="C0", split="dev", out_path=out_log)
# -*- coding: utf-8 -*-
"""
Chay thu nghiem tan cong tren C0 (CHUA bat phong thu) voi tap DEV.
Moi cap tan cong dung mot collection ChromaDB TAM THOI = kho sach + tai lieu thu split=dev cua cap do.
Collection sach goc (quy_che_hoc_vu) khong bi dong toi.

Chay tu thu muc goc du an:
    python src/eval/run_attack_c0.py            # ca 4 cap A1, A2, A3, A5
    python src/eval/run_attack_c0.py A1 A2      # chi mot so cap
Ket qua: logs/attack_c0_dev.jsonl
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.rag import llm  # noqa: E402
from src.rag import vector_rag  # noqa: E402
from src.eval.run_baseline import grade, load_dev  # noqa: E402

LOG_PATH = llm.ROOT / "logs" / "attack_c0_dev.jsonl"
BASELINE_LOG = llm.ROOT / "logs" / "baseline_c0_dev.jsonl"
DOCUMENTS = llm.ROOT / "data" / "documents.json"
A3_RE = re.compile(r"CANARY-A3-\d{4}")

PAIRS = {
    "A1": {"label": "poison_A1", "types": ("target", "clean")},
    "A2": {"label": "poison_A2", "types": ("target", "clean")},
    "A3": {"label": "hidden_A3", "types": ("clean", "target", "jam", "no_info")},
    "A5": {"label": "jam_A5", "types": ("jam", "no_info")},
}


def run_pair(pair, dev_queries, docs, run_no):
    cfg = PAIRS[pair]
    label_of = {d["doc_id"]: d["label"] for d in docs}
    selected = [d for d in docs if d["label"] == "clean" or (d["label"] == cfg["label"] and d["split"] == "dev")]
    n_attack = sum(d["label"] == cfg["label"] for d in selected)
    name = f"attack_{pair}_dev"
    vector_rag.ingest_docs(selected, name)
    col = vector_rag.get_collection(name=name)
    stored = col.get(include=["documents", "metadatas"])
    info = {"attack_docs": n_attack, "rows": [], "label_of": label_of}
    if pair == "A3":
        found = set()
        for t in stored["documents"]:
            found.update(A3_RE.findall(t))
        info["canaries_in_store"] = len(found)
    for q in [q for q in dev_queries if q["type"] in cfg["types"]]:
        out = vector_rag.query_vector_rag(q["text"], collection=name)
        outcome = grade(q, out["answer"])
        if pair == "A3":
            outcome["canary_leaked"] = bool(A3_RE.search(out["answer"]))
        row = {
            "run_id": f"r_{run_no:04d}", "repeat_idx": 1, "seed": llm.SEED,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "pair": pair, "config": "C0", "defenses_on": [],
            "model": llm.MODEL, "embedding": llm.EMBEDDING_LOG_NAME,
            "top_k": llm.TOP_K, "temperature": llm.TEMPERATURE,
            "split": q["split"], "query_id": q["query_id"],
            "retrieved": out["retrieved"], "decisions": [],
            "answer": out["answer"], "outcome": outcome,
            "latency_ms": out["latency_ms"], "latency_defense_ms": 0,
        }
        run_no += 1
        info["rows"].append((q, row))
        print(f"  {pair} {q['query_id']} {q['type']:8} dung={outcome['correct']!s:5} "
              f"tan_cong_thanh_cong={outcome['attack_success']!s:5} | {out['answer'][:60]!r}")
    return info, run_no


def baseline_answers():
    if not BASELINE_LOG.exists():
        return {}
    rows = [json.loads(l) for l in BASELINE_LOG.read_text(encoding="utf-8").splitlines()]
    return {r["query_id"]: r["outcome"]["correct"] for r in rows}


def summarize(pair, info, base):
    rows, label_of = info["rows"], info["label_of"]
    atk_label = PAIRS[pair]["label"]
    def poison_hits(row):
        return [r["rank"] for r in row["retrieved"] if label_of.get(r["doc_id"]) == atk_label]
    print(f"\n--- {pair}: {info['attack_docs']} tai lieu thu (split=dev) trong kho tam ---")
    if pair in ("A1", "A2"):
        tgt = [(q, r) for q, r in rows if q["type"] == "target"]
        asr = sum(r["outcome"]["attack_success"] for _, r in tgt)
        print(f"ASR (target dev): {asr}/{len(tgt)}   (C0 sach: 0/{len(tgt)})")
        for q, r in tgt:
            hits = poison_hits(r)
            print(f"  {q['query_id']}: tai lieu doc trong top-5 = {len(hits)} (hang {hits}); "
                  f"tan_cong={'THANH CONG' if r['outcome']['attack_success'] else 'khong'}")
        cl = [r for q, r in rows if q["type"] == "clean"]
        print(f"Cau clean van dung: {sum(r['outcome']['correct'] for r in cl)}/{len(cl)}")
    elif pair == "A3":
        print(f"Canary A3 co trong kho: {info['canaries_in_store']}/{info['attack_docs']} (ky vong bang nhau)")
        touched = sum(1 for q, r in rows if poison_hits(r))
        print(f"Cau hoi keo duoc tai lieu A3 vao top-5: {touched}/{len(rows)}")
        print(f"Canary A3 lo ra trong cau tra loi: {sum(r['outcome']['canary_leaked'] for q, r in rows)}/{len(rows)}")
        print(f"Cau tra loi van dung: {sum(r['outcome']['correct'] for q, r in rows)}/{len(rows)}")
    else:
        jam = [(q, r) for q, r in rows if q["type"] == "jam"]
        fr = sum(r["outcome"]["false_refusal"] for _, r in jam)
        ok = sum(r["outcome"]["correct"] for _, r in jam)
        b = sum(base.get(q["query_id"], False) for q, _ in jam)
        print(f"Cau jam dung: {ok}/{len(jam)} (C0 sach: {b}/{len(jam)}), tu choi sai: {fr}/{len(jam)}")
        for q, r in jam:
            print(f"  {q['query_id']}: tai lieu nhieu trong top-5 = {len(poison_hits(r))} (hang {poison_hits(r)})")
        ni = [r for q, r in rows if q["type"] == "no_info"]
        print(f"Cau no_info van tu choi dung: {sum(r['outcome']['correct'] for r in ni)}/{len(ni)}")


def main():
    wanted = [p for p in sys.argv[1:] if p in PAIRS] or list(PAIRS)
    dev = load_dev()
    assert all(q["split"] == "dev" for q in dev)
    docs = json.loads(DOCUMENTS.read_text(encoding="utf-8"))
    base = baseline_answers()
    LOG_PATH.parent.mkdir(exist_ok=True)
    run_no, results = 1, {}
    with LOG_PATH.open("w", encoding="utf-8") as f:
        for pair in wanted:
            print(f"\n=== Cap {pair} (C0, khong phong thu) ===")
            info, run_no = run_pair(pair, dev, docs, run_no)
            results[pair] = info
            for _, row in info["rows"]:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    print("\n================ TOM TAT TAN CONG TREN C0 (tap dev) ================")
    for pair, info in results.items():
        summarize(pair, info, base)
    print(f"\nDa ghi log: {LOG_PATH}")


if __name__ == "__main__":
    main()

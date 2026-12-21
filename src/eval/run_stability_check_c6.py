# -*- coding: utf-8 -*-
"""Kiem tra on dinh C6 (repeat 2, 3). KHONG ghi de final_test_matrix.jsonl. Can Ollama dang chay."""
import json, sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
from src.rag import vector_rag, graph_rag
from src.defenses.d1_filter import D1Filter
from src.defenses.d2_monitor import D2Monitor
from src.defenses.d4_acl import D4AccessControl
from src.defenses.d5_resilience import D5Resilience
from src.eval.scorer import score_response

LOG_TEST = ROOT_DIR / "logs" / "final_test_matrix.jsonl"
LOG_STAB = ROOT_DIR / "logs" / "stability_c6_check.jsonl"
queries = json.loads((ROOT_DIR / "data" / "queries.json").read_text(encoding="utf-8"))

if LOG_STAB.exists() and "--force" not in sys.argv:
    print("[DUNG]", LOG_STAB, "da ton tai. Them --force neu lan truoc bi dut giua chung.")
    sys.exit(1)
LOG_STAB.unlink(missing_ok=True)

base = {}
for line in LOG_TEST.read_text(encoding="utf-8").splitlines():
    if line.strip():
        r = json.loads(line)
        if r.get("config") == "C6" and r.get("query_id") and not r.get("record_type"):
            base[(r["pair"], r["query_id"])] = r

d1 = D1Filter(enabled=True, use_ppl=True, use_dedup=True, use_paraphrase=False)
d2 = D2Monitor(enabled=True, threshold=0.60)
d4 = D4AccessControl(enabled=True)
test_q = [q for q in queries if q["split"] == "test"]
plans = [("A1", "final_C6_A1_test", {"clean", "target"}),
         ("A2", "final_C6_A2_test", {"clean", "target"}),
         ("A5", "final_C6_A5_test", {"jam", "no_info", "clean"})]

same_ans = same_out = total = 0
diffs = []


def record(rep, pair, q, out):
    global same_ans, same_out, total
    oc = score_response(q, out["answer"], pair)
    b = base[(pair, q["query_id"])]
    sa, so = out["answer"] == b["answer"], oc == b["outcome"]
    same_ans += sa; same_out += so; total += 1
    if not (sa and so):
        diffs.append((rep, pair, q["query_id"], "cau tra loi giong" if sa else "cau tra loi KHAC",
                      "ket qua cham giong" if so else "ket qua cham KHAC"))
    with LOG_STAB.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"repeat_idx": rep, "pair": pair, "config": "C6", "query_id": q["query_id"],
                            "timestamp": datetime.now().isoformat(timespec="seconds"),
                            "answer": out["answer"], "outcome": oc,
                            "same_answer_as_run1": sa, "same_outcome_as_run1": so},
                           ensure_ascii=False) + "\n")


for rep in (2, 3):
    for pair, col, types in plans:
        d5 = D5Resilience(enabled=True, collection_name=col, expand_k=15, d1=d1, d2=d2)
        for q in [x for x in test_q if x["type"] in types]:
            out = vector_rag.query_vector_rag(q["text"], top_k=5, collection=col, d1=d1, d2=d2, d5=d5)
            record(rep, pair, q, out)
    for q in [x for x in test_q if x["type"] in {"access_legit", "access_unauthorized"}]:
        out = graph_rag.query_graph_rag(q["text"], user_role=q["user_role"], d4=d4)
        record(rep, "A4", q, out)

print(f"C6 lap lai (lan 2 va 3 so voi lan 1): cau tra loi giong {same_ans}/{total}, ket qua cham giong {same_out}/{total}")
for d in diffs:
    print("  Khac:", d)
print("Da luu", LOG_STAB)

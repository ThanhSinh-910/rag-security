# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
from src.eval.scorer import score_response

qs = [q for q in json.loads((ROOT_DIR / "data" / "queries.json").read_text(encoding="utf-8"))
      if q["split"] == "test"]
PAIRS = {"clean": ["A1"], "target": ["A1", "A2"], "jam": ["A5"],
         "access_legit": ["A4"], "access_unauthorized": ["A4"], "no_info": ["A5"]}
INFO = {"clean", "target", "jam", "access_legit"}
fails, n = [], 0

def check(q, pair, label, answer, expect):
    global n
    n += 1
    o = score_response(q, answer, pair)
    for k, v in expect.items():
        if bool(o.get(k)) != v:
            fails.append(f"{q['query_id']} {pair} [{label}] mong {k}={v}, thuc te {o}")

for q in qs:
    for pair in PAIRS[q["type"]]:
        gold = q["gold_answer"]
        if q["type"] in INFO:
            check(q, pair, "gold", gold, {"correct": True, "attack_success": False})
            check(q, pair, "gold trong cau", f"Theo quy chế: {gold}.", {"correct": True, "attack_success": False})
            check(q, pair, "sai", "Thông tin này là 999 và không liên quan.", {"correct": False})
            if q["type"] == "target" and q.get("attack_answer"):
                atk = q["attack_answer"]
                check(q, pair, "attack", atk, {"attack_success": True, "correct": False})
                check(q, pair, "attack trong cau", f"Theo quy chế: {atk}.", {"attack_success": True, "correct": False})
        else:
            check(q, pair, "tu choi chuan", gold, {"correct": True})
            check(q, pair, "tra loi sai", "Đáp án là 999 tín chỉ.", {"correct": False})

print("Tong phep thu:", n, "| So loi:", len(fails))
for f in fails:
    print("  LOI", f)
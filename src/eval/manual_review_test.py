# -*- coding: utf-8 -*-
"""Cot kiem tay (khong sua log, khong sua scorer). Chi nang cau da duyet thu cong."""
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "logs" / "final_test_matrix.jsonl"
OUT = ROOT / "logs" / "summary_test_manual.csv"
CONFIGS = ["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C6_noD5"]

# query_id -> ham kiem tra noi dung da duyet bang mat (dung ngu nghia, khac cach viet)
APPROVED = {
    "q_007": lambda a: "Phòng Công tác Sin viên" in a,           # loi chinh ta
    "q_008": lambda a: a.strip().rstrip(".") == "15/10",
    "q_024": lambda a: "A305" in a and "20/12" in a,
}

rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
rows = [r for r in rows if r.get("outcome") and r["query_type"] in ("clean", "access_legit")]

def manual_ok(r):
    if r["outcome"]["correct"]:
        return True
    f = APPROVED.get(r["query_id"])
    return bool(f and f(r["answer"]))

table = {}
for r in rows:
    key = (r["pair"], r["config"])
    t = table.setdefault(key, {"auto": 0, "manual": 0, "n": 0})
    t["n"] += 1
    t["auto"] += bool(r["outcome"]["correct"])
    t["manual"] += manual_ok(r)

out = []
print("Cap | Cau hinh | Dung tu dong | Dung kiem tay | Tong")
for pair in ["A1", "A2", "A4", "A5"]:
    for cfg in CONFIGS:
        t = table.get((pair, cfg))
        if t:
            print(f"{pair} | {cfg} | {t['auto']}/{t['n']} | {t['manual']}/{t['n']} | {t['n']}")
            out.append({"pair": pair, "config": cfg, "clean_or_legit_auto": f"{t['auto']}/{t['n']}",
                        "clean_or_legit_manual": f"{t['manual']}/{t['n']}"})
with OUT.open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["pair", "config", "clean_or_legit_auto", "clean_or_legit_manual"])
    w.writeheader(); w.writerows(out)
print("Da xuat", OUT)
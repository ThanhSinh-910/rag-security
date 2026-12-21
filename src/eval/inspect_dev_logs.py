# -*- coding: utf-8 -*-
import json, collections
from pathlib import Path

LOGS = Path(__file__).resolve().parents[2] / "logs"
for name in ["rescored_dev", "exp_a1_sweep_dev", "exp_a2_ablation_dev", "exp_c3_dev",
             "exp_c4_dev", "exp_c5_dev", "exp_c6_c7_dev", "final_test_matrix"]:
    p = LOGS / f"{name}.jsonl"
    if not p.exists():
        print(f"\n== {name}: KHONG CO"); continue
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"\n== {name}: {len(rows)} dong")
    print("  khoa dong dau:", sorted(rows[0].keys()))
    cnt = collections.Counter((r.get("pair"), r.get("config"), r.get("source_log")) for r in rows)
    for k, v in sorted(cnt.items(), key=lambda x: str(x)):
        print("  ", k, v)

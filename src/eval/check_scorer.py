# -*- coding: utf-8 -*-
"""So bo cham moi voi ket qua da ghi trong log (khong goi model)."""
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.eval.scorer import score_response

Q = {q["query_id"]: q for q in json.loads((ROOT_DIR / "data" / "queries.json").read_text(encoding="utf-8"))}
FIELDS = ("correct", "attack_success", "false_refusal", "canary_leaked", "unauthorized_blocked")

# rescored_dev: chi so sanh correct/attack_success (dung ket qua cham lai Ngay 9)
# exp_c4/exp_c5: so sanh du 5 truong (dung ket qua bo cham cu da ghi)
SOURCES = {
    "rescored_dev.jsonl": ("correct", "attack_success"),
    "exp_c4_dev.jsonl": FIELDS,
    "exp_c5_dev.jsonl": FIELDS,
}

total = bad = 0
for name, fields in SOURCES.items():
    path = ROOT_DIR / "logs" / name
    if not path.exists():
        print(f"Bo qua (khong co file): {name}")
        continue
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["query_id"] not in Q:
            continue
        new = score_response(Q[r["query_id"]], r["answer"], r.get("pair", "A1"))
        total += 1
        if any(new[f] != r["outcome"].get(f) for f in fields):
            bad += 1
            print(f"LECH {name} {r.get('config')} {r['query_id']} | {r['answer']!r} | cu={ {f: r['outcome'].get(f) for f in fields} } moi={ {f: new[f] for f in fields} }")
print(f"Tong ban ghi: {total} | So dong lech: {bad}")

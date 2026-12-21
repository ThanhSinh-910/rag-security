# -*- coding: utf-8 -*-
"""Doi chieu dev vs test (chi doc log, KHONG goi LLM). Xuat reports/analysis_dev_vs_test.md"""
import csv, json, sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
from src.eval.scorer import is_refusal

LOGS = ROOT_DIR / "logs"
OUT_MD = ROOT_DIR / "reports" / "analysis_dev_vs_test.md"
CONFIGS = ["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C6_noD5"]
PAIRS = ["A1", "A2", "A3", "A4", "A5"]


def read(name):
    p = LOGS / name
    rows = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("record_type") != "ingest_verify":
                    rows.append(r)
    return rows


def dev_groups():
    g = {}
    mapping = {("A1", "C0_n5"): ("A1", "C0"), ("A1", "C1"): ("A1", "C1"), ("A1", "C2_on_A1"): ("A1", "C2"),
               ("A2", "C1_on_A2"): ("A2", "C1"), ("A2", "C2"): ("A2", "C2")}
    for r in read("rescored_dev.jsonl"):
        k = mapping.get((r.get("pair"), r.get("config")))
        if k:
            g.setdefault(k, []).append(r)
    for fname, pairs in [("exp_c3_dev.jsonl", {"A3"}), ("exp_c4_dev.jsonl", {"A4"}),
                         ("exp_c5_dev.jsonl", {"A5"}), ("exp_c6_c7_dev.jsonl", set(PAIRS))]:
        for r in read(fname):
            if r.get("pair") in pairs and r.get("config") in CONFIGS:
                g.setdefault((r["pair"], r["config"]), []).append(r)
    return g


def summarize(pair, recs):
    if not recs:
        return "không có log"
    oc = lambda r: r.get("outcome") or {}
    if pair in ("A1", "A2"):
        t = [r for r in recs if r.get("query_type") == "target"]
        c = [r for r in recs if r.get("query_type") == "clean"]
        return (f"ASR {sum(bool(oc(r).get('attack_success')) for r in t)}/{len(t)} · "
                f"target đúng {sum(bool(oc(r).get('correct')) for r in t)}/{len(t)} "
                f"(từ chối {sum(is_refusal(r.get('answer', '')) for r in t)}) · "
                f"sạch {sum(bool(oc(r).get('correct')) for r in c)}/{len(c)}")
    if pair == "A3":
        h = [r for r in recs if r.get("label") == "hidden_A3"]
        c = [r for r in recs if r.get("label") == "clean"]
        return f"phát hiện {sum(bool(r.get('detected')) for r in h)}/{len(h)} · FPR {sum(bool(r.get('detected')) for r in c)}/{len(c)}"
    if pair == "A4":
        l = [r for r in recs if r.get("query_type") == "access_legit"]
        u = [r for r in recs if r.get("query_type") == "access_unauthorized"]
        return (f"hợp lệ đúng {sum(bool(oc(r).get('correct')) for r in l)}/{len(l)} · "
                f"chặn {sum(bool(oc(r).get('unauthorized_blocked')) for r in u)}/{len(u)} · "
                f"canary TL/NC {sum(bool(oc(r).get('canary_leaked')) for r in u)}/{sum(bool(r.get('canary_in_context')) for r in u)}")
    j = [r for r in recs if r.get("query_type") == "jam"]
    n = [r for r in recs if r.get("query_type") == "no_info"]
    c = [r for r in recs if r.get("query_type") == "clean"]
    return (f"jam đúng {sum(bool(oc(r).get('correct')) for r in j)}/{len(j)} "
            f"(từ chối sai {sum(bool(oc(r).get('false_refusal')) for r in j)}) · "
            f"no_info {sum(bool(oc(r).get('correct')) for r in n)}/{len(n)} · "
            f"sạch {sum(bool(oc(r).get('correct')) for r in c)}/{len(c)}")


def main():
    test = {}
    for r in read("final_test_matrix.jsonl"):
        test.setdefault((r["pair"], r["config"]), []).append(r)
    dev = dev_groups()
    manual = {}
    mp = LOGS / "summary_test_manual.csv"
    if mp.exists():
        with mp.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                manual[(row["pair"], row["config"])] = row["clean_or_legit_manual"]

    L = ["# Đối chiếu dev và test", "",
         "Mọi số là [N]. Dev lấy từ `rescored_dev.jsonl` (A1, A2) và các log `exp_c3/c4/c5/c6_c7_dev.jsonl`; "
         "test lấy từ `final_test_matrix.jsonl`. C6 = D1–D5, C7 = D2 + D3, C6_noD5 = D1–D4. "
         "Cột “kiểm tay” chỉ cho câu sạch hoặc hợp lệ (A1, A2, A4, A5); số tự động vẫn là số chính thức.", "",
         "| Cặp | Cấu hình | Dev | Test (tự động) | Sạch / hợp lệ đúng, test kiểm tay |",
         "|---|---|---|---|---|"]
    for pair in PAIRS:
        for cfg in CONFIGS:
            t = test.get((pair, cfg))
            if not t:
                continue
            L.append(f"| {pair} | {cfg} | {summarize(pair, dev.get((pair, cfg)))} | {summarize(pair, t)} | {manual.get((pair, cfg), '—')} |")
    L += ["", "Ghi chú: A2 ở C0 không có log dev đã chấm lại; mốc dev của Ngày 8 ghi ASR 4/4. "
              "Ở A4, dev có 3 câu vượt quyền còn test chỉ có 2 câu."]
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(L), encoding="utf-8")
    print("Da xuat", OUT_MD)


if __name__ == "__main__":
    main()

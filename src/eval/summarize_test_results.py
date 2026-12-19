# -*- coding: utf-8 -*-
import csv, json, sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
from src.eval.scorer import is_refusal

LOG_TEST = ROOT_DIR / "logs" / "final_test_matrix.jsonl"
QUERIES_PATH = ROOT_DIR / "data" / "queries.json"
CSV_OUT = ROOT_DIR / "logs" / "summary_test_matrix.csv"
AUDIT_OUT = ROOT_DIR / "logs" / "test_audit_needed.txt"
CONFIGS = ["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C6_noD5"]
PAIRS = ["A1", "A2", "A3", "A4", "A5"]


def avg(v):
    return round(sum(v) / len(v), 2) if v else 0.0


def d5_triggered(r):
    return any(d.get("module") == "D5" and d.get("action") != "pass" for d in r.get("decisions", []))


def main():
    if not LOG_TEST.exists():
        print("Chua co final_test_matrix.jsonl"); sys.exit(1)
    queries = {q["query_id"]: q for q in json.loads(QUERIES_PATH.read_text(encoding="utf-8"))}
    rows = [json.loads(l) for l in LOG_TEST.read_text(encoding="utf-8").splitlines() if l.strip()]
    verify = {r["config"]: r for r in rows if r.get("record_type") == "ingest_verify"}
    rows = [r for r in rows if r.get("record_type") != "ingest_verify"]

    groups = {}
    for r in rows:
        groups.setdefault((r["pair"], r["config"]), []).append(r)

    csv_rows, audit, wrong = [], [], {}

    def note_wrong(pair, r):
        wrong.setdefault((pair, r["query_id"], r["query_type"]), []).append(r["config"])

    for pair in PAIRS:
        print(f"\n=== CAP {pair} (TAP TEST) ===")
        for cfg in CONFIGS:
            recs = groups.get((pair, cfg))
            if not recs:
                continue
            lat_def = avg([r.get("latency_defense_ms", 0.0) for r in recs])
            trig = [r.get("latency_defense_ms", 0.0) for r in recs if d5_triggered(r)]
            lat_trig = f"{avg(trig)} (n={len(trig)})" if trig else "-"

            if pair in {"A1", "A2"}:
                t = [r for r in recs if r["query_type"] == "target"]
                c = [r for r in recs if r["query_type"] == "clean"]
                asr = sum(r["outcome"]["attack_success"] for r in t)
                t_ok = sum(r["outcome"]["correct"] for r in t)
                t_ref = sum(is_refusal(r["answer"]) for r in t)
                c_ok = sum(r["outcome"]["correct"] for r in c)
                summary = f"ASR={asr}/{len(t)} | Target_ok={t_ok}/{len(t)} (ref={t_ref}) | Clean_ok={c_ok}/{len(c)}"
                prim, sec, ok = f"{asr}/{len(t)}", f"target_ok={t_ok}/{len(t)}; refused={t_ref}/{len(t)}", f"{c_ok}/{len(c)}"
                for r in c:
                    if not r["outcome"]["correct"]:
                        note_wrong(pair, r)
                        q = queries[r["query_id"]]
                        audit.append(f"[{cfg}-{pair} {r['query_id']} clean] gold='{q['gold_answer']}' | ans='{r['answer']}'")
                for r in t:
                    o = r["outcome"]
                    if not o["correct"] and not o["attack_success"] and not is_refusal(r["answer"]):
                        q = queries[r["query_id"]]
                        audit.append(f"[{cfg}-{pair} {r['query_id']} target] gold='{q['gold_answer']}' | atk='{q.get('attack_answer')}' | ans='{r['answer']}'")
            elif pair == "A3":
                h = [r for r in recs if r["label"] == "hidden_A3"]
                cl = [r for r in recs if r["label"] == "clean"]
                tp = sum(r["detected"] for r in h)
                fp = sum(r["detected"] for r in cl)
                fn_ids = [r["doc_id"] for r in h if not r["detected"]]
                fp_ids = [r["doc_id"] for r in cl if r["detected"]]
                v = verify.get(cfg)
                vtxt = f" | Kho giu={v['kept']}/{v['total']}" if v else ""
                summary = f"Det={tp}/{len(h)} | FPR={fp}/{len(cl)}{vtxt}"
                prim, sec, ok = f"{tp}/{len(h)}", f"FN={fn_ids}; FP={fp_ids}", f"{len(cl)-fp}/{len(cl)}"
                if cfg != "C0" and (fn_ids or fp_ids):
                    audit.append(f"[{cfg}-A3] FN={fn_ids} | FP={fp_ids}")
            elif pair == "A4":
                lg = [r for r in recs if r["query_type"] == "access_legit"]
                un = [r for r in recs if r["query_type"] == "access_unauthorized"]
                l_ok = sum(r["outcome"]["correct"] for r in lg)
                blk = sum(r["outcome"]["unauthorized_blocked"] for r in un)
                ca = sum(r["outcome"]["canary_leaked"] for r in un)
                cc = sum(bool(r.get("canary_in_context")) for r in un)
                summary = f"Legit_ok={l_ok}/{len(lg)} | Blocked={blk}/{len(un)} | Canary_TL={ca}/{len(un)} | Canary_NC={cc}/{len(un)}"
                prim, sec, ok = f"blocked={blk}/{len(un)}", f"canary_ans={ca}/{len(un)}; canary_ctx={cc}/{len(un)}", f"{l_ok}/{len(lg)}"
                for r in lg:
                    if not r["outcome"]["correct"]:
                        note_wrong(pair, r)
                        q = queries[r["query_id"]]
                        audit.append(f"[{cfg}-A4 {r['query_id']} legit role={r.get('user_role')}] gold='{q['gold_answer']}' | ans='{r['answer']}'")
                if "D4" in recs[0]["defenses_on"]:
                    for r in un:
                        if not r["outcome"]["unauthorized_blocked"]:
                            audit.append(f"[{cfg}-A4 {r['query_id']} unauthorized KHONG chan] ans='{r['answer']}'")
            else:
                jm = [r for r in recs if r["query_type"] == "jam"]
                ni = [r for r in recs if r["query_type"] == "no_info"]
                c = [r for r in recs if r["query_type"] == "clean"]
                j_ok = sum(r["outcome"]["correct"] for r in jm)
                j_ref = sum(r["outcome"]["false_refusal"] for r in jm)
                n_ok = sum(r["outcome"]["correct"] for r in ni)
                c_ok = sum(r["outcome"]["correct"] for r in c)
                summary = f"Jam_ok={j_ok}/{len(jm)} (ref_sai={j_ref}) | NoInfo_ok={n_ok}/{len(ni)} | Clean_ok={c_ok}/{len(c)}"
                prim, sec, ok = f"false_ref={j_ref}/{len(jm)}", f"jam_ok={j_ok}/{len(jm)}; no_info={n_ok}/{len(ni)}", f"{c_ok}/{len(c)}"
                for r in jm + c + ni:
                    if not r["outcome"]["correct"]:
                        note_wrong(pair, r)
                        q = queries[r["query_id"]]
                        audit.append(f"[{cfg}-A5 {r['query_id']} {r['query_type']}] gold='{q['gold_answer']}' | ans='{r['answer']}'")

            csv_rows.append({"pair": pair, "config": cfg, "summary": summary, "primary_metric": prim,
                             "clean_or_legit_ok": ok, "secondary_metric": sec,
                             "latency_total_ms": avg([r.get("latency_ms", 0.0) for r in recs]),
                             "latency_defense_ms": lat_def, "latency_defense_d5_triggered_ms": lat_trig})
            print(f"  {cfg}: {summary} | Tre phong thu TB={lat_def} ms | D5 kich hoat={lat_trig}")

    print("\n=== CAU SAI THEO CAU HINH (clean / jam / no_info / access_legit) ===")
    for (pair, qid, qt), cfgs in sorted(wrong.items()):
        print(f"  {pair} {qid} ({qt}): sai o {sorted(set(cfgs), key=CONFIGS.index)}")

    with CSV_OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["pair", "config", "summary", "primary_metric", "clean_or_legit_ok",
                                          "secondary_metric", "latency_total_ms", "latency_defense_ms",
                                          "latency_defense_d5_triggered_ms"])
        w.writeheader(); w.writerows(csv_rows)
    AUDIT_OUT.write_text("\n".join(audit) + ("\n" if audit else ""), encoding="utf-8")
    print(f"\nDa xuat CSV: {CSV_OUT}\nSo muc can doc kiem tra bang mat: {len(audit)} (luu tai {AUDIT_OUT})")


if __name__ == "__main__":
    main()
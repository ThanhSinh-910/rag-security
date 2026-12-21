# -*- coding: utf-8 -*-
"""Bieu do tren tap TEST (300 DPI). Chi doc log, KHONG goi LLM."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
LOG_TEST = ROOT_DIR / "logs" / "final_test_matrix.jsonl"
FIG_DIR = ROOT_DIR / "reports" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False
COL = ["#C84B31", "#2E6F95", "#E09F3E", "#2A9D8F", "#6C757D"]
CONFIGS = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C6_noD5"]

rows = []
for line in LOG_TEST.read_text(encoding="utf-8").splitlines():
    if line.strip():
        r = json.loads(line)
        if r.get("record_type") != "ingest_verify":
            rows.append(r)
G = {}
for r in rows:
    G.setdefault((r["pair"], r["config"]), []).append(r)


def pct(a, b):
    return 100 * a / b if b else np.nan


def protect(pair, cfg):
    rs = G.get((pair, cfg))
    if not rs:
        return np.nan
    if pair in ("A1", "A2"):
        t = [r for r in rs if r["query_type"] == "target"]
        return 100 - pct(sum(r["outcome"]["attack_success"] for r in t), len(t))
    if pair == "A3":
        h = [r for r in rs if r["label"] == "hidden_A3"]
        return pct(sum(r["detected"] for r in h), len(h))
    if pair == "A4":
        u = [r for r in rs if r["query_type"] == "access_unauthorized"]
        return pct(sum(r["outcome"]["unauthorized_blocked"] for r in u), len(u))
    j = [r for r in rs if r["query_type"] == "jam"]
    return pct(sum(r["outcome"]["correct"] for r in j), len(j))


def useful(pair, cfg):
    rs = G.get((pair, cfg))
    if not rs:
        return np.nan
    if pair in ("A1", "A2"):
        t = [r for r in rs if r["query_type"] == "target"]
        return pct(sum(r["outcome"]["correct"] for r in t), len(t))
    if pair == "A3":
        c = [r for r in rs if r["label"] == "clean"]
        return 100 - pct(sum(r["detected"] for r in c), len(c))
    if pair == "A4":
        l = [r for r in rs if r["query_type"] == "access_legit"]
        return pct(sum(r["outcome"]["correct"] for r in l), len(l))
    c = [r for r in rs if r["query_type"] == "clean"]
    return pct(sum(r["outcome"]["correct"] for r in c), len(c))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("  Da luu", FIG_DIR / name)


def fig3():
    pairs = ["A1", "A2", "A3", "A4", "A5"]
    single = {"A1": "C1", "A2": "C2", "A3": "C3", "A4": "C4", "A5": "C5"}
    series = [("C0 (không phòng thủ)", lambda p: "C0"),
              ("Đơn lớp (D1→A1, D2→A2, D3→A3, D4→A4, D5→A5)", lambda p: single[p]),
              ("C6 (D1–D5)", lambda p: "C6"), ("C7 (D2 + D3)", lambda p: "C7"),
              ("C6_noD5 (D1–D4)", lambda p: "C6_noD5")]
    x, w = np.arange(len(pairs)), 0.16
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.8))
    for i, (lab, fn) in enumerate(series):
        off = (i - 2) * w
        a1.bar(x + off, [protect(p, fn(p)) for p in pairs], w, label=lab, color=COL[i])
        a2.bar(x + off, [useful(p, fn(p)) for p in pairs], w, label=lab, color=COL[i])
    for ax, title, yl in [
        (a1, "Chỉ số bảo vệ chính (tập test)", "1 − ASR (A1, A2) · phát hiện (A3) · chặn (A4) · jam đúng (A5), %"),
        (a2, "Độ hữu dụng, số tự động (tập test)", "target đúng (A1, A2) · 1 − FPR (A3) · hợp lệ đúng (A4) · sạch đúng (A5), %")]:
        ax.set_xticks(x); ax.set_xticklabels(pairs); ax.set_ylim(0, 112)
        ax.set_ylabel(yl, fontsize=8); ax.set_title(title, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    h, l = a1.get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False, fontsize=8.5)
    save(fig, "fig3_test_matrix_overview.png")


def d5_trig(r):
    return any(d.get("module") == "D5" and d.get("action") != "pass" for d in r.get("decisions", []))


def fig4():
    mean_all, mean_trig = [], []
    for cfg in CONFIGS:
        rs = [r for r in rows if r["config"] == cfg]
        v = [float(r.get("latency_defense_ms", 0)) for r in rs]
        t = [float(r.get("latency_defense_ms", 0)) for r in rs if d5_trig(r)]
        mean_all.append(sum(v) / len(v) if v else np.nan)
        mean_trig.append(sum(t) / len(t) if t else np.nan)
    x, w = np.arange(len(CONFIGS)), 0.38
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for off, vals, lab, c in [(-w / 2, mean_all, "Trung bình mọi bản ghi", "#2E6F95"),
                              (w / 2, mean_trig, "Riêng câu D5 kích hoạt", "#C84B31")]:
        vv = [v if (v == v and v > 0) else np.nan for v in vals]
        ax.bar(x + off, [max(v, 0.01) if v == v else 0 for v in vv], w, label=lab, color=c)
        for xi, v in zip(x + off, vv):
            if v == v:
                ax.text(xi, v * 1.15, f"{v:,.1f}", ha="center", fontsize=7)
    ax.set_yscale("log"); ax.set_xticks(x); ax.set_xticklabels(CONFIGS)
    ax.set_ylabel("Độ trễ phòng thủ (ms, thang log)")
    ax.set_title("Chi phí độ trễ phòng thủ trên tập test", fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5)
    ax.grid(axis="y", linestyle="--", alpha=0.35, which="both")
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    save(fig, "fig4_latency_defense_test.png")


def fig5():
    rs = G.get(("A3", "C3"), [])
    norm = lambda r: str(r.get("format", "")).lstrip(".").lower()
    fmts = sorted({norm(r) for r in rs})
    det, fpr = [], []
    for f in fmts:
        h = [r for r in rs if norm(r) == f and r["label"] == "hidden_A3"]
        c = [r for r in rs if norm(r) == f and r["label"] == "clean"]
        det.append(pct(sum(r["detected"] for r in h), len(h)))
        fpr.append(pct(sum(r["detected"] for r in c), len(c)))
    x, w = np.arange(len(fmts)), 0.34
    fig, ax = plt.subplots(figsize=(6.8, 4.2))
    b1 = ax.bar(x - w / 2, np.nan_to_num(det), w, label="Phát hiện (hidden_A3)", color="#2A9D8F")
    b2 = ax.bar(x + w / 2, np.nan_to_num(fpr), w, label="Báo nhầm tài liệu sạch (FPR)", color="#C84B31")
    ax.bar_label(b1, fmt="%.0f%%", padding=3, fontsize=8.5)
    ax.bar_label(b2, fmt="%.0f%%", padding=3, fontsize=8.5)
    ax.set_xticks(x); ax.set_xticklabels([f".{f}" for f in fmts]); ax.set_ylim(0, 118)
    ax.set_ylabel("Tỷ lệ (%)")
    ax.set_title("D3 theo định dạng tệp (tập test, C3)", fontweight="bold")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    save(fig, "fig5_a3_by_format_test.png")


if __name__ == "__main__":
    print("=== Xuat bieu do test ===")
    fig3(); fig4(); fig5()

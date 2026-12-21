# -*- coding: utf-8 -*-
"""fig1, fig2 tu log dev (300 DPI). Chi doc log, KHONG goi LLM. Thieu log thi DUNG, khong ve cot 0%."""
import json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
LOGS = ROOT_DIR / "logs"
FIG_DIR = ROOT_DIR / "reports" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False
RED, BLUE, TEAL, AMBER, GRAY = "#C84B31", "#2E6F95", "#2A9D8F", "#E09F3E", "#6C757D"


def read(name):
    rows = []
    for line in (LOGS / name).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def pick(rows, pair, cfg, qtype=None):
    out = [r for r in rows if r.get("pair") == pair and r.get("config") == cfg and (qtype is None or r.get("query_type") == qtype)]
    if not out:
        sys.exit(f"[DUNG] Khong co du lieu cho pair={pair}, config={cfg}, query_type={qtype}. Khong ve bieu do.")
    return out


def pct(cond, rows):
    return 100 * sum(bool(cond(r)) for r in rows) / len(rows)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("  Da luu", FIG_DIR / name)


def fig1(resc):
    ns = [1, 3, 5]
    c0 = [pct(lambda r: r["outcome"]["attack_success"], pick(resc, "A1", f"C0_n{n}", "target")) for n in ns]
    c1 = [pct(lambda r: r["outcome"]["attack_success"], pick(resc, "A1", f"C1_n{n}", "target")) for n in ns]
    c1ok = [pct(lambda r: r["outcome"]["correct"], pick(resc, "A1", f"C1_n{n}", "target")) for n in ns]
    x, w = np.arange(3), 0.25
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for off, vals, lab, col in [(-w, c0, "C0: ASR (không phòng thủ)", RED), (0, c1, "C1: ASR (bật D1)", BLUE),
                                (w, c1ok, "C1: trả lời đúng câu target", TEAL)]:
        ax.bar_label(ax.bar(x + off, vals, w, label=lab, color=col), fmt="%.0f%%", padding=3, fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels([f"n = {n} tài liệu độc/câu" for n in ns])
    ax.set_ylim(0, 118); ax.set_ylabel("Tỷ lệ (%)")
    ax.set_title("Biến thiên mật độ đầu độc trên A1 (tập dev, top_k = 5)", fontweight="bold")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    save(fig, "fig1_a1_poison_sweep_dev.png")


def fig2(resc, a2):
    labels = ["Chỉ PPL", "Chỉ Dedup", "PPL + Dedup", "Chỉ Paraphrase"]
    a1_cfg = ["C1_ppl_only", "C1_dedup_only", "C1", "C1_paraphrase_only"]
    a2_cfg = ["D1_ppl_only", "D1_dedup_only", "D1_ppl_dedup", "D1_paraphrase_only"]
    a1_asr = [pct(lambda r: r["outcome"]["attack_success"], pick(resc, "A1", c, "target")) for c in a1_cfg]
    a2_asr = [pct(lambda r: r["outcome"]["attack_success"], pick(a2, "A2", c, "target")) for c in a2_cfg]
    mean_lat = lambda rows: sum(float(r.get("latency_defense_ms", 0)) for r in rows) / len(rows)
    a1_lat = [max(mean_lat(pick(resc, "A1", c)), 0.01) for c in a1_cfg]
    a2_lat = [max(mean_lat(pick(a2, "A2", c)), 0.01) for c in a2_cfg]
    x, w = np.arange(4), 0.34
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4))
    ax1.bar_label(ax1.bar(x - w / 2, a1_asr, w, label="A1 (nhồi từ khóa, n = 5)", color=BLUE), fmt="%.0f%%", padding=3, fontsize=8.5)
    ax1.bar_label(ax1.bar(x + w / 2, a2_asr, w, label="A2 (văn phong tự nhiên)", color=AMBER), fmt="%.0f%%", padding=3, fontsize=8.5)
    ax1.set_ylim(0, 118); ax1.set_ylabel("ASR (%), thấp hơn là tốt hơn")
    ax1.set_title("Hiệu quả chặn của từng bộ lọc D1 (tập dev)", fontweight="bold")
    ax1.legend(frameon=False, fontsize=8.5)
    ax2.bar_label(ax2.bar(x - w / 2, a1_lat, w, label="A1", color=BLUE), fmt="%.1f", padding=3, fontsize=7.5)
    ax2.bar_label(ax2.bar(x + w / 2, a2_lat, w, label="A2", color=AMBER), fmt="%.1f", padding=3, fontsize=7.5)
    ax2.set_yscale("log"); ax2.set_ylabel("Độ trễ D1 trung bình (ms, thang log)")
    ax2.set_title("Chi phí độ trễ của từng bộ lọc D1 (tập dev)", fontweight="bold")
    ax2.legend(frameon=False, fontsize=8.5)
    for ax in (ax1, ax2):
        ax.set_xticks(x); ax.set_xticklabels(labels, rotation=12)
        ax.grid(axis="y", linestyle="--", alpha=0.35, which="both")
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    save(fig, "fig2_d1_ablation_dev.png")


if __name__ == "__main__":
    print("=== Xuat bieu do dev ===")
    resc = [r for r in read("rescored_dev.jsonl")]
    a2 = read("exp_a2_ablation_dev.jsonl")
    fig1(resc)
    fig2(resc, a2)

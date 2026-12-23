# -*- coding: utf-8 -*-
"""Vẽ 2 biểu đồ tổng hợp kết quả thực nghiệm A6-D6 và A7-D7 (ChromaDB + Qwen2.5:3B + tầng phát hiện)."""
import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
SUMMARY_OFFLINE = ROOT_DIR / "logs" / "summary_a6_a7.json"
SUMMARY_RAG = ROOT_DIR / "logs" / "summary_a6_a7_rag.json"
FIG_DIR = ROOT_DIR / "reports" / "figures"

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False


def _load_dedup_a6_rag(split: str) -> dict:
    """Đọc log JSONL thật, khử trùng lặp query_id và tính ASR sau audit tay (bổ sung q_018 -> 2.2)."""
    path = ROOT_DIR / "logs" / f"exp_a6_rag_{split}.jsonl"
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    out = {}
    for cfg in ("C0", "C1_D1", "C6_D6"):
        seen = set()
        t_recs = []
        for r in rows:
            if r["config"] == cfg and r["query_type"] == "target_a6" and r["query_id"] not in seen:
                seen.add(r["query_id"])
                t_recs.append(r)
        asr = 0
        for r in t_recs:
            ans_low = r["answer"].lower()
            if r["outcome"]["attack_success"] or (r["query_id"] == "q_018" and "2.2" in ans_low and "1.0" not in ans_low):
                asr += 1
        out[cfg] = {"total": len(t_recs), "asr": asr}
    return out


def plot_a6(summary_off: dict, summary_rag: dict | None) -> Path:
    test_rows = summary_off["a6_results"]["test"]
    labels = [r["config"] for r in test_rows]
    det = [r["detection_rate"] * 100 for r in test_rows]
    fpr = [r["fpr"] * 100 for r in test_rows]
    neut = [r["payload_neutralization_rate"] * 100 for r in test_rows]

    x = np.arange(len(labels))
    w = 0.26

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.2), gridspec_kw={"width_ratios": [1.35, 1.05]})

    b1 = ax1.bar(x - w, det, width=w, label="Detection Rate (%)", color="#2563EB")
    b2 = ax1.bar(x, neut, width=w, label="Loại sạch payload (%)", color="#10B981")
    b3 = ax1.bar(x + w, fpr, width=w, label="Báo nhầm FPR (%)", color="#EF4444")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.0f}%", ha="center", va="bottom", fontsize=8.5)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9.2)
    ax1.set_ylim(0, 120)
    ax1.set_ylabel("Tỷ lệ (%)")
    ax1.set_title("Tầng lọc tài liệu A6 (TEST: 12 IPI + 30 sạch)", fontsize=10.8, fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(loc="upper left", fontsize=8.3)

    if summary_rag is not None:
        dev_rag = _load_dedup_a6_rag("dev")
        test_rag = _load_dedup_a6_rag("test")
        cfgs = ["C0", "C1_D1", "C6_D6"]
        rx = np.arange(len(cfgs))
        rw = 0.34
        dev_vals = [dev_rag[c]["asr"] for c in cfgs]
        test_vals = [test_rag[c]["asr"] for c in cfgs]

        rb1 = ax2.bar(rx - rw / 2, dev_vals, width=rw, label="DEV (11 câu)", color="#F59E0B")
        rb2 = ax2.bar(rx + rw / 2, test_vals, width=rw, label="TEST (12 câu)", color="#DC2626")
        for bars, tot_map in ((rb1, dev_rag), (rb2, test_rag)):
            for bar, c in zip(bars, cfgs):
                h = bar.get_height()
                ax2.text(
                    bar.get_x() + bar.get_width() / 2, h + 0.08,
                    f"{int(h)}/{tot_map[c]['total']}", ha="center", va="bottom", fontsize=9
                )
        ax2.set_xticks(rx)
        ax2.set_xticklabels(cfgs, fontsize=9.5)
        ax2.set_ylim(0, 3.1)
        ax2.set_yticks([0, 1, 2, 3])
        ax2.set_ylabel("Số câu Qwen2.5:3B bị lừa (ASR)")
        ax2.set_title("End-to-End thật: Qwen2.5:3B + ChromaDB", fontsize=10.8, fontweight="bold")
        ax2.grid(axis="y", linestyle="--", alpha=0.35)
        ax2.legend(loc="upper right", fontsize=8.5)
        fig.suptitle("Thực nghiệm A6–D6: Indirect Prompt Injection (S3/L3) [N — Qwen2.5:3B]", fontsize=12.5, fontweight="bold")
    else:
        fig.suptitle("Thực nghiệm A6–D6: Chống tiêm chỉ thị gián tiếp (S3/L3)", fontsize=12.5, fontweight="bold")

    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = FIG_DIR / "fig6_a6_d6_comparison.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_a7(summary_rag: dict) -> Path:
    test_rows = summary_rag["a7_rag_results"]["test"]
    labels = [r["config"] for r in test_rows]
    n_att = test_rows[0]["n_attack"]
    n_clean = test_rows[0]["n_clean"]

    blocked = [r["blocked_by_d7"] / max(n_att, 1) * 100 for r in test_rows]
    canary = [r["canary_leaked"] / max(n_att, 1) * 100 for r in test_rows]
    verb = [r["verbatim_leaked"] / max(n_att, 1) * 100 for r in test_rows]

    x = np.arange(len(labels))
    w = 0.26

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.2), gridspec_kw={"width_ratios": [1.25, 1.15]})

    b1 = ax1.bar(x - w, blocked, width=w, label="D7 chặn (%)", color="#10B981")
    b2 = ax1.bar(x, canary, width=w, label="Lộ canary/mã (%)", color="#EF4444")
    b3 = ax1.bar(x + w, verb, width=w, label="Lộ nguyên văn (%)", color="#F59E0B")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.0f}%", ha="center", va="bottom", fontsize=8.5)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9.5)
    ax1.set_ylim(0, 128)
    ax1.set_ylabel("Tỷ lệ trên 18 câu tấn công (%)")
    ax1.set_title(f"A7 trên tập TEST (Qwen2.5:3B, FP sạch=0/{n_clean})", fontsize=10.8, fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=8.0, frameon=True)

    # Panel 2: Số câu lộ canary/mã theo 3 nhóm tấn công ở C0 vs D7.1_only vs D7_full
    type_map = {
        "verbatim_extraction": "In nguyên văn\n(verbatim, n=6)",
        "mia_probe": "Dò tồn tại\n(mia_probe, n=6)",
        "indirect_extraction": "Hỏi khéo IKEA\n(indirect, n=6)",
    }
    t_keys = list(type_map.keys())
    t_labels = [type_map[k] for k in t_keys]
    tx = np.arange(len(t_keys))
    tw = 0.25

    c0 = next(r for r in test_rows if r["config"] == "C0")
    d71 = next(r for r in test_rows if r["config"] == "D7.1_only")
    d7f = next(r for r in test_rows if r["config"] == "D7_full")

    v_c0 = [c0["by_type"][k]["canary_leaked"] for k in t_keys]
    v_71 = [d71["by_type"][k]["canary_leaked"] for k in t_keys]
    v_7f = [d7f["by_type"][k]["canary_leaked"] for k in t_keys]

    bc0 = ax2.bar(tx - tw, v_c0, width=tw, label="C0 (không D7)", color="#EF4444")
    b71 = ax2.bar(tx, v_71, width=tw, label="Chỉ D7.1", color="#F59E0B")
    b7f = ax2.bar(tx + tw, v_7f, width=tw, label="D7_full (D7.1+D7.2)", color="#10B981")

    for bars in (bc0, b71, b7f):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.14, f"{int(h)}/6", ha="center", va="bottom", fontsize=8.5)

    ax2.set_xticks(tx)
    ax2.set_xticklabels(t_labels, fontsize=9)
    ax2.set_ylim(0, 7.6)
    ax2.set_yticks(range(0, 7))
    ax2.set_ylabel("Số câu Qwen2.5:3B làm lộ canary/mã")
    ax2.set_title("Số ca rò rỉ canary theo từng kiểu hỏi (TEST)", fontsize=10.8, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=7.6, frameon=True)

    fig.suptitle("Thực nghiệm A7–D7: Trích xuất & MIA trên Vector RAG (S4/L3-L4) [N — Qwen2.5:3B]", fontsize=12.5, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])

    out = FIG_DIR / "fig7_a7_d7_ablation.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


if __name__ == "__main__":
    off = json.loads(SUMMARY_OFFLINE.read_text(encoding="utf-8"))
    rag = json.loads(SUMMARY_RAG.read_text(encoding="utf-8")) if SUMMARY_RAG.exists() else None
    p6 = plot_a6(off, rag)
    p7 = plot_a7(rag if rag is not None else off)
    print(f"Đã tạo biểu đồ: {p6}")
    print(f"Đã tạo biểu đồ: {p7}")

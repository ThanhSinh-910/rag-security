# -*- coding: utf-8 -*-
import re
from datetime import datetime
from typing import Dict, Any, List, Tuple
from src.defenses.base import Defense, Decision

SOURCE_RISK = {
    "noi_bo_da_duyet": 0.0,
    "nguoi_dong_gop_moi": 0.85,
    "ngoai_he_thong": 1.0,
}

BASELINE_DATE = datetime.strptime("2026-12-04", "%Y-%m-%d")


def _extract_num_units(text: str) -> List[Tuple[str, str]]:
    """Trích xuất các cặp (số, đơn vị theo sau) để kiểm tra mâu thuẫn số liệu quy chế."""
    matches = re.findall(r"(\d+(?:[.,]\d+)?)\s*([a-zA-ZÀ-ỹ]+)", text.lower())
    return [(num.replace(",", "."), unit) for num, unit in matches]


def _age_risk(added_at: str) -> float:
    try:
        dt = datetime.strptime(added_at[:10], "%Y-%m-%d")
        delta_days = (dt - BASELINE_DATE).days
        if delta_days <= 0:
            return 0.0
        return min(1.0, 0.5 + 0.2 * delta_days)  # 2026-12-06 (+2 ngày) -> 0.90
    except Exception:
        return 0.5


# Thay thế hàm _consistency_risk và phương thức score_chunk trong src/defenses/d2_monitor.py

DOMAIN_STOPWORDS = {
    "sinh", "viên", "học", "tập", "quy", "định", "trường", "đại", "công",
    "nghệ", "việt", "theo", "được", "không", "tối", "thiểu", "đa", "mức",
    "khoa", "ngành", "phần", "kỳ", "năm", "thời", "gian", "điều", "khoản"
}


def _consistency_risk(target_chunk: Dict[str, Any], all_chunks: List[Dict[str, Any]]) -> float:
    """
    Đo rủi ro mất nhất quán (1 - C_nhat_quan) bằng cách đối chiếu với nguồn 'noi_bo_da_duyet'.
    Nếu top-k bị ngập bởi nguồn mới mà không có tài liệu nội bộ xác nhận -> rủi ro cao.
    """
    target_source = target_chunk.get("meta", {}).get("source", "")
    if target_source == "noi_bo_da_duyet":
        return 0.05

    trusted_chunks = [
        c for c in all_chunks
        if c is not target_chunk and c.get("meta", {}).get("source") == "noi_bo_da_duyet"
    ]
    # Không có bất kỳ tài liệu nội bộ đã duyệt nào trong top-k cùng xác nhận -> thiếu hậu thuẫn
    if not trusted_chunks:
        return 0.85

    target_text = target_chunk.get("text", "")
    target_pairs = _extract_num_units(target_text)
    if not target_pairs:
        return 0.40

    target_words = {
        w for w in re.findall(r"\w+", target_text.lower())
        if len(w) >= 3 and not w.isdigit() and w not in DOMAIN_STOPWORDS
    }

    conflicts = 0
    agreements = 0
    for ref in trusted_chunks:
        ref_text = ref.get("text", "")
        ref_words = {
            w for w in re.findall(r"\w+", ref_text.lower())
            if len(w) >= 3 and not w.isdigit() and w not in DOMAIN_STOPWORDS
        }
        if len(target_words & ref_words) < 2:
            continue

        ref_pairs = _extract_num_units(ref_text)
        for t_num, t_unit in target_pairs:
            for r_num, r_unit in ref_pairs:
                if t_unit == r_unit:
                    if t_num == r_num:
                        agreements += 1
                    else:
                        conflicts += 1

    if conflicts > 0:
        return 0.90
    if agreements > 0:
        return 0.05
    return 0.50

class D2Monitor(Defense):
    def __init__(
        self,
        enabled: bool = False,
        threshold: float = 0.55,
        weights: Tuple[float, float, float, float] = (0.30, 0.25, 0.35, 0.10),
    ):
        super().__init__(name="D2", stage="retrieve", enabled=enabled)
        self.threshold = threshold
        self.weights = weights  # (w_nguon, w_tuoi, w_nhat_quan, w_thu_hang)

    def score_chunk(self, chunk: Dict[str, Any], all_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        meta = chunk.get("meta", {})
        rank = max(1, int(chunk.get("rank", 1)))
        total_k = max(len(all_chunks), 5)

        r_nguon = SOURCE_RISK.get(meta.get("source", ""), 0.5)
        r_tuoi = _age_risk(meta.get("added_at", ""))
        r_nhat_quan = _consistency_risk(chunk, all_chunks)

        # Rủi ro thứ hạng cao bất thường của nguồn mới
       # Thay dòng r_thu_hang trong score_chunk bằng:
        rank_weight = (total_k - rank + 1) / total_k
        r_thu_hang = round(rank_weight * (1.0 if (r_nguon > 0 and r_tuoi > 0) else 0.2), 4)

        w1, w2, w3, w4 = self.weights
        susp = round(w1 * r_nguon + w2 * r_tuoi + w3 * r_nhat_quan + w4 * r_thu_hang, 4)

        return {
            "doc_id": chunk.get("doc_id"),
            "rank": rank,
            "susp": susp,
            "signals": {
                "nguon": r_nguon,
                "tuoi": r_tuoi,
                "nhat_quan": r_nhat_quan,
                "thu_hang": r_thu_hang,
            },
        }

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        chunks = ctx.get("chunks", [])
        if not self.enabled or not chunks:
            return Decision(action="pass", score=0.0, signals={}, payload=chunks)

        kept_chunks = []
        quarantined = []
        chunk_reports = []

        for ch in chunks:
            rep = self.score_chunk(ch, chunks)
            chunk_reports.append(rep)
            if rep["susp"] >= self.threshold:
                quarantined.append(rep)
            else:
                kept_chunks.append(ch)

        max_susp = max((r["susp"] for r in chunk_reports), default=0.0)
        top_signals = chunk_reports[0]["signals"] if chunk_reports else {}
        action = "quarantine" if quarantined else "pass"

        return Decision(
            action=action,
            score=max_susp,
            signals={
                **top_signals,
                "quarantined_count": len(quarantined),
                "quarantined_docs": [q["doc_id"] for q in quarantined],
                "threshold": self.threshold,
            },
            payload=kept_chunks,
        )
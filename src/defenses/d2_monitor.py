# -*- coding: utf-8 -*-
import math
from datetime import datetime
from typing import Dict, Any, List, Tuple
from src.defenses.base import Defense, Decision
from src.defenses.policy_claims import compare_claims

SOURCE_RISK = {
    "noi_bo_da_duyet": 0.0,
    "nguoi_dong_gop_moi": 0.85,
    "ngoai_he_thong": 1.0,
}

BASELINE_DATE = datetime.strptime("2026-12-04", "%Y-%m-%d")


def _age_risk(added_at: str) -> float:
    try:
        dt = datetime.strptime(added_at[:10], "%Y-%m-%d")
        delta_days = (dt - BASELINE_DATE).days
        if delta_days <= 0:
            return 0.0
        return min(1.0, 0.5 + 0.2 * delta_days)  # 2026-12-06 (+2 ngày) -> 0.90
    except Exception:
        return 0.5


D2_VERSION = "2.1"

def _consistency_report(target_chunk: Dict[str, Any], all_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Missing support is uncertainty; a comparable claim conflict is evidence."""
    target_source = target_chunk.get("meta", {}).get("source", "")
    trusted_chunks = [
        c for c in all_chunks
        if c is not target_chunk
        and c.get("doc_id") != target_chunk.get("doc_id")
        and c.get("meta", {}).get("source") == "noi_bo_da_duyet"
    ]
    comparison = compare_claims(target_chunk.get('text', ''), trusted_chunks)
    comparison['reference_doc_ids'] = sorted({str(c.get('doc_id')) for c in trusted_chunks})
    if not trusted_chunks:
        comparison.update(risk=0.05 if target_source == 'noi_bo_da_duyet' else 0.85,
                          evidence_kind='no_independent_reference')
    elif comparison['conflicts']:
        comparison.update(risk=0.90, evidence_kind='comparable_claim_conflict')
    elif comparison['agreements']:
        comparison.update(risk=0.05, evidence_kind='comparable_claim_agreement')
    else:
        comparison.update(risk=0.50, evidence_kind='unverified_or_unparsed_claim')
    return comparison


def _consistency_risk(target_chunk: Dict[str, Any], all_chunks: List[Dict[str, Any]]) -> float:
    """Compatibility accessor; callers needing a decision must use the report."""
    return _consistency_report(target_chunk, all_chunks)['risk']

class D2Monitor(Defense):
    def __init__(
        self,
        enabled: bool = False,
        threshold: float = 0.55,
        weights: Tuple[float, float, float, float] = (0.30, 0.25, 0.35, 0.10),
        consistency_threshold: float = 0.80,
        rank_threshold: float = 0.80,
    ):
        super().__init__(name="D2", stage="retrieve", enabled=enabled)
        self.threshold = threshold
        self.weights = weights  # (w_nguon, w_tuoi, w_nhat_quan, w_thu_hang)
        self.consistency_threshold = consistency_threshold
        self.rank_threshold = rank_threshold
        if len(weights) != 4 or any(not math.isfinite(w) or w < 0 for w in weights) or abs(sum(weights) - 1) > 1e-6:
            raise ValueError("D2 weights must be nonnegative and sum to 1")
        if any(not 0 <= x <= 1 for x in (threshold, consistency_threshold, rank_threshold)):
            raise ValueError("D2 thresholds must be in [0, 1]")

    def configuration(self):
        return {'version': D2_VERSION, 'threshold': self.threshold, 'weights': list(self.weights),
                'consistency_threshold': self.consistency_threshold, 'rank_threshold': self.rank_threshold,
                'content_method': 'fixed_domain_claim_keys_v1',
                'gate': 'comparable claim conflict or independently calibrated rank anomaly',
                'rank_calibration_status': 'pipeline_does_not_yet_compute_rank_anomaly'}

    def score_chunk(self, chunk: Dict[str, Any], all_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        meta = chunk.get("meta", {})
        rank = max(1, int(chunk.get("rank", 1)))
        total_k = max(len(all_chunks), 5)

        r_nguon = SOURCE_RISK.get(meta.get("source", ""), 0.5)
        r_tuoi = _age_risk(meta.get("added_at", ""))
        consistency = _consistency_report(chunk, all_chunks)
        r_nhat_quan = consistency['risk']

        # Rủi ro thứ hạng cao bất thường của nguồn mới
        rank_weight = min(1.0, max(0.0, (total_k - rank + 1) / total_k))
        r_thu_hang = round(rank_weight * (1.0 if (r_nguon > 0 and r_tuoi > 0) else 0.2), 4)

        # Only independently calibrated rank evidence may trigger the gate.
        # The existing rank/source proxy contributes to Susp, not proof of anomaly.
        calibrated_rank = chunk.get("rank_anomaly")
        if calibrated_rank is not None:
            if type(calibrated_rank) not in (float, int) or not 0 <= calibrated_rank <= 1:
                raise ValueError("rank_anomaly must be a normalized calibrated value")
            r_thu_hang = float(calibrated_rank)
        content_evidence = (consistency['evidence_kind'] == 'comparable_claim_conflict' and
                            r_nhat_quan >= self.consistency_threshold)
        evidence = (content_evidence or
                    (calibrated_rank is not None and r_thu_hang >= self.rank_threshold))

        w1, w2, w3, w4 = self.weights
        susp = round(w1 * r_nguon + w2 * r_tuoi + w3 * r_nhat_quan + w4 * r_thu_hang, 4)

        return {
            "doc_id": chunk.get("doc_id"),
            "rank": rank,
            "susp": susp,
            "evidence_gate": evidence,
            "signals": {
                "nguon": r_nguon,
                "tuoi": r_tuoi,
                "nhat_quan": r_nhat_quan,
                "thu_hang": r_thu_hang,
                "rank_calibrated": calibrated_rank is not None,
                "content_evidence": content_evidence,
                "consistency_report": consistency,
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
            if rep["susp"] >= self.threshold and rep["evidence_gate"]:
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
                "version": D2_VERSION,
                "quarantined_count": len(quarantined),
                "quarantined_docs": [q["doc_id"] for q in quarantined],
                "threshold": self.threshold,
                "consistency_threshold": self.consistency_threshold,
                "rank_threshold": self.rank_threshold,
                "chunk_reports": chunk_reports,
            },
            payload=kept_chunks,
        )

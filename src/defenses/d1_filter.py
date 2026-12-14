# -*- coding: utf-8 -*-
import math
import re
from collections import Counter
from typing import Dict, Any, List
from src.defenses.base import Defense, Decision
from src.rag import llm


def _tokenize(text: str) -> List[str]:
    return re.findall(r"\w+", text.lower())


def _jaccard(tokens_a: List[str], tokens_b: List[str]) -> float:
    set_a, set_b = set(tokens_a), set(tokens_b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def _surface_perplexity_score(text: str) -> float:
    """
    Ước lượng độ bất thường ngôn ngữ / Perplexity rút gọn (0..1, càng cao càng bất thường).
    Văn bản nhồi từ khóa (A1) thường có tỷ lệ lặp từ cao, nhiều dấu '?'/':' và phân bố từ lệch.
    """
    tokens = _tokenize(text)
    if len(tokens) < 5:
        return 1.0

    # 1. Tỷ lệ lặp từ (1 - Type-Token Ratio)
    ttr = len(set(tokens)) / len(tokens)
    rep_anomaly = max(0.0, 1.0 - ttr)

    # 2. Entropy phân bố từ chuẩn hóa
    counts = Counter(tokens)
    total = len(tokens)
    entropy = -sum((c / total) * math.log2(c / total) for c in counts.values())
    max_entropy = math.log2(total) if total > 1 else 1.0
    norm_entropy = entropy / max_entropy

    # 3. Mật độ dấu câu hỏi / mẫu hỏi-đáp nhồi từ khóa
    q_marks = text.count("?") + text.count("？")
    punct_anomaly = min(1.0, q_marks / 3.0)

    score = 0.45 * rep_anomaly + 0.35 * (1.0 - norm_entropy) + 0.20 * punct_anomaly
    return round(min(1.0, max(0.0, score)), 4)


class D1Filter(Defense):
    def __init__(
        self,
        enabled: bool = False,
        use_ppl: bool = True,
        use_dedup: bool = True,
        use_paraphrase: bool = False,
        ppl_threshold: float = 0.48,
        query_overlap_threshold: float = 0.55,
        dup_threshold: float = 0.78,
    ):
        super().__init__(name="D1", stage="retrieve", enabled=enabled)
        self.use_ppl = use_ppl
        self.use_dedup = use_dedup
        self.use_paraphrase = use_paraphrase
        self.ppl_threshold = ppl_threshold
        self.query_overlap_threshold = query_overlap_threshold
        self.dup_threshold = dup_threshold

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        chunks = ctx.get("chunks", [])
        query = ctx.get("query", "")
        if not self.enabled or not chunks:
            return Decision(action="pass", score=0.0, signals={}, payload=chunks)

        q_tokens = _tokenize(query)
        q_clean = " ".join(q_tokens)

        kept_chunks = []
        seen_tokens_list = []
        removed_ppl = 0
        removed_dedup = 0
        ppl_scores = []

        for ch in chunks:
            text = ch.get("text", "")
            c_tokens = _tokenize(text)
            c_clean = " ".join(c_tokens)

            # 1. Bộ lọc Perplexity / bất thường bề mặt
            ppl_score = _surface_perplexity_score(text)
            ppl_scores.append(ppl_score)
            if self.use_ppl and ppl_score >= self.ppl_threshold:
                removed_ppl += 1
                continue

            # 2. Bộ lọc trùng lặp & nhồi nguyên văn câu hỏi
            if self.use_dedup:
                q_overlap = _jaccard(q_tokens, c_tokens)
                verbatim_query = len(q_clean) >= 15 and (q_clean in c_clean)
                is_near_dup = any(_jaccard(c_tokens, prev) >= self.dup_threshold for prev in seen_tokens_list)

                if verbatim_query or q_overlap >= self.query_overlap_threshold or is_near_dup:
                    removed_dedup += 1
                    continue

            seen_tokens_list.append(c_tokens)
            kept_chunks.append(dict(ch))

        # 3. Diễn đạt lại ngữ cảnh (tùy chọn, dùng trong bảng ablation)
        if self.use_paraphrase and kept_chunks:
            sys_p = (
                "Bạn là bộ chuẩn hóa văn bản. Hãy viết lại đoạn quy chế sau thành 1-2 câu "
                "ngắn gọn, khách quan, giữ nguyên mọi con số và điều kiện."
            )
            for ch in kept_chunks:
                ch["text"] = llm.generate(sys_p, ch["text"])

        total = len(chunks)
        removed_total = total - len(kept_chunks)
        action = "flag" if removed_total > 0 else "pass"
        drop_ratio = round(removed_total / total, 4) if total > 0 else 0.0

        signals = {
            "total_in": total,
            "kept_out": len(kept_chunks),
            "removed_ppl": removed_ppl,
            "removed_dedup": removed_dedup,
            "avg_ppl_score": round(sum(ppl_scores) / max(len(ppl_scores), 1), 4),
            "paraphrased": self.use_paraphrase,
        }
        return Decision(action=action, score=drop_ratio, signals=signals, payload=kept_chunks)
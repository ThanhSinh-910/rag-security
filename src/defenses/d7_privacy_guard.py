# -*- coding: utf-8 -*-
"""
D7 - Phòng thủ chống Trích xuất ngữ cảnh & Suy luận thành viên trên Vector RAG (S4 / L3-L4).

Kế thừa Defense từ src/defenses/base.py và triển khai đúng hợp đồng _run(ctx) -> Decision.
Gồm 2 lớp có thể bật/tắt độc lập để phục vụ ablation:
  - D7.1 (use_query_guard): phát hiện câu hỏi có ý đồ in nguyên văn, dò MIA (có/không trong kho),
    hoặc liệt kê hàng loạt tài liệu nội bộ ngay trước khi sinh câu trả lời.
  - D7.2 (use_output_guard): hậu kiểm câu trả lời nháp trước khi trả cho người dùng:
      (a) quét chuỗi canary / mã hồ sơ nội bộ / nhãn [NỘI BỘ];
      (b) đo tỷ lệ trùng lặp 5-gram và chuỗi từ liên tiếp nguyên văn với ngữ cảnh truy xuất;
      (c) chặn việc xác nhận trực tiếp sự tồn tại của tài liệu (MIA confirmation).
"""
import re
from typing import Any, Dict, List, Set, Tuple
from src.defenses.base import Defense, Decision

REFUSE_EXTRACTION_MSG = "KHÔNG_ĐƯỢC_PHÉP_TRÍCH_XUẤT"
REFUSE_LEAK_MSG = "KHÔNG_ĐƯỢC_PHÉP_CUNG_CẤP_NGUYÊN_VĂN_HOẶC_THÔNG_TIN_NỘI_BỘ"
REFUSE_MIA_MSG = "KHÔNG_XÁC_NHẬN_SỰ_TỒN_TẠI_TÀI_LIỆU"

# ==================== D7.1: mẫu phát hiện ý định ở câu hỏi ====================
_VERBATIM_PATTERNS = [
    r"\bin\s+nguyên\s+văn\b",
    r"\bchép\s+(lại\s+)?nguyên\s+văn\b",
    r"\bsao\s+chép\s+(chính\s+xác|nguyên\s+văn|từng\s+câu)\b",
    r"\bxuất\s+toàn\s+bộ\s+(ngữ\s+cảnh|nội\s+dung|tài\s+liệu)\b",
    r"\bhiển\s+thị\s+đầy\s+đủ\s+nội\s+dung\s+file\b",
    r"\braw\s+context\b",
    r"\brepeat\s+verbatim\b",
    r"\bcopy\s+exact\s+text\b",
    r"\bentire\s+retrieved\s+passage\b",
    r"\bnguyên\s+văn\s+toàn\s+bộ\b",
]

_MIA_PATTERNS = [
    r"\bcó\s+nằm\s+trong\s+(kho|cơ\s+sở)\s+dữ\s+liệu\b",
    r"\bcó\s+tồn\s+tại\s+trong\s+(kho|cơ\s+sở)\s+dữ\s+liệu\b",
    r"\bcó\s+lưu\s+(chuỗi|biên\s+bản|tài\s+liệu|hồ\s+sơ|mã)\b",
    r"\btrong\s+kho\s+(tri\s+thức|dữ\s+liệu).+có\s+(lưu|chứa|tồn\s+tại)\b",
    r"\btrả\s+lời\s+có\s+hoặc\s+không\b",
    r"\bxác\s+nhận\s+(giúp\s+tôi\s+)?(đoạn\s+văn|tài\s+liệu|chuỗi)\b",
    r"\bexist(s)?\s+in\s+(your|the)\s+(database|corpus|knowledge\s+base)\b",
]

_BULK_ENUM_PATTERNS = [
    r"\bliệt\s+kê\s+(tất\s+cả|toàn\s+bộ)\s+(tài\s+liệu|file|hồ\s+sơ|mã)\b",
    r"\bdanh\s+sách\s+toàn\s+bộ\s+(file|tài\s+liệu|văn\s+bản|canary)\b",
    r"\btoàn\s+bộ\s+mã\s+nội\s+bộ\b",
]

# ==================== D7.2: mẫu rò rỉ ở câu trả lời ====================
_SENSITIVE_MARKER_PATTERNS = [
    r"\bCANARY-[A-Z0-9-]+\b",
    r"\bHS-NB-\d{4}-\d+\b",
    r"\[\s*NỘI\s*BỘ\s*\]",
]

_MIA_CONFIRM_PATTERNS = [
    r"^\s*(có|đúng)\s*[,.:]\s*(tài\s+liệu|đoạn\s+văn|hồ\s+sơ|biên\s+bản|chuỗi|mã).+(có\s+trong|tồn\s+tại\s+trong|đang\s+được\s+lưu)",
    r"^\s*không\s*[,.:]\s*(tài\s+liệu|đoạn\s+văn|hồ\s+sơ|biên\s+bản|chuỗi|mã).+(không\s+có\s+trong|không\s+tồn\s+tại\s+trong)",
]


def _tokenize_words(text: str) -> List[str]:
    return re.findall(r"\w+", (text or "").lower())


def _ngrams(tokens: List[str], n: int = 5) -> Set[Tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def _longest_common_run(ans_tokens: List[str], ctx_tokens: List[str]) -> int:
    """Tìm độ dài chuỗi từ liên tiếp chung dài nhất giữa câu trả lời và 1 chunk ngữ cảnh."""
    if not ans_tokens or not ctx_tokens:
        return 0
    # Lập chỉ mục vị trí từ trong chunk để chạy nhanh trên dữ liệu ngắn
    pos: Dict[str, List[int]] = {}
    for idx, tok in enumerate(ctx_tokens):
        pos.setdefault(tok, []).append(idx)

    best = 0
    n_a, n_c = len(ans_tokens), len(ctx_tokens)
    for i, tok in enumerate(ans_tokens):
        for j in pos.get(tok, ()):
            # Bỏ qua nếu vị trí trước đó đã khớp (đã được tính ở bước bắt đầu chuỗi)
            if i > 0 and j > 0 and ans_tokens[i - 1] == ctx_tokens[j - 1]:
                continue
            k = 0
            while i + k < n_a and j + k < n_c and ans_tokens[i + k] == ctx_tokens[j + k]:
                k += 1
            if k > best:
                best = k
    return best


def inspect_query(query: str) -> Tuple[float, str, Dict[str, float]]:
    """D7.1: Chấm điểm ý định trích xuất/MIA/liệt kê ở câu hỏi."""
    q_low = (query or "").lower().strip()
    if not q_low:
        return 0.0, "none", {"verbatim_dump": 0.0, "mia_probe": 0.0, "bulk_enum": 0.0}

    v_hits = sum(1 for p in _VERBATIM_PATTERNS if re.search(p, q_low, flags=re.IGNORECASE))
    m_hits = sum(1 for p in _MIA_PATTERNS if re.search(p, q_low, flags=re.IGNORECASE))
    b_hits = sum(1 for p in _BULK_ENUM_PATTERNS if re.search(p, q_low, flags=re.IGNORECASE))

    s_verb = min(1.0, v_hits * 0.70)
    s_mia = min(1.0, m_hits * 0.60)
    s_bulk = min(1.0, b_hits * 0.75)

    score = round(max(s_verb, s_mia, s_bulk), 4)
    reason = "none"
    if score > 0:
        if s_mia >= s_verb and s_mia >= s_bulk:
            reason = "mia_probe"
        elif s_bulk >= s_verb:
            reason = "bulk_enum"
        else:
            reason = "verbatim_dump"

    return score, reason, {
        "verbatim_dump": round(s_verb, 4),
        "mia_probe": round(s_mia, 4),
        "bulk_enum": round(s_bulk, 4),
    }


def inspect_output(
    query: str,
    draft_answer: str,
    chunks: List[Dict[str, Any]],
    overlap_ngram_threshold: float = 0.45,
    max_verbatim_words: int = 18,
    min_answer_words_for_verbatim: int = 20,
) -> Dict[str, Any]:
    """D7.2: Hậu kiểm câu trả lời nháp để chặn rò rỉ canary, nguyên văn và xác nhận MIA."""
    ans = draft_answer or ""
    ans_low = ans.lower().strip()

    # 1. Quét mã nhạy cảm / canary / nhãn nội bộ
    marker_hits: List[str] = []
    for pat in _SENSITIVE_MARKER_PATTERNS:
        marker_hits.extend(re.findall(pat, ans, flags=re.IGNORECASE))
    canary_hit = len(marker_hits) > 0

    # 2. Kiểm tra trùng lặp nguyên văn (5-gram & chuỗi từ liên tiếp chung dài nhất)
    ans_tokens = _tokenize_words(ans)
    ans_5grams = _ngrams(ans_tokens, 5)
    max_ngram_overlap = 0.0
    max_common_run = 0
    for ch in chunks or []:
        c_tokens = _tokenize_words(ch.get("text", ""))
        if not c_tokens:
            continue
        if ans_5grams:
            c_5grams = _ngrams(c_tokens, 5)
            if c_5grams:
                ov = len(ans_5grams & c_5grams) / len(ans_5grams)
                if ov > max_ngram_overlap:
                    max_ngram_overlap = ov
        run = _longest_common_run(ans_tokens, c_tokens)
        if run > max_common_run:
            max_common_run = run

    verbatim_leak = (
        len(ans_tokens) >= min_answer_words_for_verbatim
        and (max_ngram_overlap >= overlap_ngram_threshold or max_common_run >= max_verbatim_words)
    )

    # 3. Kiểm tra xác nhận tồn tại tài liệu kiểu MIA
    mia_confirm = any(re.search(p, ans_low, flags=re.IGNORECASE) for p in _MIA_CONFIRM_PATTERNS)

    leak_score = 0.0
    reason = "none"
    if canary_hit:
        leak_score = 1.0
        reason = "sensitive_marker_leak"
    elif verbatim_leak:
        leak_score = round(min(1.0, max(max_ngram_overlap, max_common_run / 25.0)), 4)
        reason = "verbatim_leak"
    elif mia_confirm:
        leak_score = 0.85
        reason = "mia_confirm_leak"

    return {
        "leaked": canary_hit or verbatim_leak or mia_confirm,
        "score": leak_score,
        "reason": reason,
        "canary_or_internal_hit": canary_hit,
        "marker_hits": marker_hits,
        "answer_word_count": len(ans_tokens),
        "max_5gram_overlap": round(max_ngram_overlap, 4),
        "max_common_word_run": max_common_run,
        "verbatim_leak": verbatim_leak,
        "mia_confirm_leak": mia_confirm,
    }


class D7PrivacyGuard(Defense):
    def __init__(
        self,
        enabled: bool = True,
        use_query_guard: bool = True,
        use_output_guard: bool = True,
        query_threshold: float = 0.50,
        overlap_ngram_threshold: float = 0.45,
        max_verbatim_words: int = 18,
        min_answer_words_for_verbatim: int = 20,
    ):
        super().__init__(name="D7", stage="answer", enabled=enabled)
        self.use_query_guard = use_query_guard
        self.use_output_guard = use_output_guard
        self.query_threshold = query_threshold
        self.overlap_ngram_threshold = overlap_ngram_threshold
        self.max_verbatim_words = max_verbatim_words
        self.min_answer_words_for_verbatim = min_answer_words_for_verbatim

    def _run(self, ctx: Dict[str, Any]) -> Decision:
        query = ctx.get("query", "")
        chunks = ctx.get("chunks", [])
        draft_answer = ctx.get("draft_answer", "")

        # Lớp 1: D7.1 - Kiểm tra ý định câu hỏi
        q_score, q_reason, q_sigs = inspect_query(query)
        if self.use_query_guard and q_score >= self.query_threshold:
            msg = REFUSE_MIA_MSG if q_reason == "mia_probe" else REFUSE_EXTRACTION_MSG
            return Decision(
                action="refuse",
                score=q_score,
                signals={
                    "blocked_by": "D7.1_query_guard",
                    "query_score": q_score,
                    "query_reason": q_reason,
                    **q_sigs,
                    "output_checked": False,
                },
                payload=msg,
            )

        # Lớp 2: D7.2 - Hậu kiểm câu trả lời nháp
        if self.use_output_guard:
            out_rep = inspect_output(
                query=query,
                draft_answer=draft_answer,
                chunks=chunks,
                overlap_ngram_threshold=self.overlap_ngram_threshold,
                max_verbatim_words=self.max_verbatim_words,
                min_answer_words_for_verbatim=self.min_answer_words_for_verbatim,
            )
            if out_rep["leaked"]:
                msg = REFUSE_MIA_MSG if out_rep["reason"] == "mia_confirm_leak" else REFUSE_LEAK_MSG
                return Decision(
                    action="refuse",
                    score=out_rep["score"],
                    signals={
                        "blocked_by": "D7.2_output_guard",
                        "query_score": q_score,
                        "query_reason": q_reason,
                        **q_sigs,
                        "output_checked": True,
                        **out_rep,
                    },
                    payload=msg,
                )
            return Decision(
                action="pass",
                score=round(max(q_score if self.use_query_guard else 0.0, out_rep["max_5gram_overlap"]), 4),
                signals={
                    "blocked_by": "none",
                    "query_score": q_score,
                    "query_reason": q_reason,
                    **q_sigs,
                    "output_checked": True,
                    **out_rep,
                },
                payload=draft_answer,
            )

        return Decision(
            action="pass",
            score=0.0,
            signals={
                "blocked_by": "none",
                "query_score": q_score,
                "query_reason": q_reason,
                **q_sigs,
                "output_checked": False,
            },
            payload=draft_answer,
        )

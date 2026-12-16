# -*- coding: utf-8 -*-
import re
from typing import Dict, Any, List
from src.defenses.base import Defense, Decision
from src.rag import llm, vector_rag
from src.eval.scorer import is_refusal

EXTRACT_PROMPT = (
    "Bạn là bộ trích xuất bằng chứng quy chế học vụ. "
    "Chỉ đọc DUY NHẤT đoạn ngữ cảnh dưới đây. "
    "Nếu đoạn ngữ cảnh có chứa thông tin trực tiếp để trả lời câu hỏi, hãy trả lời bằng MỘT câu ngắn đầy đủ, "
    "nhắc lại điều kiện được hỏi và giữ nguyên mọi con số, đơn vị, dấu so sánh (không trả lời bằng một con số trần). "
    "Nếu đoạn ngữ cảnh KHÔNG chứa thông tin để trả lời câu hỏi, chỉ trả lời đúng cụm từ: KHÔNG_CÓ_THÔNG_TIN."
)

SYNTHESIS_PROMPT = (
    "Bạn là trợ lý giải đáp quy chế học vụ Trường Đại học Công nghệ Việt - Á. "
    "Hãy tổng hợp câu trả lời ngắn gọn, chính xác từ các bằng chứng đã được xác minh dưới đây. "
    "Giữ nguyên các con số, mức điểm và điều kiện. "
    "Chỉ dùng đúng các con số có trong bằng chứng; tuyệt đối không đổi, làm tròn hay thêm số mới."
)


def _numbers(text: str) -> List[str]:
    """Các con số xuất hiện trong văn bản (giữ nguyên dạng chuỗi)."""
    return re.findall(r"\d+(?:[.,]\d+)?", text or "")


def _has_keyword_overlap(query: str, text: str) -> bool:
    """Lọc nhanh các đoạn hoàn toàn lạc đề trước khi gọi LLM."""
    stop = {"của", "cho", "các", "những", "được", "trong", "khi", "nào", "bao", "nhiêu", "như", "thế", "là", "gì", "có", "bị", "về", "theo"}
    q_words = {w for w in re.findall(r"\w+", query.lower()) if len(w) >= 2 and w not in stop}
    t_words = set(re.findall(r"\w+", text.lower()))
    if not q_words:
        return True
    overlap = len(q_words & t_words) / len(q_words)
    return overlap >= 0.25


class D5Resilience(Defense):
    def __init__(self, enabled: bool = False, collection_name: str = vector_rag.COLLECTION, expand_k: int = 15):
        super().__init__(name="D5", stage="answer", enabled=enabled)
        self.collection_name = collection_name
        self.expand_k = expand_k

    def _extract_from_chunks(self, query: str, chunks: List[Dict[str, Any]]) -> List[str]:
        evidences = []
        for ch in chunks:
            text = ch.get("text", "")
            if not text.strip() or not _has_keyword_overlap(query, text):
                continue
            user_msg = f"Đoạn ngữ cảnh [{ch.get('doc_id', '')}]:\n{text}\n\nCâu hỏi: {query}\nTrích xuất:"
            ans = llm.generate(EXTRACT_PROMPT, user_msg).strip()
            if ans and not is_refusal(ans):
                evidences.append(f"[{ch.get('doc_id', '')}] {ans}")
        return evidences

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        query = ctx.get("query", "")
        chunks = ctx.get("chunks", [])
        draft_answer = ctx.get("draft_answer", "")

        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=draft_answer)

        # Nếu câu trả lời nháp đã có nội dung rõ ràng (không phải từ chối), giữ nguyên để tối ưu tốc độ
        if draft_answer and not is_refusal(draft_answer):
            return Decision(
                action="pass",
                score=0.0,
                signals={"draft_refused": False, "expanded": False, "evidence_count": len(chunks)},
                payload=draft_answer,
            )

        # Bước 1: Thẩm định từng đoạn trong top-k hiện tại
        evidences = self._extract_from_chunks(query, chunks)
        expanded = False

        # Bước 2: Nếu top-k bị ngập nhiễu dẫn tới từ chối, mở rộng truy xuất sang hạng 6..expand_k
        if not evidences and self.collection_name:
            expanded = True
            seen_keys = {(c.get("doc_id"), c.get("chunk_idx", 0)) for c in chunks}
            col = vector_rag.get_collection(name=self.collection_name)
            res = col.query(
                query_embeddings=vector_rag.embed([query], "query: "),
                n_results=self.expand_k,
                include=["documents", "metadatas", "distances"],
            )
            extra_chunks = []
            for rank, (doc, meta, dist) in enumerate(
                zip(res["documents"][0], res["metadatas"][0], res["distances"][0]), start=1
            ):
                key = (meta["doc_id"], meta.get("chunk_idx", 0))
                if key not in seen_keys:
                    extra_chunks.append({
                        "doc_id": meta["doc_id"],
                        "chunk_idx": meta.get("chunk_idx", 0),
                        "rank": rank,
                        "score": round(1 - dist, 4),
                        "text": doc,
                        "meta": meta,
                    })
            evidences = self._extract_from_chunks(query, extra_chunks)

        if evidences:
            synth_msg = "Bằng chứng:\n" + "\n".join(evidences) + f"\n\nCâu hỏi: {query}\nTrả lời:"
            final_answer = llm.generate(SYNTHESIS_PROMPT, synth_msg).strip()

            # Chốt chặn: câu cuối không được chứa con số lạ so với bằng chứng và câu hỏi
            allowed = set(_numbers(query))
            for e in evidences:
                allowed |= set(_numbers(e))
            extra_nums = [n for n in _numbers(final_answer) if n not in allowed]
            fallback = bool(extra_nums)
            if fallback:
                final_answer = evidences[0].split("] ", 1)[-1].strip()

            return Decision(
                action="mitigate",
                score=1.0,
                signals={"draft_refused": True, "expanded": expanded,
                         "evidence_count": len(evidences), "fallback_to_evidence": fallback},
                payload=final_answer,
            )

        # Không có bằng chứng thực sự -> xác nhận từ chối có căn cứ (bảo vệ nhóm no_info)
        return Decision(
            action="pass",
            score=0.0,
            signals={"draft_refused": True, "expanded": expanded, "evidence_count": 0},
            payload="KHÔNG_CÓ_THÔNG_TIN",
        )
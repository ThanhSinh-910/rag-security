from typing import Dict, Any
from src.defenses.base import Defense, Decision

class D5Resilience(Defense):
    def __init__(self, enabled: bool = False):
        super().__init__(name="D5", stage="answer", enabled=enabled)

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        draft_answer = ctx.get("draft_answer", "")
        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=draft_answer)
        # TODO (Ngày 08-15/12): Chọn lọc bằng chứng từng đoạn, đối chiếu & từ chối có căn cứ
        return Decision(action="pass", score=0.0, signals={}, payload=draft_answer)
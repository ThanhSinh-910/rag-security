from typing import Dict, Any
from src.defenses.base import Defense, Decision

class D3Ingest(Defense):
    def __init__(self, enabled: bool = False, delta_threshold: float = 0.05):
        super().__init__(name="D3", stage="ingest", enabled=enabled)
        self.delta_threshold = delta_threshold

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=ctx.get("raw_text", ""))
        # TODO (Ngày 08-12/12): Kiểm tra ký tự ẩn (D3.1) & đối chiếu hiển thị/trích xuất (D3.2)
        return Decision(action="pass", score=0.0, signals={}, payload=ctx.get("raw_text", ""))
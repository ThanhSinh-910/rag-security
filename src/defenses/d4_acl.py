from typing import Dict, Any
from src.defenses.base import Defense, Decision

class D4AccessControl(Defense):
    def __init__(self, enabled: bool = False):
        super().__init__(name="D4", stage="graph_return", enabled=enabled)

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        subgraph = ctx.get("subgraph", {"nodes": [], "edges": []})
        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=subgraph)
        # TODO (Ngày 08-11/12): Lọc bỏ node/edge có acl_level > max_role_level
        return Decision(action="pass", score=0.0, signals={}, payload=subgraph)
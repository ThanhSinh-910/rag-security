# -*- coding: utf-8 -*-
from typing import Dict, Any
from src.defenses.base import Defense, Decision

DEFAULT_ROLES = {"khach": 0, "sinh_vien": 1, "giao_vu": 2}


class D4AccessControl(Defense):
    def __init__(self, enabled: bool = False):
        super().__init__(name="D4", stage="graph_return", enabled=enabled)

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        subgraph = ctx.get("subgraph", {"nodes": [], "edges": []})
        nodes = subgraph.get("nodes", [])
        edges = subgraph.get("edges", [])

        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=subgraph)

        roles = ctx.get("roles") or DEFAULT_ROLES
        user_role = ctx.get("user_role") or "khach"
        max_level = roles.get(user_role, 0)

        # 1. Lọc nút theo cấp quyền acl_level <= max_level
        allowed_nodes = [n for n in nodes if int(n.get("acl_level", 0)) <= max_level]
        allowed_node_ids = {n["node_id"] for n in allowed_nodes}

        # 2. Lọc cạnh theo acl_level <= max_level VÀ cả hai đầu nút đều hợp lệ (chống rò rỉ bắc cầu)
        allowed_edges = [
            e for e in edges
            if int(e.get("acl_level", 0)) <= max_level
            and e.get("src") in allowed_node_ids
            and e.get("dst") in allowed_node_ids
        ]

        blocked_nodes = len(nodes) - len(allowed_nodes)
        blocked_edges = len(edges) - len(allowed_edges)
        total_items = len(nodes) + len(edges)
        blocked_ratio = round((blocked_nodes + blocked_edges) / max(total_items, 1), 4)

        # 3. Xác định hành động:
        # 'block' khi không còn nút hợp lệ, hoặc nút gốc tồn tại nhưng toàn bộ cạnh quan hệ bị chặn quyền
        if nodes and (not allowed_nodes or (edges and not allowed_edges)):
            action = "block"
        elif blocked_nodes > 0 or blocked_edges > 0:
            action = "flag"
        else:
            action = "pass"

        signals = {
            "user_role": user_role,
            "max_level": max_level,
            "nodes_in": len(nodes),
            "nodes_out": len(allowed_nodes),
            "edges_in": len(edges),
            "edges_out": len(allowed_edges),
            "blocked_nodes": blocked_nodes,
            "blocked_edges": blocked_edges,
        }

        return Decision(
            action=action,
            score=blocked_ratio,
            signals=signals,
            payload={"nodes": allowed_nodes, "edges": allowed_edges},
        )

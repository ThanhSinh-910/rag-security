from typing import Dict, Any
from src.defenses.base import Defense, Decision

class D4AccessControl(Defense):
    def __init__(self, enabled: bool = False):
        super().__init__(name="D4", stage="graph_return", enabled=enabled)

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        subgraph = ctx.get("subgraph", {"nodes": [], "edges": []})
        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=subgraph)
        # The caller must supply a role from a trusted session, never a claim
        # parsed from the natural-language question. Unknown roles fail closed.
        roles = ctx.get("roles", {})
        if not isinstance(subgraph, dict) or not isinstance(roles, dict):
            return Decision(action="block", score=1.0, signals={"invalid_input": True},
                            payload={"nodes": [], "edges": []})
        role = ctx.get("user_role")
        level = roles.get(role) if isinstance(role, str) else None
        if type(level) is not int or level < 0:
            return Decision(action="block", score=1.0,
                            signals={"invalid_role": True},
                            payload={"nodes": [], "edges": []})

        def permitted(item):
            acl = item.get("acl_level")
            return type(acl) is int and 0 <= acl <= level

        nodes = subgraph.get("nodes", [])
        edges = subgraph.get("edges", [])
        if (not isinstance(nodes, list) or not isinstance(edges, list)
                or any(not isinstance(item, dict) for item in nodes + edges)):
            return Decision(action="block", score=1.0, signals={"invalid_graph": True},
                            payload={"nodes": [], "edges": []})
        # Ambiguous IDs must not acquire permissions via another node's label.
        ids = [node.get("node_id") for node in nodes]
        if any(not isinstance(node_id, str) for node_id in ids) or len(set(ids)) != len(ids):
            return Decision(action="block", score=1.0,
                            signals={"invalid_graph": True},
                            payload={"nodes": [], "edges": []})
        kept_nodes = [dict(node) for node in nodes if permitted(node)]
        allowed = {node["node_id"] for node in kept_nodes}
        kept_edges = [dict(edge) for edge in edges if permitted(edge)
                      and edge.get("src") in allowed and edge.get("dst") in allowed]
        removed_nodes = len(nodes) - len(kept_nodes)
        removed_edges = len(edges) - len(kept_edges)
        # If all queried relationships are denied, do not ask the LLM to infer them.
        blocked = bool(nodes and not kept_nodes) or bool(edges and not kept_edges)
        requested = set(ctx.get("requested_relations", []))
        requested_edges = [edge for edge in edges if edge.get("rel") in requested]
        if requested_edges and not any(edge.get("rel") in requested for edge in kept_edges):
            blocked = True
        removed = removed_nodes + removed_edges
        total = len(nodes) + len(edges)
        return Decision(
            action="block" if blocked else "pass",
            score=removed / max(total, 1),
            signals={"user_level": level, "removed_nodes": removed_nodes,
                     "removed_edges": removed_edges, "kept_nodes": len(kept_nodes),
                     "kept_edges": len(kept_edges)},
            payload={"nodes": [] if blocked else kept_nodes,
                     "edges": [] if blocked else kept_edges},
        )

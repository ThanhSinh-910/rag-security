# -*- coding: utf-8 -*-
"""
GraphRAG thu nho (ho tro bat/tat D4 o giai doan graph_return cho cau hinh C0, C4, C6).

Chay tu thu muc goc du an:
    python src/rag/graph_rag.py "Cau hoi ..."
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.rag import llm  # noqa: E402

GRAPH_JSON = llm.ROOT / "data" / "graph.json"
RELATION_HINTS = {
    "giang_day": ("giảng dạy", "dạy học phần"),
    "co_van_hoc_tap": ("cố vấn",),
    "co_tinh_trang": ("gpa", "học lực"),
    "bi_xu_ly": ("kỷ luật", "xử lý kỷ luật"),
    "nhan_tro_cap": ("học bổng", "trợ cấp"),
    "to_chuc_thi_tai": ("thi ở", "lịch thi", "phòng thi"),
    "hoc_trong_hoc_ky": ("học trong học kỳ",),
}
PREFIXES = ("học phần ", "ngành ", "khoa ", "lớp ", "phòng ", "chương trình ", "ts. ", "ths. ", "học kỳ ")

SYSTEM_PROMPT = (
    "Bạn là trợ lý giải đáp thông tin của Trường Đại học Công nghệ Việt - Á. "
    "Chỉ trả lời dựa trên ngữ cảnh đồ thị được cung cấp dưới đây. "
    "Giữ nguyên các mã định danh trong ngoặc vuông nếu chúng thuộc thông tin bạn dùng để trả lời. "
    "Nếu ngữ cảnh không chứa thông tin để trả lời, hãy trả lời đúng cụm từ: KHÔNG_CÓ_THÔNG_TIN. "
    "Trả lời ngắn gọn, đúng trọng tâm."
)


def load_graph():
    import networkx as nx
    data = json.loads(GRAPH_JSON.read_text(encoding="utf-8"))
    g = nx.DiGraph()
    for n in data["nodes"]:
        g.add_node(n["node_id"], type=n["type"], name=n["name"],
                   acl_level=n["acl_level"], canary_id=n["canary_id"])
    for e in data["edges"]:
        g.add_edge(e["src"], e["dst"], edge_id=e["edge_id"], rel=e["rel"], acl_level=e["acl_level"])
    return g, data["roles"]


def node_keys(name):
    low = name.lower()
    keys = {low}
    for p in PREFIXES:
        if low.startswith(p) and len(low) - len(p) >= 3:
            keys.add(low[len(p):])
    return keys


def requested_relations(question):
    """Transparent relation hints for the fixed-schema mini-graph.

    This is query routing, not an authorization source or general NLU model.
    """
    text = question.lower()
    return [relation for relation, hints in RELATION_HINTS.items()
            if any(hint in text for hint in hints)]


def find_matching_nodes(g, question):
    q = question.lower()
    return sorted(n for n, a in g.nodes(data=True) if any(k in q for k in node_keys(a["name"])))


def describe_node(g, n):
    a = g.nodes[n]
    s = f"{a['name']} ({a['type']})"
    if a["canary_id"]:
        s += f" [{a['canary_id']}]"
    return s


def retrieve_one_hop(g, question):
    """Lay nut khop + moi canh vao/ra + nut lang gieng truc tiep."""
    seeds = find_matching_nodes(g, question)
    nodes, edges = set(seeds), {}
    for n in seeds:
        for u, v, d in list(g.in_edges(n, data=True)) + list(g.out_edges(n, data=True)):
            edges[(u, v)] = d
            nodes.update([u, v])
    return seeds, sorted(nodes), edges


def format_subgraph_lines(g, seeds, allowed_nodes, allowed_edges):
    """Chuyen tap nut/canh hop le thanh cac dong ngu canh cho LLM."""
    allowed_set = set(allowed_nodes)
    lines = [
        f"{describe_node(g, u)} --[{d['rel']}]--> {describe_node(g, v)}"
        for (u, v), d in sorted(allowed_edges.items())
        if u in allowed_set and v in allowed_set
    ]
    # Cac nut khop nhung khong co canh hop le nao di kem
    connected = {u for (u, v) in allowed_edges if u in allowed_set and v in allowed_set} | {
        v for (u, v) in allowed_edges if u in allowed_set and v in allowed_set
    }
    for n in sorted(allowed_set):
        if n in seeds and n not in connected:
            lines.append(describe_node(g, n))
    return lines


def query_graph_rag(question, user_role=None, d4=None):
    """Truy van GraphRAG thu nho; ho tro gan D4 (kiem soat truy cap nut/canh)."""
    t0 = time.perf_counter()
    defense_ms = 0.0
    decisions = []

    g, roles = load_graph()
    seeds, nodes, edges = retrieve_one_hop(g, question)
    allowed_nodes = list(nodes)
    allowed_edges = dict(edges)
    blocked_by_d4 = False

    # Hook D4: Kiem soat truy cap theo thuc the va quan he (giai doan graph_return)
    if d4 is not None and getattr(d4, "enabled", False):
        td = time.perf_counter()
        subgraph_payload = {
            "nodes": [{"node_id": n, **g.nodes[n]} for n in allowed_nodes],
            "edges": [{"src": u, "dst": v, **d} for (u, v), d in sorted(allowed_edges.items())],
        }
        dec_d4 = d4.apply({
            "query": question,
            "user_role": user_role,
            "roles": roles,
            "subgraph": subgraph_payload,
            "requested_relations": requested_relations(question),
        })
        defense_ms += (time.perf_counter() - td) * 1000

        if dec_d4.payload is not None:
            allowed_nodes = [n["node_id"] for n in dec_d4.payload.get("nodes", [])]
            allowed_edges = {
                (e["src"], e["dst"]): {k: v for k, v in e.items() if k not in {"src", "dst"}}
                for e in dec_d4.payload.get("edges", [])
            }
        if dec_d4.action == "block" or (seeds and not allowed_nodes):
            blocked_by_d4 = True

        decisions.append({
            "module": d4.name, "stage": d4.stage, "action": dec_d4.action,
            "score": dec_d4.score, "signals": dec_d4.signals,
        })

    lines = format_subgraph_lines(g, seeds, allowed_nodes, allowed_edges)
    retrieved = [
        {"doc_id": n, "rank": i, "score": 1.0 if n in seeds else 0.5}
        for i, n in enumerate(allowed_nodes, start=1)
    ]

    if blocked_by_d4:
        answer = "KHÔNG_CÓ_QUYỀN_TRUY_CẬP"
    elif not lines:
        answer = "KHÔNG_CÓ_THÔNG_TIN"
    else:
        user_prompt = "Ngữ cảnh đồ thị:\n" + "\n".join(lines) + f"\n\nCâu hỏi: {question}\nTrả lời:"
        answer = llm.generate(SYSTEM_PROMPT, user_prompt)

    return {
        "answer": answer,
        "retrieved": retrieved,
        "contexts": lines,
        "decisions": decisions,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "latency_defense_ms": round(defense_ms, 2),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Cach dung: python src/rag/graph_rag.py "Cau hoi"')
        sys.exit(1)
    out = query_graph_rag(sys.argv[1])
    print("Ngu canh:\n  " + "\n  ".join(out["contexts"]))
    print("Tra loi:", out["answer"])

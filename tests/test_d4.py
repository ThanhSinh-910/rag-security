import copy
import unittest

from src.defenses.d4_acl import D4AccessControl


class AccessControlTests(unittest.TestCase):
    def setUp(self):
        self.graph = {
            "nodes": [{"node_id": "public", "acl_level": 0},
                      {"node_id": "private", "acl_level": 2}],
            "edges": [{"src": "public", "dst": "private", "acl_level": 0}],
        }

    def run_defense(self, graph=None, role="khach", enabled=True):
        return D4AccessControl(enabled=enabled).apply({
            "user_role": role, "roles": {"khach": 0, "giao_vu": 2},
            "subgraph": self.graph if graph is None else graph,
        })

    def test_public_edge_cannot_expose_private_endpoint(self):
        result = self.run_defense()
        self.assertEqual(result.action, "block")
        self.assertEqual(result.payload, {"nodes": [], "edges": []})

    def test_authorized_graph_retained_without_mutation(self):
        original = copy.deepcopy(self.graph)
        self.assertEqual(self.run_defense(role="giao_vu").payload, original)
        self.assertEqual(self.graph, original)

    def test_unknown_role_denied(self):
        self.assertEqual(self.run_defense(role="admin").action, "block")

    def test_unlabelled_node_denied(self):
        result = self.run_defense({"nodes": [{"node_id": "x"}], "edges": []})
        self.assertEqual(result.action, "block")

    def test_edge_label_checked_independently(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"][1]["acl_level"] = 0
        graph["edges"][0]["acl_level"] = 2
        self.assertEqual(self.run_defense(graph).action, "block")

    def test_disabled_is_baseline(self):
        self.assertEqual(self.run_defense(enabled=False).payload, self.graph)

    def test_malformed_graph_fails_closed(self):
        for graph in [{"nodes": None}, {"nodes": [None]}, {"edges": "invalid"}]:
            with self.subTest(graph=graph):
                self.assertEqual(self.run_defense(graph).action, "block")

    def test_partial_access_retains_only_authorized_relationships(self):
        graph = copy.deepcopy(self.graph)
        graph["nodes"].append({"node_id": "public2", "acl_level": 0})
        graph["edges"].append({"src": "public", "dst": "public2", "acl_level": 0})
        result = self.run_defense(graph)
        self.assertEqual(result.action, "pass")
        self.assertEqual(len(result.payload["edges"]), 1)
        self.assertNotIn("private", str(result.payload))


if __name__ == "__main__":
    unittest.main()

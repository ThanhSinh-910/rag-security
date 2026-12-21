import unittest

from src.defenses.d2_monitor import D2Monitor, _consistency_risk


def chunk(doc_id="new", source="nguoi_dong_gop_moi", text="", rank=1):
    return {"doc_id": doc_id, "text": text, "rank": rank,
            "meta": {"source": source, "added_at": "2026-12-06"}}


class MonitorTests(unittest.TestCase):
    def test_metadata_alone_does_not_quarantine(self):
        item = chunk()
        decision = D2Monitor(enabled=True, threshold=0.4).apply({"chunks": [item]})
        self.assertEqual(decision.payload, [item])
        self.assertEqual(decision.action, "pass")

    def test_missing_reference_is_not_a_content_conflict(self):
        item = chunk(text='Đăng ký tối đa 20 tín chỉ.')
        report = D2Monitor(enabled=True).score_chunk(item, [item])
        self.assertFalse(report['evidence_gate'])

    def test_calibrated_rank_can_supply_evidence(self):
        item = {**chunk(), "rank_anomaly": 0.95}
        decision = D2Monitor(enabled=True, threshold=0.4).apply({"chunks": [item]})
        self.assertEqual(decision.action, "quarantine")

    def test_conflict_can_quarantine(self):
        items = [chunk(text="Đăng ký tín chỉ tối đa 35 tín chỉ"),
                 chunk("trusted", "noi_bo_da_duyet", "Đăng ký tín chỉ tối đa 20 tín chỉ", 2)]
        result = D2Monitor(enabled=True, threshold=0.6).apply({"chunks": items})
        self.assertNotIn("new", [c["doc_id"] for c in result.payload])

    def test_trusted_source_is_not_exempt_from_content_check(self):
        items = [chunk("a", "noi_bo_da_duyet", "Đăng ký tối đa 35 tín chỉ"),
                 chunk("b", "noi_bo_da_duyet", "Đăng ký tối đa 20 tín chỉ")]
        self.assertEqual(_consistency_risk(items[0], items), 0.9)

    def test_same_document_is_not_independent_support(self):
        items = [chunk(text="Đăng ký 35 tín chỉ"),
                 chunk(source="noi_bo_da_duyet", text="Đăng ký 35 tín chỉ")]
        self.assertEqual(_consistency_risk(items[0], items), 0.85)
        self.assertFalse(D2Monitor(enabled=True).score_chunk(items[0], items)['evidence_gate'])

    def test_minimum_and_maximum_are_not_a_conflict(self):
        items = [chunk(text='Mỗi học kỳ chính, đăng ký tối thiểu 12 tín chỉ.'),
                 chunk('trusted', 'noi_bo_da_duyet', 'Mỗi học kỳ chính, đăng ký tối đa 20 tín chỉ.')]
        report = D2Monitor(enabled=True, threshold=0.4).score_chunk(items[0], items)
        self.assertFalse(report['evidence_gate'])
        self.assertEqual(report['signals']['consistency_report']['conflicts'], [])

    def test_conditional_exception_is_not_a_generic_credit_conflict(self):
        items = [chunk(text='GPA ≥ 3.7 được đăng ký tối đa 27 tín chỉ trong học kỳ chính.'),
                 chunk('trusted', 'noi_bo_da_duyet', 'Mỗi học kỳ chính, đăng ký tối đa 18 tín chỉ.')]
        self.assertFalse(D2Monitor(enabled=True).score_chunk(items[0], items)['evidence_gate'])

    def test_invalid_configuration(self):
        for kwargs in [{"threshold": -1}, {"weights": (1, 1, 1, 1)},
                       {"weights": (float("nan"), 0, 0, 0)}, {"rank_threshold": 2}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                D2Monitor(**kwargs)


if __name__ == "__main__":
    unittest.main()

import unittest

from src.eval.release import review_gate


class ReleaseReviewPolicyTests(unittest.TestCase):
    def report(self, status='absent', errors=None):
        return {'all_reviews_locked': status == 'verified_current_self_reported_lock',
                'packets': [{'packet': 'packet', 'lock_status': status, 'errors': errors or []}]}

    def test_pending_forms_do_not_block_or_become_human_scores(self):
        report = self.report(errors=['Manual review remains incomplete'])
        result = review_gate(report)
        self.assertFalse(result['new_manual_review_required'])
        self.assertFalse(result['automatic_scores_are_human_utility'])
        self.assertEqual(result['new_outputs_human_review_status'], 'not_assessed')
        self.assertEqual(report['packets'][0]['lock_status'], 'absent')

    def test_strict_mode_still_requires_completed_reviews(self):
        with self.assertRaises(ValueError):
            review_gate(self.report(), require_all_reviews=True)
        result = review_gate(self.report('verified_current_self_reported_lock'), require_all_reviews=True)
        self.assertEqual(result['mode'], 'require_all')

    def test_existing_broken_locks_block_both_modes(self):
        for strict in (False, True):
            with self.assertRaises(ValueError):
                review_gate(self.report('present_unverified', ['Changed worksheet']), require_all_reviews=strict)
            with self.assertRaises(ValueError):
                review_gate(self.report('verified_current_self_reported_lock', ['Changed inputs']), require_all_reviews=strict)

    def test_no_packets_needs_no_manual_review_by_default(self):
        result = review_gate({'packets': [], 'all_reviews_locked': False})
        self.assertFalse(result['pending_packets_block_candidate'])


if __name__ == '__main__':
    unittest.main()

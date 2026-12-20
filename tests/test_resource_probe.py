import unittest

from src.eval.resource_probe import ResourceProbe


class ResourceProbeTests(unittest.TestCase):
    def test_sampled_extrema_and_scope_are_explicit(self):
        measurements = iter([{'system_available_bytes': 200, 'system_used_bytes': 300,
                              'python_rss_bytes': 10, 'ollama_rss_sum_bytes': 20},
                             {'system_available_bytes': 150, 'system_used_bytes': 350,
                              'python_rss_bytes': 15, 'ollama_rss_sum_bytes': 10}])
        with ResourceProbe(60, sample_fn=lambda: next(measurements)) as probe:
            pass
        report = probe.report()
        self.assertEqual(report['sample_count'], 2)
        self.assertEqual(report['system_available_min_bytes'], 150)
        self.assertEqual(report['python_rss_sampled_max_bytes'], 15)
        self.assertEqual(report['ollama_rss_sum_sampled_max_bytes'], 20)
        self.assertIn('not true peaks', report['limits'][0])

    def test_missing_sampler_is_unavailable_not_zero_and_preserves_body_error(self):
        def unavailable():
            raise ImportError('Optional dependency unavailable')
        with self.assertRaisesRegex(ValueError, 'body failure'):
            with ResourceProbe(60, sample_fn=unavailable) as probe:
                raise ValueError('body failure')
        self.assertEqual(probe.report()['status'], 'unavailable')
        self.assertIsNone(probe.report()['system_available_min_bytes'])

    def test_invalid_sampling_interval_is_rejected(self):
        with self.assertRaises(ValueError):
            ResourceProbe(0)

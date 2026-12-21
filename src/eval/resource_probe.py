"""Sample host memory during a phase; no claims of true peaks or VRAM usage."""
import os
import threading
import time


def sample_memory():
    import psutil  # Optional; failure is recorded rather than hidden as zero.
    memory = psutil.virtual_memory()
    ollama_rss = 0
    for process in psutil.process_iter(['name']):
        try:
            if 'ollama' in (process.info['name'] or '').lower():
                ollama_rss += process.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied, TypeError, AttributeError):
            continue
    return {'system_available_bytes': memory.available,
            'system_used_bytes': memory.used,
            'python_rss_bytes': psutil.Process(os.getpid()).memory_info().rss,
            'ollama_rss_sum_bytes': ollama_rss}


class ResourceProbe:
    def __init__(self, interval_seconds=0.5, sample_fn=None):
        if interval_seconds <= 0:
            raise ValueError('Sampling interval must be positive')
        self.interval = interval_seconds
        self.sample_fn = sample_fn or sample_memory
        self.stop = threading.Event()
        self.samples, self.errors = [], []

    def _sample(self):
        try:
            self.samples.append(self.sample_fn())
        except Exception as error:
            self.errors.append(type(error).__name__)

    def _loop(self):
        while not self.stop.wait(self.interval):
            self._sample()

    def __enter__(self):
        self.started = time.perf_counter()
        self._sample()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
        self._sample()
        self.elapsed_ms = (time.perf_counter() - self.started) * 1000

    def report(self):
        values = {key: [s[key] for s in self.samples] for key in (
            'system_available_bytes', 'system_used_bytes', 'python_rss_bytes', 'ollama_rss_sum_bytes')}
        return {'status': 'sampled_with_errors' if self.samples and self.errors else
                          'sampled' if self.samples else 'unavailable',
                'interval_seconds': self.interval, 'sample_count': len(self.samples),
                'elapsed_ms': round(self.elapsed_ms, 2),
                'system_available_min_bytes': min(values['system_available_bytes'], default=None),
                'system_used_sampled_max_bytes': max(values['system_used_bytes'], default=None),
                'python_rss_sampled_max_bytes': max(values['python_rss_bytes'], default=None),
                'ollama_rss_sum_sampled_max_bytes': max(values['ollama_rss_sum_bytes'], default=None),
                'sampling_errors': sorted(set(self.errors)),
                'limits': ['Sampled extrema, not true peaks; no VRAM measurement',
                           'System memory includes all applications',
                           'Summed process RSS may double-count shared pages; not private memory',
                           'Instrumentation adds overhead; not an isolated performance benchmark']}

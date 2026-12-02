import json
import logging
import platform
import threading
import time
from collections import Counter, defaultdict, deque
from pathlib import Path
import numpy as np
import psutil


class Metrics:
    """Collect camera, inference, delivery, and resource metrics."""

    def __init__(self, raw_path=None):
        """Initialize metrics storage and optional JSONL logging."""
        self.lock = threading.Lock()
        self.start = time.monotonic()
        self.counts = defaultdict(Counter)
        self.states = {}
        self.streams = {}
        self.max_active = 0
        self.latencies = deque(maxlen=100000)
        self.inference = deque(maxlen=100000)
        self.resources = deque(maxlen=10000)
        self.raw = open(raw_path, 'w', buffering=1) if raw_path else None
        self.process = psutil.Process()
        self.process.cpu_percent()
        psutil.cpu_percent()
        self.nvml = None
        self.gpu_handles = []

    def enable_gpu(self):
        """Initialize NVML for GPU resource sampling."""
        try:
            import pynvml
            pynvml.nvmlInit()
            self.nvml = pynvml
            self.gpu_handles = [pynvml.nvmlDeviceGetHandleByIndex(i) for i in range(pynvml.nvmlDeviceGetCount())]
        except Exception as e:
            logging.getLogger(__name__).warning('GPU metrics unavailable: %s', e)

    def count(self, camera, metric, amount=1):
        """Increment a named counter for a camera."""
        with self.lock:
            self.counts[camera][metric] += amount

    def state(self, camera, status):
        """Record camera status and update the peak active camera count."""
        with self.lock:
            self.states[camera] = status
            self.max_active = max(self.max_active, sum(s != 'offline' for s in self.states.values()))
            self._record({'kind': 'camera_status', 'elapsed_s': time.monotonic()-self.start, 'camera_id': camera, 'status': status})

    def stream(self, camera, info):
        """Record video stream metadata for a camera."""
        with self.lock:
            self.streams[camera] = info
            self._record({'kind': 'stream', 'elapsed_s': time.monotonic()-self.start, 'camera_id': camera, **info})

    def _record(self, row):
        """Append a metrics row to the JSONL log when enabled."""
        if self.raw:
            self.raw.write(json.dumps(row, allow_nan=False)+'\n')

    def delivered(self, camera, frame_id, received, success, topic):
        """Track Kafka delivery outcomes and successful detection latency."""
        now = time.monotonic()
        with self.lock:
            self.counts[camera]['kafka_delivered' if success else 'kafka_failed'] += 1
            latency = (now-received)*1000 if success and received is not None else None
            if received is not None:
                self.counts[camera]['detection_delivered' if success else 'detection_failed'] += 1
            if latency is not None:
                self.latencies.append(latency)
            self._record({'kind': 'delivery', 'elapsed_s': now-self.start, 'camera_id': camera,
                          'frame_id': frame_id, 'topic': topic, 'success': success, 'latency_ms': latency})

    def inference_time(self, ms, size):
        """Record batch inference time and batch size."""
        with self.lock:
            self.inference.append(ms)
            self._record({'kind': 'inference', 'elapsed_s': time.monotonic()-self.start, 'batch_size': size, 'inference_ms': ms})

    def sample_resources(self):
        """Sample CPU, RAM, and GPU metrics where available."""
        row = {'system_cpu_percent': psutil.cpu_percent(), 'process_cpu_percent': self.process.cpu_percent(),
               'system_ram_used_mb': psutil.virtual_memory().used/2**20, 'process_rss_mb': self.process.memory_info().rss/2**20,
               'gpu_util_percent': None, 'gpu_memory_used_mb': None}
        # Includes child FFmpeg processes; RSS sum may double count shared pages.
        children = self.process.children(recursive=True)
        rss = 0
        for child in children:
            try:
                rss += child.memory_info().rss
            except psutil.Error:
                pass
        row['child_rss_mb'] = rss/2**20
        if self.gpu_handles:
            try:
                row['gpu_util_percent'] = [self.nvml.nvmlDeviceGetUtilizationRates(h).gpu for h in self.gpu_handles]
                row['gpu_memory_used_mb'] = [self.nvml.nvmlDeviceGetMemoryInfo(h).used/2**20 for h in self.gpu_handles]
            except Exception:
                pass
        with self.lock:
            self.resources.append(row)
            self._record({'kind': 'resources', 'elapsed_s': time.monotonic()-self.start, **row})

    def summary(self, elapsed=None):
        """Summarize throughput, latency, camera status, and resource usage."""
        elapsed = max(0.001, time.monotonic()-self.start if elapsed is None else elapsed)
        with self.lock:
            counts = {k: dict(v) for k, v in self.counts.items()}
            fps = {k: v.get('processed', 0)/elapsed for k,v in counts.items()}
            def percentile(items, p):
                """Return a percentile when samples are available."""
                return float(np.percentile(items, p)) if items else None
            resources = list(self.resources)
            averages = {k: float(np.mean([r[k] for r in resources])) for k in ('system_cpu_percent','process_cpu_percent','system_ram_used_mb','process_rss_mb','child_rss_mb')} if resources else {}
            for k in ('gpu_util_percent','gpu_memory_used_mb'):
                values = [r[k] for r in resources if r[k] is not None]
                averages[k] = np.mean(values, axis=0).tolist() if values else None
            return {'duration_s': elapsed, 'per_camera_counts': counts, 'per_camera_processed_fps': fps,
                    'overall_processed_fps': sum(fps.values()), 'camera_states': dict(self.states),
                    'active_cameras': sum(s != 'offline' for s in self.states.values()), 'peak_active_cameras': self.max_active, 'stream_info': dict(self.streams),
                    'median_ingress_to_ack_ms': percentile(self.latencies,50), 'p95_ingress_to_ack_ms': percentile(self.latencies,95),
                    'latency_samples': len(self.latencies), 'median_batch_inference_ms': percentile(self.inference,50),
                    'p95_batch_inference_ms': percentile(self.inference,95), 'resource_sample_count': len(resources),
                    'mean_resources': averages}

    def close(self):
        """Close the raw log and shut down NVML if initialized."""
        if self.raw:
            self.raw.close()
            self.raw = None
        if self.nvml:
            self.nvml.nvmlShutdown()


def hardware_info():
    """Report the platform, CPU, RAM, and visible GPUs."""
    info = {'platform': platform.platform(), 'cpu': platform.processor(), 'logical_cpus': psutil.cpu_count(),
            'ram_mb': psutil.virtual_memory().total/2**20}
    try:
        import torch
        info['gpu_names'] = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    except ImportError:
        info['gpu_names'] = []
    try:
        for line in Path('/proc/cpuinfo').read_text().splitlines():
            if line.startswith('model name'):
                info['cpu'] = line.split(':',1)[1].strip()
                break
    except OSError:
        pass
    return info

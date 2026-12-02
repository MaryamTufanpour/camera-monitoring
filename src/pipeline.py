import logging
import queue
import time
import threading
from .camera import Camera
from .detector import filter_detections
from .messages import detection_message
from .tracker import Tracker

log = logging.getLogger(__name__)


class Pipeline:
    """Coordinate camera capture, batched inference, and result publishing."""

    def __init__(self, config, detector, publisher, storage, metrics, stop=None, camera_factory=Camera):
        """Set up enabled cameras, their trackers, and pipeline dependencies."""
        self.config, self.detector, self.publisher, self.storage, self.metrics = config, detector, publisher, storage, metrics
        self.stop = stop or threading.Event()
        self.cameras = [camera_factory(c, config['pipeline'], self.stop, metrics, publisher.status) for c in config['cameras'] if c['enabled']]
        self.camera_configs = {c['id']: c for c in config['cameras'] if c['enabled']}
        self.trackers = {c: Tracker() for c in self.camera_configs}
        self.generations = {}
        self.cursor = 0

    def batch(self):
        """Fair round-robin, at most one frame per camera per batch, bounded wait."""
        batch, seen = [], set()
        limit = min(len(self.cameras), self.config['inference']['batch_size'])
        deadline = time.monotonic()+self.config['inference']['batch_timeout_ms']/1000
        while len(batch) < limit and not self.stop.is_set():
            for _ in range(len(self.cameras)):
                camera = self.cameras[self.cursor]
                self.cursor = (self.cursor+1) % len(self.cameras)
                if camera.name in seen:
                    continue
                try:
                    frame = camera.frames.get_nowait()
                except queue.Empty:
                    continue
                batch.append(frame)
                seen.add(camera.name)
                if len(batch) == limit:
                    break
            if len(batch) == limit or time.monotonic() >= deadline:
                break
            self.stop.wait(0.005)
        return batch

    def process(self, frames):
        """Detect and track objects, store relevant frames, and publish results."""
        if not frames:
            return
        started = time.monotonic()
        thresholds = [self.camera_configs[f.camera_id]['confidence_threshold'] for f in frames]
        failure = False
        try:
            predictions = self.detector.predict([f.image for f in frames], min(thresholds))
            if len(predictions) != len(frames):
                raise RuntimeError('Invalid batch size returned')
        except Exception:
            log.exception('Batch inference failed')
            predictions = [[] for _ in frames]
            failure = True
        self.metrics.inference_time((time.monotonic()-started)*1000, len(frames))
        for frame, threshold, rows in zip(frames, thresholds, predictions):
            status, ref, results = 'success', None, []
            cid = frame.camera_id
            tracker = self.trackers[cid]
            if self.generations.get(cid) != frame.generation:
                tracker.reset()
                self.generations[cid] = frame.generation
            try:
                if failure:
                    status = 'inference_error'
                    tracker.update([])
                    self.metrics.count(cid, 'inference_errors')
                else:
                    results = tracker.update(filter_detections(rows, self.config['inference']['target_classes'], threshold))
                    try:
                        ref = self.storage.save(frame, results)
                    except Exception:
                        status = 'storage_error'
                        self.metrics.count(cid, 'storage_errors')
                        log.exception('Frame storage failed for %s', cid)
            except Exception:
                status = 'processing_error'
                log.exception('Tracking/processing failed for %s', cid)
            self.metrics.count(cid, 'processed')
            if status == 'success':
                self.metrics.count(cid, 'successful')
            message = detection_message(frame, self.config['inference'], results, ref, (time.monotonic()-started)*1000, status)
            self.publisher.detection(message, frame.received)

    def run(self, duration=None):
        """Run the pipeline until shutdown or the requested duration elapses."""
        if not self.cameras:
            raise ValueError('No enabled cameras')
        start = time.monotonic()
        next_sample = start
        next_cleanup = start
        try:
            for camera in self.cameras:
                camera.start()
            while not self.stop.is_set():
                now = time.monotonic()
                if duration is not None and now-start >= duration:
                    break
                self.process(self.batch())
                self.publisher.poll()
                if now >= next_sample:
                    self.metrics.sample_resources()
                    log.info('Metrics: %s', self.metrics.summary())
                    next_sample = now+self.config['metrics']['interval_seconds']
                if now >= next_cleanup:
                    try:
                        removed = self.storage.cleanup(self.config['storage']['retention_days'])
                        log.info('Retention cleanup: %s removed', removed)
                    except OSError:
                        log.exception('Retention cleanup failed')
                    next_cleanup = now+3600
        finally:
            elapsed = time.monotonic()-start
            self.stop.set()
            for camera in self.cameras:
                if camera.ident is not None:
                    camera.join(timeout=self.config['pipeline']['read_timeout_seconds']+6)
                    if camera.is_alive():
                        log.error('Camera did not exit within timeout: %s', camera.name)
            unresolved = self.publisher.close()
        return elapsed, unresolved

import json
import logging
import os
import queue
import select
import subprocess
import threading
import time
from dataclasses import dataclass
import numpy as np
from .messages import utc_now, status_message

log = logging.getLogger(__name__)


@dataclass
class Frame:
    """A decoded frame with its camera ID, timing, and stream generation."""

    camera_id: str
    frame_id: int
    timestamp: str
    received: float
    image: np.ndarray
    generation: int = 0


def supports_cuda_decode():
    """Check whether FFmpeg advertises CUDA decoding support."""
    try:
        p = subprocess.run(['ffmpeg', '-hide_banner', '-hwaccels'], capture_output=True, text=True, timeout=5, check=True)
        return 'cuda' in p.stdout.split()  # Build capability, not proof of working driver.
    except (OSError, subprocess.SubprocessError):
        return False


class FFmpegReader:
    """Read raw video frames from an RTSP stream using FFmpeg."""

    def __init__(self, url, timeout, decoder='cpu'):
        """Set the stream URL, read timeout, and decoder mode."""
        self.url, self.timeout, self.decoder = url, timeout, decoder
        self.process = None
        self.width = self.height = 0

    def open(self):
        """Probe the stream and start FFmpeg decoding."""
        timeout_us = str(int(self.timeout*1e6))
        source = ['-rtsp_transport', 'tcp', '-timeout', timeout_us]
        probe = subprocess.run(['ffprobe', '-v', 'error', *source, '-select_streams', 'v:0', '-show_entries',
                                'stream=width,height,codec_name,avg_frame_rate', '-of', 'json', self.url], capture_output=True,
                               text=True, timeout=self.timeout+2, check=True)
        info = json.loads(probe.stdout)['streams'][0]
        self.width, self.height = int(info['width']), int(info['height'])
        self.stream_info = info
        if not 0 < self.width*self.height <= 32_000_000:
            raise ValueError('Invalid video dimensions')
        args = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', *source]
        if self.decoder == 'cuda':
            args += ['-hwaccel', 'cuda']
        # Keep original size; hardware frames are copied back to host for BGR conversion.
        args += ['-threads', '2', '-filter_threads', '1', '-i', self.url, '-map', '0:v:0', '-an', '-sn', '-dn', '-threads', '1',
                 '-vf', f'scale={self.width}:{self.height}', '-pix_fmt', 'bgr24', '-f', 'rawvideo', 'pipe:1']
        self.process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

    def read(self, stop):
        """Read one BGR frame, returning None on shutdown."""
        deadline = time.monotonic() + self.timeout
        data = bytearray()
        length = self.width*self.height*3
        fd = self.process.stdout.fileno()
        while len(data) < length and not stop.is_set():
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise TimeoutError('RTSP frame read timed out')
            if select.select([fd], [], [], min(0.2, remaining))[0]:
                chunk = os.read(fd, min(length-len(data), 256*1024))
                if not chunk:
                    raise ConnectionError('FFmpeg stream ended')
                data.extend(chunk)
        if stop.is_set():
            return None
        return np.frombuffer(data, np.uint8).reshape(self.height, self.width, 3)

    def close(self):
        """Stop FFmpeg and close its output pipe."""
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process.stdout.close()
            self.process = None


class Camera(threading.Thread):
    """Capture and queue sampled frames from one camera."""

    def __init__(self, config, pipeline, stop, metrics, publish_status, reader_factory=FFmpegReader):
        """Configure the camera thread, frame queue, and decoder."""
        super().__init__(name=config['id'], daemon=True)
        self.config, self.pipeline, self.stop = config, pipeline, stop
        self.metrics, self.publish_status = metrics, publish_status
        self.reader_factory = reader_factory
        self.frames = queue.Queue(maxsize=pipeline['queue_size'])
        self.status = 'offline'
        self.last_status = 0.0
        self.generation = 0
        self.frame_id = time.time_ns()  # Monotonic within a run; unlikely to collide after restart.
        self.decoder = pipeline['decoder']
        if self.decoder != 'cpu':
            self.decoder = 'cuda' if supports_cuda_decode() else 'cpu'
            if self.decoder == 'cpu':
                log.warning('%s: CUDA decoder not advertised; using CPU', self.name)

    def set_status(self, status, reason, force=False):
        """Publish camera status on change, at intervals, or when forced."""
        now = time.monotonic()
        if force or status != self.status or now-self.last_status >= self.pipeline['status_interval_seconds']:
            if status != self.status or force:
                log.info('%s: %s (%s)', self.name, status, reason)
            self.status, self.last_status = status, now
            self.metrics.state(self.name, status)
            self.publish_status(status_message(self.name, status, reason))

    def enqueue(self, frame):
        """Queue a frame and report whether the oldest frame was dropped."""
        dropped = False
        try:
            self.frames.put_nowait(frame)
        except queue.Full:
            try:
                self.frames.get_nowait()
                self.metrics.count(self.name, 'dropped')
                dropped = True
            except queue.Empty:
                pass
            self.frames.put_nowait(frame)
        return dropped

    def clear_frames(self):
        """Drain queued frames and count them as dropped."""
        while True:
            try:
                self.frames.get_nowait()
                self.metrics.count(self.name, 'dropped')
            except queue.Empty:
                return

    def run(self):
        """Read and sample frames, reconnecting after stream failures."""
        self.set_status('offline', 'starting', force=True)
        while not self.stop.is_set():
            reader = self.reader_factory(self.config['url'], self.pipeline['read_timeout_seconds'], self.decoder)
            received_any = False
            try:
                reader.open()
                if hasattr(reader, 'stream_info'):
                    self.metrics.stream(self.name, reader.stream_info)
                self.generation += 1
                index = 0
                degraded_until = 0.0
                while not self.stop.is_set():
                    image = reader.read(self.stop)
                    if image is None and self.stop.is_set():
                        break
                    if image is None or not image.size:
                        raise ValueError('Empty video frame')
                    received = time.monotonic()
                    self.frame_id += 1
                    self.metrics.count(self.name, 'decoded')
                    if not received_any:
                        received_any = True
                        self.set_status('online', 'RTSP connected')
                    if index % self.config['frame_interval'] == 0:
                        frame = Frame(self.name, self.frame_id, utc_now(), received, image, self.generation)
                        if self.enqueue(frame):
                            degraded_until = received+2
                    else:
                        self.metrics.count(self.name, 'skipped')
                    index += 1
                    degraded = received < degraded_until
                    self.set_status('degraded' if degraded else 'online', 'frame queue overloaded' if degraded else 'receiving frames')
            except Exception as e:
                if not self.stop.is_set():
                    log.warning('%s: %s', self.name, e)
                    self.set_status('offline', 'RTSP connection/read failure')
                    if self.decoder == 'cuda' and not received_any:
                        log.warning('%s: CUDA decode failed before first frame; falling back to CPU', self.name)
                        self.decoder = 'cpu'
            finally:
                reader.close()
                self.clear_frames()
            self.stop.wait(self.pipeline['reconnect_interval_seconds'])
        self.set_status('offline', 'pipeline stopped', force=True)

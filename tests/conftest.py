import copy
import threading
import time
from types import SimpleNamespace
import numpy as np
import pytest
from src.camera import Frame
from src.config import load_config
from src.metrics import Metrics


@pytest.fixture
def config(tmp_path):
    """Provide a CPU configuration with isolated storage and short timeouts."""
    c=load_config('config/config.cpu.yaml')
    c['storage']['directory']=str(tmp_path/'frames')
    c['inference']['batch_timeout_ms']=15
    c['pipeline'].update(reconnect_interval_seconds=.01,read_timeout_seconds=.1,status_interval_seconds=.01)
    return c


@pytest.fixture
def metrics():
    """Yield a metrics collector and close it after the test."""
    m=Metrics(); yield m; m.close()


@pytest.fixture
def frame():
    """Provide a blank frame from the first camera."""
    return Frame('camera_001',123,'2026-12-01T10:30:05.120Z',time.monotonic(),np.zeros((48,64,3),dtype=np.uint8),1)


@pytest.fixture
def detection():
    """Provide a sample person detection with a bounding box."""
    return {'class':'person','confidence':.9,'bounding_box':{'x':10,'y':10,'width':20,'height':20}}


class FakeProducer:
    """Simulate Kafka message delivery and producer failures."""

    def __init__(self):
        """Initialize message buffers and simulated error controls."""
        self.messages=[]; self.callbacks=[]; self.error=None; self.full=0; self.closed=False
    def produce(self,topic,key,value,on_delivery):
        """Queue a message and callback, or simulate a full buffer."""
        if self.full:
            self.full-=1; raise BufferError('full')
        self.messages.append((topic,key,value)); self.callbacks.append(on_delivery)
    def poll(self,_):
        """Invoke the next queued delivery callback."""
        if self.callbacks: self.callbacks.pop(0)(self.error,None)
    def flush(self,_):
        """Drain delivery callbacks and mark the producer closed."""
        while self.callbacks: self.poll(0)
        self.closed=True; return 0


@pytest.fixture
def producer():
    """Provide a fresh fake Kafka producer."""
    return FakeProducer()

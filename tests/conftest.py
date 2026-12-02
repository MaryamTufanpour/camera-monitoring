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
    c=load_config('config/config.cpu.yaml')
    c['storage']['directory']=str(tmp_path/'frames')
    c['inference']['batch_timeout_ms']=15
    c['pipeline'].update(reconnect_interval_seconds=.01,read_timeout_seconds=.1,status_interval_seconds=.01)
    return c


@pytest.fixture
def metrics():
    m=Metrics(); yield m; m.close()


@pytest.fixture
def frame():
    return Frame('camera_001',123,'2026-12-01T10:30:05.120Z',time.monotonic(),np.zeros((48,64,3),dtype=np.uint8),1)


@pytest.fixture
def detection():
    return {'class':'person','confidence':.9,'bounding_box':{'x':10,'y':10,'width':20,'height':20}}


class FakeProducer:
    def __init__(self):
        self.messages=[]; self.callbacks=[]; self.error=None; self.full=0; self.closed=False
    def produce(self,topic,key,value,on_delivery):
        if self.full:
            self.full-=1; raise BufferError('full')
        self.messages.append((topic,key,value)); self.callbacks.append(on_delivery)
    def poll(self,_):
        if self.callbacks: self.callbacks.pop(0)(self.error,None)
    def flush(self,_):
        while self.callbacks: self.poll(0)
        self.closed=True; return 0


@pytest.fixture
def producer(): return FakeProducer()

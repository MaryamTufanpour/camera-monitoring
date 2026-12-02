import threading,time
import numpy as np
from src.camera import Camera,FFmpegReader


def test_queue(config,metrics,frame):
    cam=Camera(config['cameras'][0],config['pipeline'],threading.Event(),metrics,lambda x:None)
    assert not cam.enqueue(frame); assert not cam.enqueue(frame); assert cam.enqueue(frame)
    assert cam.frames.qsize()==2 and metrics.counts[cam.name]['dropped']==1


def test_reconnect_and_sampling(config,metrics):
    stop=threading.Event(); statuses=[]; attempts=[]; image=np.zeros((4,4,3),np.uint8)
    class Reader:
        def __init__(self,*args): self.i=0; attempts.append(self)
        def open(self):
            if len(attempts)==1: raise ConnectionError('failed')
        def read(self,stop):
            self.i+=1
            if len(attempts)==2 and self.i==8: raise TimeoutError('timeout')
            if len(attempts)>=3 and self.i==8: stop.set(); return None
            return image
        def close(self): pass
    cam=Camera(config['cameras'][0],config['pipeline'],stop,metrics,statuses.append,Reader)
    cam.start(); cam.join(2)
    assert not cam.is_alive() and len(attempts)>=3 and cam.generation==2
    assert metrics.counts[cam.name]['decoded']==14 and metrics.counts[cam.name]['skipped']==10
    assert 'online' in [m['status'] for m in statuses] and 'offline' in [m['status'] for m in statuses]


def test_ffmpeg_read_pipe(monkeypatch):
    # Actual OS pipe, no external video server. Exercises byte assembly and timeout.
    import os,subprocess
    from types import SimpleNamespace
    r,w=os.pipe(); f=os.fdopen(r,'rb',buffering=0)
    reader=FFmpegReader('rtsp://unused',.05); reader.width=2; reader.height=2
    reader.process=SimpleNamespace(stdout=f)
    os.write(w,bytes(range(12)))
    assert reader.read(threading.Event()).shape==(2,2,3)
    import pytest
    with pytest.raises(TimeoutError): reader.read(threading.Event())
    os.close(w)
    with pytest.raises(ConnectionError): reader.read(threading.Event())
    f.close()

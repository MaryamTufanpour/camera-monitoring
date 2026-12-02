import json
import time
from dataclasses import replace
from types import SimpleNamespace
import pytest
from src.pipeline import Pipeline
from src.frame_storage import FrameStorage
from src.kafka_producer import KafkaPublisher


class FakeDetector:
    """Return fixed detections for each image in a batch."""

    def __init__(self,rows):
        """Store the fixed detections and initialize the call log."""
        self.rows=rows; self.calls=[]
    def predict(self,images,threshold):
        """Record batch parameters and return the fixed detections."""
        self.calls.append((len(images),threshold)); return [self.rows for _ in images]


def setup(config,metrics,producer,rows):
    """Build a test pipeline with a fake detector and producer."""
    detector=FakeDetector(rows); publisher=KafkaPublisher(config['kafka'],metrics,producer)
    return Pipeline(config,detector,publisher,FrameStorage(config['storage']['directory']),metrics),detector


def test_batch_threshold_disabled(config,metrics,producer,frame,detection):
    """Verify batching respects enabled cameras and per-camera thresholds."""
    config['cameras'][1]['confidence_threshold']=.95
    p,d=setup(config,metrics,producer,[detection]); assert len(p.cameras)==2
    p.cameras[0].enqueue(frame); p.cameras[1].enqueue(replace(frame,camera_id='camera_002'))
    frames=p.batch(); assert len(frames)==2
    p.process(frames)
    messages={json.loads(m[2])['camera_id']:json.loads(m[2]) for m in producer.messages}
    assert d.calls==[(2,.5)] and messages['camera_001']['frame_ref'] and messages['camera_001']['results']
    assert messages['camera_002']['frame_ref'] is None and messages['camera_002']['results']==[]


def test_slow_camera_and_reset(config,metrics,producer,frame,detection):
    """Check single-camera batches and fresh track IDs after reconnect."""
    p,d=setup(config,metrics,producer,[detection]); p.cameras[1].enqueue(replace(frame,camera_id='camera_002'))
    start=time.monotonic(); batch=p.batch(); assert len(batch)==1 and time.monotonic()-start<.2
    p.process(batch); p.process([replace(batch[0],generation=2,frame_id=124)])
    ids=[json.loads(m[2])['results'][0]['object_id'] for m in producer.messages]
    assert ids==['track_1','track_2']


def test_inference_failure(config,metrics,producer,frame):
    """Verify inference failures are counted and reported in messages."""
    p,d=setup(config,metrics,producer,[])
    def fail(*a):
        """Simulate a failed inference call."""
        raise RuntimeError('bad')
    d.predict=fail; p.process([frame]); msg=json.loads(producer.messages[0][2])
    assert msg['processing_status']['status']=='inference_error' and msg['frame_ref'] is None
    assert metrics.counts[frame.camera_id]['inference_errors']==1


def test_storage_failure(config,metrics,producer,frame,detection,monkeypatch):
    """Verify storage errors preserve detections and omit the frame reference."""
    p,d=setup(config,metrics,producer,[detection])
    def fail(*a):
        """Simulate a failed frame write."""
        raise OSError('disk')
    monkeypatch.setattr(p.storage,'save',fail); p.process([frame]); msg=json.loads(producer.messages[0][2])
    assert msg['processing_status']['status']=='storage_error' and msg['results'] and msg['frame_ref'] is None


def test_single_camera(config,metrics,producer,frame):
    """Verify the pipeline processes frames with one enabled camera."""
    config['cameras'][1]['enabled']=False
    p,d=setup(config,metrics,producer,[]); p.cameras[0].enqueue(frame); p.process(p.batch())
    assert len(p.cameras)==1 and len(producer.messages)==1


def test_threaded_run_fault_isolation(config,metrics,producer,frame,detection):
    """Verify one camera keeps processing when another fails to connect."""
    from src.camera import Camera
    class Reader:
        """Simulate an outage on the first camera and frames on the second."""

        def __init__(self,url,*a):
            """Store the camera URL and initialize the frame index."""
            self.url=url; self.i=0
        def open(self):
            """Fail to connect to the first camera."""
            if '001' in self.url: raise ConnectionError('simulated outage')
        def read(self,stop):
            """Return a test frame after a short wait unless stopping."""
            stop.wait(.005); return None if stop.is_set() else frame.image
        def close(self):
            """Provide a no-op close for the simulated stream."""
            pass
    def camera_factory(*args):
        """Create a camera that uses the simulated reader."""
        return Camera(*args,reader_factory=Reader)
    pub=KafkaPublisher(config['kafka'],metrics,producer)
    p=Pipeline(config,FakeDetector([detection]),pub,FrameStorage(config['storage']['directory']),metrics,camera_factory=camera_factory)
    elapsed,unresolved=p.run(.12)
    assert elapsed>=.12 and unresolved==0 and producer.closed
    assert not any(c.is_alive() for c in p.cameras)
    assert metrics.counts['camera_002']['processed']>0 and metrics.counts['camera_001']['processed']==0

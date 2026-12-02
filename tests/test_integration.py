"""Opt-in real service tests. Run inside pipeline container after Compose startup."""
import os,time,json,uuid
from pathlib import Path
import pytest
from src.config import load_config
from src.camera import FFmpegReader
from src.detector import Detector
import threading

pytestmark=pytest.mark.integration


@pytest.mark.parametrize('count',[2,4])
def test_live_rtsp(count):
    """Verify two or four live RTSP streams yield frames."""
    config=load_config('config/config.yaml')
    readers=[]
    try:
        for camera in config['cameras'][:count]:
            reader=FFmpegReader(camera['url'],10,'cpu'); readers.append(reader); reader.open()
        for reader in readers:
            image=reader.read(threading.Event()); assert image.size>0
    finally:
        for reader in readers: reader.close()


def test_real_model():
    """Verify the real detector returns one result list per image."""
    import numpy as np
    config=load_config('config/config.yaml')['inference']
    config['device']=os.getenv('TEST_DEVICE','cpu')
    d=Detector(config)
    result=d.predict([np.zeros((360,640,3),np.uint8),np.zeros((360,640,3),np.uint8)],.5)
    assert len(result)==2 and all(isinstance(x,list) for x in result)


def test_live_kafka_pipeline():
    """Verify live Kafka messages and frame references across cameras."""
    from confluent_kafka import Consumer
    c=Consumer({'bootstrap.servers':os.getenv('KAFKA_BOOTSTRAP','kafka:9092'),'group.id':'integration-'+uuid.uuid4().hex,'auto.offset.reset':'latest'})
    c.subscribe(['detections','camera-status']); seen=set(); cameras=set(); deadline=time.monotonic()+60
    try:
        while time.monotonic()<deadline and (len(seen)<2 or len(cameras)<2):
            m=c.poll(1)
            if m is None or m.error(): continue
            msg=json.loads(m.value()); assert m.key().decode()==msg['camera_id']
            seen.add(m.topic())
            if m.topic()=='detections':
                assert set(msg)=={'camera_id','timestamp','frame_id','model','results','frame_ref','processing_status'}
                assert msg['processing_status']['status']=='success'
                if msg['frame_ref']:
                    assert (Path('outputs/frames')/msg['frame_ref'].removeprefix('frames/')).exists()
                cameras.add(msg['camera_id'])
            else: assert msg['status'] in {'online','offline','degraded'}
        assert seen=={'detections','camera-status'} and len(cameras)>=2
    finally: c.close()

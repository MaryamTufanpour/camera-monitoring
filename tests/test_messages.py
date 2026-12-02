import json
from datetime import datetime
from src.messages import detection_message,status_message


def test_exact_schema(frame,config,detection):
    """Verify the detection message schema, field types, and UTC timestamp."""
    result={'object_id':'track_1',**detection}
    msg=detection_message(frame,config['inference'],[result],'frames/camera_001/2026-12-01/123.jpg',42)
    assert set(msg)=={'camera_id','timestamp','frame_id','model','results','frame_ref','processing_status'}
    assert set(msg['model'])=={'name','version'}
    assert set(msg['results'][0])=={'object_id','class','confidence','bounding_box'}
    assert set(msg['results'][0]['bounding_box'])=={'x','y','width','height'}
    assert set(msg['processing_status'])=={'status','processing_time_ms'}
    assert datetime.fromisoformat(msg['timestamp'].replace('Z','+00:00')).utcoffset().total_seconds()==0
    assert isinstance(msg['frame_id'],int) and isinstance(msg['results'][0]['confidence'],float)
    assert 'base64' not in json.dumps(msg).lower()


def test_empty(frame,config):
    """Verify an empty detection message has no frame reference."""
    msg=detection_message(frame,config['inference'],[],None,1)
    assert msg['results']==[] and msg['frame_ref'] is None


def test_status():
    """Verify the schema and UTC timestamps for each camera status."""
    for status in ['online','offline','degraded']:
        msg=status_message('camera_001',status,'test')
        assert set(msg)=={'camera_id','timestamp','status','reason'} and msg['status']==status and msg['timestamp'].endswith('Z')

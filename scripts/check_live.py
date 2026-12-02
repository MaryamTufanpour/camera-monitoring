"""Check real Kafka messages from a running pipeline. Run inside pipeline container."""
import argparse
import json
from pathlib import Path
import time
import uuid
from confluent_kafka import Consumer
from src.config import load_config


def main():
    """Verify expected camera states and detections from live Kafka messages."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',default='config/config.yaml')
    p.add_argument('--expect',nargs='+',default=['camera_001','camera_002'])
    p.add_argument('--offline')
    p.add_argument('--positive',action='store_true')
    p.add_argument('--negative',action='store_true')
    p.add_argument('--timeout',type=float,default=60)
    a=p.parse_args(); c=load_config(a.config); k=c['kafka']
    consumer=Consumer({'bootstrap.servers':k['bootstrap_servers'],'group.id':'check-'+uuid.uuid4().hex,'auto.offset.reset':'latest','enable.auto.commit':False})
    consumer.subscribe([k['detections_topic'],k['camera_status_topic']]); start=time.monotonic()
    seen=set(); online=set(); offline=False; positive=False; negative=False
    try:
        while time.monotonic()-start<a.timeout:
            record=consumer.poll(1)
            if record is None: continue
            if record.error(): continue
            msg=json.loads(record.value()); cid=msg['camera_id']; assert record.key().decode()==cid
            if record.topic()==k['camera_status_topic']:
                if msg['status'] in ('online','degraded'): online.add(cid)
                if cid==a.offline and msg['status']=='offline': offline=True
            else:
                assert set(msg)=={'camera_id','timestamp','frame_id','model','results','frame_ref','processing_status'}
                if msg['processing_status']['status']!='success': continue
                seen.add(cid)
                if msg['results']:
                    assert msg['frame_ref'] and msg['frame_ref'].startswith('frames/')
                    path=Path(c['storage']['directory'])/msg['frame_ref'].removeprefix('frames/')
                    assert path.exists(),path
                    positive=True
                else:
                    assert msg['frame_ref'] is None
                    negative=True
            if set(a.expect)<=seen and set(a.expect)<=online and (not a.offline or offline) and (not a.positive or positive) and (not a.negative or negative):
                print(json.dumps({'processed_cameras':sorted(seen),'healthy_cameras':sorted(online),'offline_seen':offline,'positive_seen':positive,'negative_seen':negative})); return
        raise SystemExit(f'Scenario not verified before timeout: seen={seen} healthy={online} offline={offline} positive={positive} negative={negative}')
    finally: consumer.close()

if __name__=='__main__': main()

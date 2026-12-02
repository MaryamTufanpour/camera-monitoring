import argparse
import json
import uuid
from confluent_kafka import Consumer


def main():
    """Consume messages from the selected Kafka topics and print them as JSON."""
    p=argparse.ArgumentParser()
    p.add_argument('--bootstrap',default='kafka:9092')
    p.add_argument('--topic',choices=['detections','camera-status','both'],default='both')
    p.add_argument('--from-beginning',action='store_true')
    p.add_argument('--limit',type=int,default=0)
    a=p.parse_args()
    c=Consumer({'bootstrap.servers':a.bootstrap,'group.id':'demo-'+uuid.uuid4().hex,'auto.offset.reset':'earliest' if a.from_beginning else 'latest','enable.auto.commit':False})
    c.subscribe(['detections','camera-status'] if a.topic=='both' else [a.topic])
    count=0
    try:
        while not a.limit or count<a.limit:
            m=c.poll(1)
            if m is None: continue
            if m.error():
                print(m.error(),flush=True)
                continue
            print(json.dumps({'topic':m.topic(),'key':m.key().decode() if m.key() else None,'message':json.loads(m.value())},ensure_ascii=False),flush=True)
            count+=1
    except KeyboardInterrupt:
        pass
    finally:
        c.close()

if __name__=='__main__': main()

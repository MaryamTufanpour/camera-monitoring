import json
from src.kafka_producer import KafkaPublisher
from src.messages import detection_message,status_message


def test_delivery(config,metrics,producer,frame):
    """Verify detection and status publishing, delivery metrics, and flushing."""
    pub=KafkaPublisher(config['kafka'],metrics,producer)
    msg=detection_message(frame,config['inference'],[],None,1)
    assert pub.detection(msg,frame.received)
    pub.status(status_message(frame.camera_id,'online','ok'))
    assert producer.messages[0][:2]==('detections',b'camera_001')
    assert json.loads(producer.messages[0][2])==msg
    assert producer.messages[1][0]=='camera-status'
    assert metrics.counts[frame.camera_id]['kafka_delivered']==2
    assert pub.close()==0 and producer.closed


def test_buffer_retry(config,metrics,producer,frame):
    """Verify one retry on a full queue and failure if it stays full."""
    pub=KafkaPublisher(config['kafka'],metrics,producer); producer.full=1
    assert pub.status(status_message(frame.camera_id,'online','ok'))
    producer.full=2
    assert not pub.status(status_message(frame.camera_id,'online','ok'))
    assert metrics.counts[frame.camera_id]['kafka_failed']==1


def test_broker_error(config,metrics,producer,frame):
    """Verify broker errors count as failed detections and omit latency."""
    pub=KafkaPublisher(config['kafka'],metrics,producer); producer.error='broker failure'
    pub.detection(detection_message(frame,config['inference'],[],None,1),frame.received)
    assert metrics.counts[frame.camera_id]['detection_failed']==1 and not metrics.latencies

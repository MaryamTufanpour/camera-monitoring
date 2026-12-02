import json
import logging

log = logging.getLogger(__name__)


class KafkaPublisher:
    def __init__(self, config, metrics, producer=None):
        self.config, self.metrics = config, metrics
        if producer is None:
            from confluent_kafka import Producer
            producer = Producer({'bootstrap.servers': config['bootstrap_servers'], 'enable.idempotence': True,
                                 'acks': 'all', 'message.timeout.ms': 15000, 'queue.buffering.max.messages': 2000,
                                 'queue.buffering.max.kbytes': 16384, 'linger.ms': 10})
        self.producer = producer

    def send(self, topic, message, received=None):
        camera = message['camera_id']
        def callback(error, _):
            if error is not None:
                log.error('Kafka delivery failed (%s): %s', camera, error)
            self.metrics.delivered(camera, message.get('frame_id'), received, error is None, topic)
        try:
            value = json.dumps(message, allow_nan=False).encode('utf-8')
            for attempt in range(2):
                try:
                    self.producer.produce(topic, key=camera.encode(), value=value, on_delivery=callback)
                    self.metrics.count(camera, 'kafka_enqueued')
                    self.producer.poll(0)
                    return True
                except BufferError:
                    if attempt == 0:
                        self.producer.poll(0.05)
                    else:
                        raise
        except Exception as e:
            log.error('Kafka enqueue failed (%s): %s', camera, e)
            self.metrics.delivered(camera, message.get('frame_id'), received, False, topic)
            return False

    def detection(self, message, received):
        return self.send(self.config['detections_topic'], message, received)

    def status(self, message):
        return self.send(self.config['camera_status_topic'], message)

    def poll(self):
        self.producer.poll(0)

    def close(self):
        remaining = self.producer.flush(20)
        if remaining:
            log.error('%s Kafka messages remain unresolved after flush', remaining)
        return remaining

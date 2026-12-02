import argparse
import json
import logging
import os
import signal
import threading
from datetime import datetime, timezone
from pathlib import Path
from .config import load_config
from .detector import Detector
from .frame_storage import FrameStorage
from .kafka_producer import KafkaPublisher
from .metrics import Metrics, hardware_info
from .pipeline import Pipeline


def run(config_path, duration=None, output=None, cameras=None):
    """Run the monitoring pipeline and return its metrics summary."""
    c = load_config(config_path)
    if cameras:
        enabled = [cam for cam in c['cameras'] if cam['enabled']]
        if cameras > len(enabled):
            raise ValueError('Requested more cameras than enabled')
        selected = {cam['id'] for cam in enabled[:cameras]}
        for cam in c['cameras']:
            cam['enabled'] = cam['id'] in selected
    logging.basicConfig(level=os.getenv('LOG_LEVEL', c.get('log_level','INFO')), format='%(asctime)s | %(levelname)s | %(name)s | %(message)s')
    log = logging.getLogger(__name__)
    log.info('Loading model %s, cameras: %s', c['inference']['model'], [x['id'] for x in c['cameras'] if x['enabled']])
    detector = Detector(c['inference'])
    log.info('Selected device: %s', detector.device)
    storage = FrameStorage(c['storage']['directory'])
    if output:
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
    metrics = Metrics(output/'raw.jsonl' if output else None)
    if detector.device == 'cuda' or c['pipeline']['decoder'] != 'cpu':
        metrics.enable_gpu()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    try:
        publisher = KafkaPublisher(c['kafka'], metrics)
        pipeline = Pipeline(c, detector, publisher, storage, metrics, stop)
        elapsed, unresolved = pipeline.run(duration)
        summary = metrics.summary(elapsed)
        summary['final_active_cameras'] = summary.pop('active_cameras')
        summary['kafka_unresolved_after_flush'] = unresolved
        summary['hardware'] = hardware_info()
        summary['device'] = detector.device
        summary['configuration'] = c
        summary['decoder_final_modes'] = {cam.name: cam.decoder for cam in pipeline.cameras}
        summary['requested_duration_s'] = duration
        summary['completed_requested_duration'] = duration is None or elapsed >= duration
        summary['timestamp'] = datetime.now(timezone.utc).isoformat()
        if output:
            (output/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        log.info('Final metrics: %s', summary)
        return summary
    finally:
        metrics.close()


def main():
    """Parse command-line options and start camera monitoring."""
    p = argparse.ArgumentParser(description='Multi-camera RTSP monitoring')
    p.add_argument('--config', default='config/config.yaml')
    p.add_argument('--duration', type=float)
    p.add_argument('--output')
    p.add_argument('--cameras', type=int, choices=[2,4])
    a = p.parse_args()
    if a.duration is not None and a.duration <= 0:
        p.error('duration must be positive')
    run(a.config, a.duration, a.output, a.cameras)


if __name__ == '__main__':
    main()

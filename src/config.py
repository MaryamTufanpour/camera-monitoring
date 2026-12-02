import os
import re
from pathlib import Path
import yaml


def load_config(path):
    """Load and validate YAML settings, then apply host overrides."""
    with open(path, encoding='utf-8') as f:
        c = yaml.safe_load(f)
    if not isinstance(c, dict):
        raise ValueError('Configuration must be a mapping')
    try:
        i, p, k, s = (c[x] for x in ('inference', 'pipeline', 'kafka', 'storage'))
        if i['device'] not in ('cpu', 'cuda', 'auto'):
            raise ValueError('Invalid inference device')
        for value in (i['batch_size'], i['image_size'], p['queue_size']):
            if type(value) is not int or value < 1:
                raise ValueError('Batch size, image size and queue size must be positive integers')
        for value in (i['batch_timeout_ms'], p['read_timeout_seconds'], p['reconnect_interval_seconds'], p['status_interval_seconds'], c['metrics']['interval_seconds']):
            if not isinstance(value, (int, float)) or not 0 < value < float('inf'):
                raise ValueError('Timeouts and intervals must be positive')
        if not isinstance(i['target_classes'], list) or not i['target_classes'] or not all(isinstance(x, str) and x for x in i['target_classes']):
            raise ValueError('target_classes must be a nonempty list of names')
        for field in ('model', 'model_name', 'model_version'):
            if not isinstance(i[field], str) or not i[field]:
                raise ValueError(f'Invalid {field}')
        if p['decoder'] not in ('cpu', 'cuda', 'auto'):
            raise ValueError('Invalid decoder')
        if s['type'] != 'local' or not isinstance(s['directory'], str) or not s['directory'].strip() or s['retention_days'] <= 0:
            raise ValueError('Invalid local storage settings')
        directory = Path(s['directory'])
        if directory.exists() and not directory.is_dir():
            raise ValueError('Storage path is not a directory')
        if not isinstance(c['cameras'], list) or not c['cameras']:
            raise ValueError('At least one camera must be configured')
        ids = set()
        for cam in c['cameras']:
            cid = cam['id']
            if not isinstance(cid, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', cid) or cid in ids:
                raise ValueError('Invalid or duplicate camera ID')
            ids.add(cid)
            if not isinstance(cam['url'], str) or not cam['url'].startswith(('rtsp://', 'rtsps://')):
                raise ValueError('Camera URL must be RTSP')
            if type(cam['enabled']) is not bool or not 0 <= cam['confidence_threshold'] <= 1:
                raise ValueError('Invalid enabled or confidence value')
            if type(cam['frame_interval']) is not int or cam['frame_interval'] < 1:
                raise ValueError('Invalid frame_interval')
        for field in ('bootstrap_servers', 'detections_topic', 'camera_status_topic'):
            if not isinstance(k[field], str) or not k[field]:
                raise ValueError(f'Invalid Kafka {field}')
        if k['detections_topic'] == k['camera_status_topic']:
            raise ValueError('Topics must differ')
    except (KeyError, TypeError) as e:
        raise ValueError(f'Missing or invalid configuration: {e}') from e
    # Host overrides are useful for local development without Docker DNS.
    k['bootstrap_servers'] = os.getenv('KAFKA_BOOTSTRAP', k['bootstrap_servers'])
    host = os.getenv('RTSP_HOST')
    if host:
        for cam in c['cameras']:
            cam['url'] = cam['url'].replace('://mediamtx:', f'://{host}:')
    return c


def select_device(mode, cuda_available=None):
    """Choose CPU or CUDA for inference based on mode and availability."""
    if mode == 'cpu':
        return 'cpu'
    if cuda_available is None:
        import torch
        cuda_available = torch.cuda.is_available()
    if mode == 'auto':
        return 'cuda' if cuda_available else 'cpu'
    if mode == 'cuda' and cuda_available:
        return 'cuda'
    raise RuntimeError('CUDA requested but unavailable')

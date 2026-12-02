from datetime import datetime, timezone


def utc_now():
    """Return the current UTC time as an ISO 8601 timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def detection_message(frame, model, results, frame_ref, processing_ms, status='success'):
    """Build a detection message with frame, model, and processing details."""
    return {'camera_id': frame.camera_id, 'timestamp': frame.timestamp,
            'frame_id': frame.frame_id, 'model': {'name': model['model_name'], 'version': model['model_version']},
            'results': results, 'frame_ref': frame_ref,
            'processing_status': {'status': status, 'processing_time_ms': round(processing_ms, 3)}}


def status_message(camera_id, status, reason):
    """Build a timestamped camera status message with its reason."""
    return {'camera_id': camera_id, 'timestamp': utc_now(), 'status': status, 'reason': reason}

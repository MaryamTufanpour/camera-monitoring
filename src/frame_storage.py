import os
from pathlib import Path
import time
import cv2


class FrameStorage:
    """Store and expire JPEG frames on the local filesystem."""

    def __init__(self, directory):
        """Create the configured frame storage directory if needed."""
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, frame, results):
        """Save a frame with detections and return its storage reference."""
        if not results:
            return None
        directory = self.root / frame.camera_id / frame.timestamp[:10]
        directory.mkdir(parents=True, exist_ok=True)
        filename = f'{frame.frame_id}.jpg'
        path = directory / filename
        tmp = directory / f'.{filename}.tmp.jpg'
        try:
            if not cv2.imwrite(str(tmp), frame.image):
                raise OSError('JPEG write failed')
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
        # Portable reference relative to configured frame root.
        return 'frames/' + path.relative_to(self.root).as_posix()

    def cleanup(self, retention_days, now=None):
        """Remove expired JPEGs and return the number deleted."""
        cutoff = (time.time() if now is None else now) - retention_days * 86400
        removed = 0
        for path in self.root.glob('*/*/*.jpg'):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except FileNotFoundError:
                pass
        return removed

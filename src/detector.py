import math
from .config import select_device


def bounding_box(coords, width, height):
    """Convert corner coordinates to a box clipped to the image."""
    x1, y1, x2, y2 = coords
    x1, x2 = [max(0, min(width, round(v))) for v in (x1, x2)]
    y1, y2 = [max(0, min(height, round(v))) for v in (y1, y2)]
    return {'x': x1, 'y': y1, 'width': max(0, x2-x1), 'height': max(0, y2-y1)}


def filter_detections(detections, classes, threshold):
    """Keep detections that meet the class and confidence filters."""
    return [d for d in detections if d['class'] in classes and d['confidence'] >= threshold]


class Detector:
    """Run batched object detection for configured classes."""

    def __init__(self, config, model=None, cuda_available=None):
        """Select a device and prepare the model and target classes."""
        self.config = config
        self.device = select_device(config['device'], cuda_available)
        if model is None:
            from ultralytics import YOLO
            from pathlib import Path
            import shutil
            path = Path(config['model'])
            if path.parent != Path('.') and not path.exists():
                if path.name != 'yolov8n.pt':
                    raise FileNotFoundError(f'Custom model not found: {path}')
                model = YOLO(path.name)
                path.parent.mkdir(parents=True, exist_ok=True)
                source = Path(model.ckpt_path)
                if source.resolve() != path.resolve():
                    shutil.copy2(source, path)
            else:
                model = YOLO(str(path))
        self.model = model
        names = model.names
        self.class_ids = [int(i) for i, name in (names.items() if isinstance(names, dict) else enumerate(names)) if name in config['target_classes']]
        if not self.class_ids:
            raise ValueError('No target class exists in model')
        available = set(names.values() if isinstance(names, dict) else names)
        if set(config['target_classes']) - available:
            raise ValueError('Some target classes are not in the model')

    def predict(self, images, min_confidence):
        """Run inference and return one detection list per image."""
        if not images:
            return []
        predictions = self.model.predict(images, device=self.device, imgsz=self.config['image_size'],
                                         conf=max(0.001, min_confidence), classes=self.class_ids, verbose=False)
        if len(predictions) != len(images):
            raise RuntimeError('Inference result count does not match batch')
        output = []
        for image, prediction in zip(images, predictions):
            height, width = image.shape[:2]
            rows = []
            for box in prediction.boxes:
                score = float(box.conf.item())
                coords = box.xyxy[0].tolist()
                if not math.isfinite(score) or not all(map(math.isfinite, coords)):
                    continue
                bb = bounding_box(coords, width, height)
                if bb['width'] and bb['height']:
                    rows.append({'class': prediction.names[int(box.cls.item())], 'confidence': round(score, 6), 'bounding_box': bb})
            output.append(rows)
        return output

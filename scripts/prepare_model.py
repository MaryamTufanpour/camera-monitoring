"""Download official YOLOv8n weights using Ultralytics, persist under models/."""
from pathlib import Path
import shutil
from ultralytics import YOLO


def main():
    """Download and save YOLOv8n weights if they are missing."""
    dest=Path('models/yolov8n.pt')
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        model=YOLO('yolov8n.pt')
        source=Path(model.ckpt_path)
        shutil.copy2(source,dest)
        if source.resolve()==Path('yolov8n.pt').resolve():
            source.unlink()
    print(dest)


if __name__=='__main__':
    main()

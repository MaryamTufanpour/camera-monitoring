import os,time
from dataclasses import replace
import cv2
import pytest
from src.frame_storage import FrameStorage


def test_meaningful(tmp_path,frame,detection):
    """Verify frames with detections are saved and can be read as JPEGs."""
    s=FrameStorage(tmp_path)
    assert s.save(frame,[]) is None and not list(tmp_path.rglob('*.jpg'))
    ref=s.save(frame,[detection]); assert ref=='frames/camera_001/2026-12-01/123.jpg'
    path=tmp_path/ref.removeprefix('frames/')
    assert cv2.imread(str(path)).shape==frame.image.shape
    s.save(replace(frame,frame_id=124),[detection]); s.save(replace(frame,camera_id='camera_002'),[detection])
    assert len(list(tmp_path.rglob('*.jpg')))==3


def test_failure(monkeypatch,tmp_path,frame,detection):
    """Verify failed JPEG writes raise an error and leave no image behind."""
    monkeypatch.setattr(cv2,'imwrite',lambda *a:False)
    with pytest.raises(OSError): FrameStorage(tmp_path).save(frame,[detection])
    assert not list(tmp_path.rglob('*.jpg'))


def test_retention(tmp_path,frame,detection):
    """Verify cleanup removes expired JPEGs and keeps newer ones."""
    s=FrameStorage(tmp_path); s.save(frame,[detection]); s.save(replace(frame,frame_id=124),[detection])
    old=next(tmp_path.rglob('123.jpg')); now=time.time(); os.utime(old,(now-31*86400,now-31*86400))
    assert s.cleanup(30,now)==1 and not old.exists() and next(tmp_path.rglob('124.jpg')).exists()

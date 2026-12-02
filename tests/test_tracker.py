from src.tracker import Tracker,iou


def test_stable(detection):
    """Verify nearby detections keep their track ID across frames."""
    t=Tracker(); a=t.update([detection])[0]
    moved={**detection,'bounding_box':{**detection['bounding_box'],'x':12}}
    assert t.update([moved])[0]['object_id']==a['object_id']
    assert iou(detection['bounding_box'],detection['bounding_box'])==1


def test_independence(detection):
    """Verify ID counters are independent and survive a reset."""
    a,b=Tracker(),Tracker(); a.update([detection]); a.reset()
    assert a.update([detection])[0]['object_id']=='track_2'
    assert b.update([detection])[0]['object_id']=='track_1'


def test_multiple_and_expire(detection):
    """Verify distinct tracks expire after too many missed frames."""
    t=Tracker(max_missed=1)
    other={**detection,'class':'car'}
    ids=[d['object_id'] for d in t.update([detection,other])]
    assert len(set(ids))==2
    assert t.update([])==[]; assert t.update([])==[]
    assert not t.tracks
    assert t.update([detection])[0]['object_id'] not in ids

"""Small class-aware greedy IoU tracker; one instance per camera."""


def iou(a, b):
    """Return the intersection over union of two bounding boxes."""
    w = max(0, min(a['x']+a['width'], b['x']+b['width'])-max(a['x'], b['x']))
    h = max(0, min(a['y']+a['height'], b['y']+b['height'])-max(a['y'], b['y']))
    union = a['width']*a['height'] + b['width']*b['height'] - w*h
    return w*h/union if union else 0.0


class Tracker:
    """Track detections across frames by class and bounding-box overlap."""

    def __init__(self, threshold=0.25, max_missed=5):
        """Initialize an empty tracker with an IoU threshold and missed-frame limit."""
        self.threshold, self.max_missed = threshold, max_missed
        self.tracks = {}
        self.next_id = 1

    def reset(self):
        """Clear active tracks while preserving the ID counter."""
        self.tracks.clear()  # Keep counter to avoid reusing IDs after reconnect.

    def update(self, detections):
        """Match detections to tracks and return them with track IDs."""
        candidates = []
        for tid, (old, missed) in self.tracks.items():
            for j, new in enumerate(detections):
                if old['class'] == new['class']:
                    score = iou(old['bounding_box'], new['bounding_box'])
                    if score >= self.threshold:
                        candidates.append((score, tid, j))
        matched, assigned = set(), {}
        for _, tid, j in sorted(candidates, reverse=True):
            if tid not in matched and j not in assigned:
                matched.add(tid)
                assigned[j] = tid
        for tid in list(self.tracks):
            old, missed = self.tracks[tid]
            if tid not in matched:
                if missed + 1 > self.max_missed:
                    del self.tracks[tid]
                else:
                    self.tracks[tid] = (old, missed+1)
        results = []
        for j, detection in enumerate(detections):
            tid = assigned.get(j)
            if tid is None:
                tid = self.next_id
                self.next_id += 1
            self.tracks[tid] = (detection, 0)
            results.append({'object_id': f'track_{tid}', **detection})
        return results

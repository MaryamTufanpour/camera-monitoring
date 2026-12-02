import time,json
import pytest
from src.metrics import Metrics


def test_metrics(monkeypatch,tmp_path):
    """Verify throughput, latency, resource summaries, and JSONL output."""
    m=Metrics(tmp_path/'raw.jsonl')
    m.count('a','processed',10); m.count('a','skipped',4); m.count('a','dropped',2)
    monkeypatch.setattr(time,'monotonic',lambda:100.)
    m.delivered('a',1,99.9,True,'detections'); m.delivered('a',2,99.7,True,'detections')
    m.delivered('a',3,99.5,False,'detections'); m.inference_time(20,2); m.sample_resources()
    s=m.summary(2)
    assert s['overall_processed_fps']==5 and s['median_ingress_to_ack_ms']==pytest.approx(200)
    assert s['p95_ingress_to_ack_ms']==pytest.approx(290) and s['median_batch_inference_ms']==20
    assert s['mean_resources']['process_rss_mb']>0 and s['mean_resources']['gpu_util_percent'] is None
    assert s['per_camera_counts']['a']['dropped']==2 and s['latency_samples']==2
    m.close(); rows=[json.loads(line) for line in (tmp_path/'raw.jsonl').read_text().splitlines()]
    assert {r['kind'] for r in rows}=={'delivery','inference','resources'}

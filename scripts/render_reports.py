"""Render reports using recorded benchmark/evaluation JSON; never generate data."""
import argparse
import json
from pathlib import Path


def render_benchmark(path, out):
    """Render a recorded benchmark summary as a Markdown report."""
    d=json.loads(Path(path).read_text()); c=d['configuration']; i=c['inference']
    lines=['# Performance report (recorded run)','',f"Source: `{path}`. Duration: {d['duration_s']:.2f} s; requested window completed: {d['completed_requested_duration']}.", '',f"Hardware: `{d['hardware']}`",f"Device: {d['device']}; decoder modes: `{d['decoder_final_modes']}`.",f"Model: {i['model']}; input {i['image_size']}; batch {i['batch_size']}; peak active cameras: {d['peak_active_cameras']}.",'','| Camera | Stream properties | Interval | Processed FPS | Queue drops | Skipped | Detection ACKs | Detection failures |','|---|---|---:|---:|---:|---:|---:|---:|']
    for cam in c['cameras']:
        if not cam['enabled']: continue
        cid=cam['id']; v=d['per_camera_counts'].get(cid,{})
        lines.append(f"| {cid} | {d['stream_info'].get(cid,'N/A')} | {cam['frame_interval']} | {d['per_camera_processed_fps'].get(cid,0):.2f} | {v.get('dropped',0)} | {v.get('skipped',0)} | {v.get('detection_delivered',0)} | {v.get('detection_failed',0)} |")
    for key in ('overall_processed_fps','median_ingress_to_ack_ms','p95_ingress_to_ack_ms','latency_samples','median_batch_inference_ms','p95_batch_inference_ms','mean_resources','kafka_unresolved_after_flush'):
        lines.append(f'- {key}: {d[key]}')
    lines.extend(['','Latency: decoded frame ingress to successful Kafka delivery callback, not camera capture-to-ACK. FPS includes processing attempts; successes are separately counted in summary.json. Sampling skips and queue drops are separate. Resource sampling is system/process scoped and not total Compose usage.','', 'Review the raw JSONL and note any startup, outage, or unrepresentative video conditions before submitting.'])
    Path(out).write_text('\n'.join(lines)+'\n')


def render_evaluation(path,out):
    """Render recorded model evaluation results as a Markdown report."""
    d=json.loads(Path(path).read_text()); lines=['# Model evaluation (recorded run)','',f"Model: {d['model']}; class: {d['target_class']}; video: `{d['video']}` ({d['fps']} FPS).",'','| Threshold | Confirm frames | False alarms/h | Detected | Missed | Mean delay (s) |','|---:|---:|---:|---:|---:|---:|']
    for r in d['threshold_results']:
        lines.append(f"| {r['threshold']} | {r['consecutive']} | {r['false_alarms_per_hour']} | {r['detected_intervals']} | {r['missed_intervals']} | {r['mean_first_detection_delay_s']} |")
    r=d['recommended']; lines+=['',f"Recommended: {r['threshold']} with {r['consecutive']} consecutive frames." if r else 'Recommendation unavailable: check coverage.','Selection rule: maximize detected interval rate, minimize false alarms/hour, then delay, then favor higher threshold.','Inspect the saved failure examples and add observed error causes. No spatial ground truth; interval-level presence only. Consecutive confirmation is evaluated offline, not applied in live pipeline.']
    Path(out).write_text('\n'.join(lines)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('kind',choices=['benchmark','evaluation']); p.add_argument('input'); p.add_argument('output'); a=p.parse_args()
    (render_benchmark if a.kind=='benchmark' else render_evaluation)(a.input,a.output)

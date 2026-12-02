# Performance report (recorded run)

Source: `outputs/benchmarks/cpu-2/summary.json`. Duration: 16.61 s; requested window completed: False.

Hardware: `{'platform': 'Linux-7.0.0-44-generic-x86_64-with-glibc2.36', 'cpu': '11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz', 'logical_cpus': 8, 'ram_mb': 23772.203125, 'gpu_names': []}`
Device: cpu; decoder modes: `{'camera_001': 'cpu', 'camera_002': 'cpu'}`.
Model: models/yolov8n.pt; input 640; batch 2; peak active cameras: 2.

| Camera | Stream properties | Interval | Processed FPS | Queue drops | Skipped | Detection ACKs | Detection failures |
|---|---|---:|---:|---:|---:|---:|---:|
| camera_001 | {'codec_name': 'h264', 'width': 1280, 'height': 720, 'avg_frame_rate': '30000/1001'} | 5 | 1.32 | 66 | 351 | 22 | 0 |
| camera_002 | {'codec_name': 'h264', 'width': 1920, 'height': 1080, 'avg_frame_rate': '30/1'} | 5 | 1.26 | 66 | 347 | 21 | 0 |
- overall_processed_fps: 2.5894040200422617
- median_ingress_to_ack_ms: 1157.100807000461
- p95_ingress_to_ack_ms: 2317.905505999987
- latency_samples: 43
- median_batch_inference_ms: 444.5170339995457
- p95_batch_inference_ms: 1282.842469499837
- mean_resources: {'system_cpu_percent': 53.95, 'process_cpu_percent': 161.3, 'system_ram_used_mb': 6428.25, 'process_rss_mb': 421.552734375, 'child_rss_mb': 136.82421875, 'gpu_util_percent': None, 'gpu_memory_used_mb': None}
- kafka_unresolved_after_flush: 0

Latency: decoded frame ingress to successful Kafka delivery callback, not camera capture-to-ACK. FPS includes processing attempts; successes are separately counted in summary.json. Sampling skips and queue drops are separate. Resource sampling is system/process scoped and not total Compose usage.

Review the raw JSONL and note any startup, outage, or unrepresentative video conditions before submitting.

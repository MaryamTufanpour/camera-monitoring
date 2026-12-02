# Code walkthrough — interview preparation

The project intentionally uses a single application process with one reader thread per camera, one shared detector, no frontend and no additional services beyond RTSP/Kafka and simulated publishers. Dependencies that are absent in unit tests (YOLO, Kafka) are imported when their real classes are constructed.

| File | Main entry points | Inputs → outputs and failure handling |
|---|---|---|
| `src/config.py` | `load_config`, `select_device` | YAML → validated dict; rejects malformed IDs, settings, missing keys; environment host overrides; CUDA fail-fast. |
| `src/main.py` | `run`, `main` | CLI/config → construct detector, storage, metrics, producer, pipeline; signal handler sets stop; export summary. |
| `src/camera.py` | `Frame`, `FFmpegReader.open/read/close`, `Camera.run/enqueue/set_status` | RTSP URL → probe dimensions, decode BGR through rawvideo pipe, timeout with select, sample every N, put into bounded queue. Retry failed stream, drop oldest, publish heartbeat. |
| `src/detector.py` | `Detector.predict`, `bounding_box`, `filter_detections` | Batch of NumPy BGR frames → YOLO results matched by order; clamp original-size bounding boxes, filter configured classes and threshold. |
| `src/tracker.py` | `iou`, `Tracker.update/reset` | Detections → track IDs. Compute IoU for matching class, sort candidate matches, greedily choose one-to-one pairs, create new IDs, age unmatched tracks. Reset tracks on reconnect without resetting ID counter. |
| `src/pipeline.py` | `Pipeline.batch/process/run` | Independent queues → fair batch with timeout, one inference call, filter each frame, track, save meaningful JPEG, serialize, send. Failures reported as status, other cameras continue. |
| `src/frame_storage.py` | `FrameStorage.save/cleanup` | Frame+results → logical JPEG reference or null; atomic rename, cleanup by file age. |
| `src/messages.py` | `utc_now`, `detection_message`, `status_message` | Python fields → exact assignment dictionaries; UTC timestamp and processing status. |
| `src/kafka_producer.py` | `KafkaPublisher.send/detection/status/poll/close` | Dict → JSON bytes, camera key, asynchronous callback; buffer retry, delivery error and unresolved flush logging. |
| `src/metrics.py` | `Metrics.count/state/stream/delivered/inference_time/sample_resources/summary` | Thread-safe counts, monotonic ingress-to-ACK latency, resource samples → raw JSONL and aggregate JSON. |
| `scripts/evaluate_model.py` | `validate_annotations`, `evaluate_scores`, `recommend`, `evaluate` | Video+interval labels → cached confidence scores, threshold comparison, alert episode rate, first-detection delay, representative errors. |
| `scripts/benchmark.py` | `main` | Runs real pipeline for duration, exports measurements. |
| `scripts/generate_test_videos.py`, `download_sample_videos.py`, `simulate_cameras.sh` | Generate/download/publish | Licensed or synthetic MP4 → looping, paced RTSP path. |
| `scripts/check_live.py`, `run_live_scenarios.sh` | Live service assertions | New Kafka records → success/failure of expected cameras, schema and storage; publisher outage test. |

## Lifecycle of one frame

1. A camera thread uses FFprobe to find resolution then FFmpeg to decode one BGR frame (original width × height × 3). The timestamp is taken when the full frame has arrived; the monotonically increasing frame ID is per camera.
2. If the decoded index modulo `frame_interval` is not zero, count it as skipped. Otherwise enqueue. If queue full, drop oldest and count overflow. This keeps memory bounded; actual network/decoder loss is not measured.
3. `Pipeline.batch()` walks cameras round-robin, taking no more than one per camera per batch, waiting at most `batch_timeout_ms`. A missing stream never blocks indefinitely.
4. Detector predicts once on list of images using minimum threshold of that batch, returns ordered lists; then each camera threshold is applied separately. Bounding boxes are original decoded pixel coordinates.
5. Each camera has its own tracker; matching via IoU and class. Reconnect generation change clears old associations.
6. If target detections exist, JPEG is written; otherwise `frame_ref=null`. Store exception reports `storage_error`; inference error publishes empty result and error status.
7. Metadata dict is encoded as UTF-8 JSON, sent with camera key. Delivery callback records ACK or failure and measures monotonic elapsed milliseconds. No image bytes on Kafka.

## Changes during live review

| Change | Where |
|---|---|
| Confidence / sampling / enable | Active YAML: `cameras[].confidence_threshold`, `.frame_interval`, `.enabled`. Restart pipeline. |
| Add camera | Add unique ID/RTSP URL in YAML; create new publisher service only for a simulated stream. Camera reader and tracker created automatically. |
| Model / class / resolution | `inference.model`, `.model_name`, `.model_version`, `.target_classes`, `.image_size` (use a compatible detection model). |
| Batch / latency | `inference.batch_size`, `.batch_timeout_ms`, `pipeline.queue_size`. Measure drops and latency. |
| CPU/GPU | `inference.device`; for NVIDIA container use GPU Compose override. `pipeline.decoder` independent. |
| Reconnect timeout | `pipeline.reconnect_interval_seconds`, `.read_timeout_seconds`, `.status_interval_seconds`. |
| Kafka topic | `kafka.detections_topic`, `.camera_status_topic`, broker topic init and consumer; assignment forbids renaming submitted fields/topics. |
| Retention | `storage.retention_days`; Kafka retention in Compose init; keep synchronized if required. |
| Schema extension | `src/messages.py` and `tests/test_messages.py`; document any added field, do not rename original ones. |
| IoU tracking tuning | `Tracker.__init__` threshold and `max_missed`; can expose in YAML if asked. |

Interview points: why one model rather than four, why independent tracker state, why Kafka metadata not images, what counts as a false alarm episode, why measuring from decoded ingress is not camera capture latency, why skipping frames does not reduce decode work, why GPU decode and GPU inference are different, how a camera fails without blocking others, and why synthetic video is not accuracy evidence. Discuss honest limitations and alternatives (DeepStream, ByteTrack, persistent delivery spool).

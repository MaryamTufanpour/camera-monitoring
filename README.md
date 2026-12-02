# AI Camera Monitoring

A small, CPU-first proof of concept for the AI Engineer practical assignment. Four looping RTSP camera streams (or two on weaker laptops) are read independently, sampled and batched. One pretrained YOLOv8n model detects people/cars, an independent tracker assigns IDs, meaningful JPEGs are retained locally, and Kafka receives metadata only.

**Verification status:** 56 unit tests passed (75% source coverage) in the available CPU environment; four synthetic H.264 videos were generated and decoded. Docker, live MediaMTX/Kafka, actual YOLO weights, NVIDIA inference/decoding, the 10-minute benchmark and company evaluation data were unavailable. See [checklist](docs/SUBMISSION_CHECKLIST.md) and [limitations](reports/limitations.md). This is an implementation for local verification, not a fully validated deployment. No performance figures have been invented.

## 1. Objective and assignment requirements

RTSP input → detection and tracking → one JSON message per processed frame (`detections`) → local JPEG only for meaningful frames → camera health (`camera-status`). Cameras are individually configurable and reconnect automatically. Both Kafka metadata and images have 30-day retention. The original assignment prefers NVIDIA DeepStream and GPU decoding; this implementation uses a portable Python/FFmpeg approach because the development laptop has no NVIDIA GPU. GPU support is provided but not verified. Reports and demo guidance are included; company videos and actual hardware measurements still need to be supplied.

## 2. Architecture

```mermaid
flowchart LR
    V[Looping MP4 files] --> F[FFmpeg publishers]
    F --> R[MediaMTX RTSP]
    R --> A[Independent camera readers]
    A --> Q[Bounded per-camera queues]
    Q --> B[Round-robin batch]
    B --> Y[One YOLO model]
    Y --> T[Independent camera trackers]
    T --> S{Target detection?}
    S -->|Yes| J[Local JPEG]
    S -->|No| M[JSON metadata]
    J --> M
    M --> K[Kafka detections]
    A --> H[Kafka camera-status]
```

See [architecture report](reports/architecture.md) for sequence, state, storage and batching diagrams. Python 3.11, FFmpeg/FFprobe, OpenCV, Ultralytics YOLO, PyTorch, Apache Kafka (KRaft), confluent-kafka, MediaMTX, YAML, pytest, psutil and optional NVML. The custom class-aware IoU tracker is smaller than ByteTrack and does not require another dependency; it has weaker association during occlusion and fast motion. There is no database, frontend or Redis.

## 3. Directory layout and modules

```text
ai-camera-monitoring/
├── config/       # four-camera, two-camera CPU, GPU and RTSP configuration
├── src/          # production processing pipeline
│   ├── main.py, config.py
│   ├── camera.py, detector.py, tracker.py, pipeline.py
│   ├── messages.py, kafka_producer.py, frame_storage.py, metrics.py
├── scripts/      # sample preparation, evaluation, benchmark, consumer, live checks
├── tests/        # unit tests + opt-in real-service integration tests
├── data/         # videos, evaluation clips and annotations
├── models/       # weights downloaded on first use / supplied by user
├── outputs/      # frames, logs, benchmarks, evaluation
├── reports/      # architecture, measured-result templates, scale, limitations
├── docs/         # demo, code walkthrough, Git, submission checklist
├── Dockerfile, Dockerfile.gpu, Dockerfile.publisher
├── docker-compose.yml, docker-compose.gpu.yml
├── requirements.txt, requirements-dev.txt, pytest.ini
└── README.md
```

`main` loads config/model once, constructs the pipeline and handles signals. `camera` starts FFprobe/FFmpeg readers and samples frames into small queues. `detector` maps YOLO predictions to original pixel coordinates; `tracker` uses class-aware IoU; `pipeline` batches fairly, filters per camera, stores images and sends metadata. `messages` builds the schema. `kafka_producer` handles asynchronous delivery callbacks. `frame_storage` writes atomically and removes expired files. `metrics` records counters, actual delivery latency and resource usage. See [walkthrough](docs/CODE_WALKTHROUGH.md).

## 4. Prerequisites and Ubuntu setup

Ubuntu 22.04/24.04 x86-64, Docker Engine with Compose v2 plugin, Python 3.11 (for local development), FFmpeg, disk space for Docker images/model/frames. CPU mode requires no NVIDIA GPU or toolkit. Start with two streams on an Intel Iris Xe laptop, 8–16 GB RAM recommended for Docker and inference; capacity is not measured. Install Docker following the official [Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/); if permitted, configure non-root access per Docker docs (docker group is effectively root-equivalent), or use `sudo docker`.

```bash
sudo apt update
sudo apt install -y ffmpeg git unzip python3-venv
unzip ai-camera-monitoring.zip
cd ai-camera-monitoring
docker version
docker compose version
mkdir -p data/videos models outputs/frames outputs/benchmarks outputs/evaluation
```

Python 3.11 is used in the container; for local execution use an existing Conda env or Python 3.11 installation. The first run requires Internet for image builds and pretrained weights. Subsequent offline runs need all image layers and the `models/yolov8n.pt` file cached. No credentials in the archive. If first model download fails, use the official YOLOv8n weights from Ultralytics and place them at that path.

## 5. Prepare sample videos (no physical camera)

Default Compose automatically generates four deterministic 640×360, 15 FPS synthetic H.264 clips if `data/videos/camera_001.mp4` through `camera_004.mp4` are missing. They are useful for RTSP/empty-result infrastructure testing, not real-world model accuracy. **For a meaningful detection demo, use real clips.** Two licensed Wikimedia source videos can be downloaded, converted and reused as four distinct RTSP streams (same footage on cameras 1/3 and 2/4):

```bash
python3 scripts/download_sample_videos.py --demo-set
# or supply a licensed direct video URL and attribution
python3 scripts/download_sample_videos.py --url 'YOUR_DIRECT_VIDEO_URL' --camera camera_001 --license 'Author, license, source page'
# Offline fallback, only fills missing clips
python3 scripts/generate_test_videos.py --missing-only
```

Download availability was not tested due to DNS restrictions. You can manually download the originals from [pedestrians](https://commons.wikimedia.org/wiki/File:People_waiting_to_cross_the_street.webm) and [street traffic](https://commons.wikimedia.org/wiki/File:Street_traffic.webm), and convert via `ffmpeg -i input.webm -an -c:v libx264 -pix_fmt yuv420p data/videos/camera_001.mp4`. Retain the corresponding attribution, license and modification notice (see `data/videos/ASSET_LICENSES.md`). To use local clips, name them `camera_001.mp4` etc. Use authorized footage only. Publishers use `-re -stream_loop -1` and H.264 encoding, each on a distinct RTSP path. `config/mediamtx.yml` serves TCP RTSP on port 8554. This is a true RTSP pipeline, not direct video-file inference. `rtsp://localhost:8554/camera_001` works from host when Compose is running. Containers use `rtsp://mediamtx:8554/camera_001`. Test with:

```bash
ffplay -rtsp_transport tcp rtsp://localhost:8554/camera_001
```

FFmpeg automatically loops; publisher container restart policy restarts failed FFmpeg. Changes to source files require publisher restart. The four-stream simulation uses H.264; external H.265 input can be configured but is unverified. For 4MP experiments, use representative authorized 4MP clips; no 4MP result is claimed.

## 6. Run on CPU with Docker (recommended)

Four cameras, default CPU:

```bash
docker compose up --build
```

Two cameras on weaker hardware (starts only required publishers; leave default YAML unchanged):

```bash
docker compose down
CONFIG_FILE=config/config.cpu.yaml docker compose up --build pipeline
```

The `pipeline` service depends on `publisher1` and `publisher2`; the default full `up` also starts 3 and 4. `prepare` generates missing sample videos, `kafka-init` creates topics after Kafka health check, and camera readers retry even if publishers are not ready. The model loads once; missing official weights are downloaded and copied to the mounted `models` directory. For preparation explicitly:

```bash
docker compose build pipeline
docker compose run --rm --no-deps pipeline python -m scripts.prepare_model
```

For background startup use `-d`; view logs and stop:

```bash
docker compose logs -f pipeline
docker compose ps
docker compose down
```

Outputs are mounted under `outputs/` and Kafka data persists in named volume `kafka-data`. Containers may create root-owned local files; fix ownership of project directories if needed with `sudo chown -R "$USER":"$(id -gn)" data models outputs`. Do not use `down -v` unless you intend to delete Kafka data. RTSP and broker host ports bind to localhost; no authentication/TLS in this local assignment. Do not expose it on a public network.

## 7. GPU and auto mode

GPU inference needs a compatible NVIDIA driver, Docker NVIDIA Container Toolkit, and CUDA-enabled PyTorch. The GPU Dockerfile uses PyTorch 2.5.1 CUDA 12.4 wheels, while CPU uses CPU-only wheels. Check driver compatibility and [NVIDIA setup instructions](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Typical steps after installing the toolkit:

```bash
nvidia-smi
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

`config/config.gpu.yaml` requests `cuda` inference and `auto` decoding. Inference `cpu` = CPU, `cuda` = explicit CUDA (fails clearly if unavailable), `auto` = choose CUDA if available. Decoder setting is independent: `cpu`, `cuda`, `auto`. FFmpeg checks advertised CUDA acceleration, tries it and falls back to CPU if unavailable or first frame fails. Decoding still returns host BGR frames (not zero-copy); GPU mode is not DeepStream. Set `pipeline.decoder: cpu` to explicitly disable hardware decoding. Verify actual GPU decoding via NVIDIA tools, e.g. `nvidia-smi dmon`, and actual stream logs; FFmpeg advertising CUDA does not establish hardware use. No GPU execution was tested here.

## 8. Local Python development

Use Conda or an existing Python 3.11 environment:

```bash
conda create -n camera-monitor python=3.11 -y
conda activate camera-monitor
pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-dev.txt
python -m scripts.prepare_model
docker compose up -d kafka-init mediamtx publisher1 publisher2
RTSP_HOST=localhost KAFKA_BOOTSTRAP=localhost:29092 python -m src.main --config config/config.cpu.yaml
```

For four local readers, start `publisher3 publisher4` too and use `config/config.yaml`. Never run two pipeline processes on the same cameras simultaneously for a clean benchmark. For local GPU replace the PyTorch wheel index with `https://download.pytorch.org/whl/cu124` and use the GPU config. All scripts importing `src` are invoked with `python -m` from project root, not as file paths.

## 9. Configuration and live modifications

Edit `config/config.yaml` (four), `config/config.cpu.yaml` (two) or `config/config.gpu.yaml` (four GPU). Changes require pipeline restart, not source changes. `enabled`, `url`, `confidence_threshold` (0..1, inclusive), `frame_interval` (every N decoded frames), `id` per camera. `inference.model`, `model_name`, `model_version`, `target_classes`, `device`, `image_size`, `batch_size`, `batch_timeout_ms` control model. If changing model, also change the metadata name/version and ensure target classes exist. Set `pipeline.queue_size`, `decoder`, `read_timeout_seconds`, `reconnect_interval_seconds`, `status_interval_seconds`; adjust `storage.directory`, `retention_days`, `metrics.interval_seconds`, `log_level`. The supplied broker topics are fixed by initialization (`detections` and `camera-status`); if you change topic names for a different deployment, create those topics with retention and update the consumer. Model is loaded only once. The confidence filter is applied per camera after batch prediction using the lowest threshold of the batch. Frame interval changes reduce inference load, not original decode load.

```bash
# restart with selected YAML (environment used by Compose command)
CONFIG_FILE=config/config.cpu.yaml docker compose up -d --force-recreate pipeline
```

## 10. Kafka topics and message schema

Kafka KRaft broker (`kafka:9092` internally, `localhost:29092` from host). Four partitions per topic, camera ID as key, preserving order within each camera/topic partition (not global order across topics). Idempotent producer, asynchronous delivery callback and bounded retry/buffering; broker failures reported, not silently counted as success. A prolonged outage can lose messages; no durable outbox. Detection schema (illustrative, not captured output):

```json
{
  "camera_id": "camera_001",
  "timestamp": "2026-12-01T10:30:05.120Z",
  "frame_id": 18452,
  "model": {"name":"vehicle_person_detector","version":"yolov8n-coco"},
  "results": [{"object_id":"track_17","class":"car","confidence":0.94,"bounding_box":{"x":420,"y":250,"width":220,"height":150}}],
  "frame_ref":"frames/camera_001/2026-12-01/18452.jpg",
  "processing_status":{"status":"success","processing_time_ms":42}
}
```

Timestamp is UTC ingress time (not sensor time). `frame_id` integer starts at wall-clock nanoseconds and increments for each decoded frame, including sampled-out frames. Unique within camera/run, highly unlikely collisions between restarts; not a persistent sequence across restarts. ID scope is `(camera_id, object_id, process run)`; reconnect clears association but retains counter. Bounding box uses pixel x/y (top-left), width/height in original decoded frame. No detections → `results: []`, `frame_ref: null`. Failure status may be `inference_error`, `storage_error` or `processing_error`; a storage error may include detections but no JPEG reference. Processing time measures batch inference start through this frame's tracking/storage, excluding queue wait and Kafka ACK. No images or base64 in Kafka.

Health example (illustrative):

```json
{"camera_id":"camera_001","timestamp":"2026-12-01T10:30:05.120Z","status":"offline","reason":"RTSP connection/read failure"}
```

`offline`: starting, failed or stopped. `online`: receiving frames. `degraded`: queue overflow recently (within 2 seconds); returns online when healthy. Offline retry emits status at configured heartbeat interval (subject to timeouts); online heartbeat occurs while frames flow. Failure of one reader does not block others. Queues drop oldest sampled frames when full; processing remains real-time-oriented but not hard real-time. Tracker resets on the first frame from a new connection. FFmpeg subprocesses are terminated on shutdown. Inspect:

```bash
docker compose exec pipeline python -m scripts.consume_messages --topic both
docker compose exec pipeline python -m scripts.consume_messages --topic detections --from-beginning --limit 5
# host environment with dependencies installed:
python -m scripts.consume_messages --bootstrap localhost:29092 --topic camera-status
```

## 11. Frame storage and retention

Only JPEGs of meaningful frames (one or more configured target detections at or above threshold) are saved to `outputs/frames/<camera>/<UTC date>/<frame_id>.jpg`. `frame_ref` is a logical `frames/...` relative path; resolve by stripping `frames/` and joining configured storage root. Files use atomic rename. No raw video archive. Periodic cleanup on startup and hourly removes files with modification time older than configured days (30 default). Kafka topics use 30 days retention (segment-based asynchronous deletion, not exact to the millisecond). Storage sizing depends on frame size and event rate. Cleanup manually:

```bash
docker compose exec pipeline python -m scripts.cleanup_frames
find outputs/frames -name '*.jpg' | head
```

For annotation, save a single consumer JSON line containing a meaningful frame to `outputs/message.json` and run `docker compose exec pipeline python -m scripts.visualize_frame outputs/message.json`; open `outputs/annotated.jpg` on host. No GUI required in container.

## 12. Automated tests

Default unit suite uses mocks/fixtures (no camera, model, Kafka, GPU or Internet needed after dependencies installed).

```bash
pytest -v
pytest -v --cov=src --cov-report=term-missing
# inside container:
docker compose run --rm --no-deps pipeline pytest -v --cov=src --cov-report=term-missing
```

Actual run results are in [test results](reports/test_results.txt). Unit tests are not evidence that Docker/RTSP/Kafka/YOLO integration works. Start the full system, then run real-service tests:

```bash
docker compose up -d --build
docker compose exec pipeline pytest -v -m integration
# only two live camera tests: skip four-reader case
docker compose exec pipeline pytest -v -m integration -k 'not test_live_rtsp[4]'
```

`test_live_rtsp` checks actual frames from two/four RTSP URLs; `test_real_model` runs actual two-image inference; `test_live_kafka_pipeline` consumes both real topics. In GPU container run `TEST_DEVICE=cuda` via `docker compose exec -e TEST_DEVICE=cuda pipeline pytest -v -m integration -k real_model`. For actual positive detection, empty result, disconnection/reconnection, broker interruption and configuration scenarios, see [live scenarios](docs/LIVE_SCENARIOS.md).

## 13. Benchmark: real ten-minute measurement

The benchmark starts the actual pipeline and records JSONL raw delivery, inference, stream, status and resource events plus summary JSON. Stop normal pipeline while leaving Kafka, MediaMTX and publishers running:

```bash
docker compose up -d --build
docker compose stop pipeline
docker compose run --rm --no-deps pipeline python -m scripts.benchmark --duration 600 --cameras 2 --output outputs/benchmarks/cpu-2
docker compose run --rm --no-deps pipeline python -m scripts.benchmark --duration 600 --cameras 4 --output outputs/benchmarks/cpu-4
python3 -m scripts.render_reports benchmark outputs/benchmarks/cpu-2/summary.json reports/performance_report.md
```

For local execution use `RTSP_HOST=localhost KAFKA_BOOTSTRAP=localhost:29092 python -m scripts.benchmark --duration 600 --cameras 2`. For GPU run the same `run` using both Compose files and `--config config/config.gpu.yaml`. Use new output directory per run. Benchmark includes startup/reconnect in observation window, excludes model loading and final flush from FPS denominator, records ACKs during drain. Duration may slightly exceed requested time to finish a batch. Processed FPS includes failed inference attempts; successful count separate. Latency is monotonic timestamp from completed decoded frame read to successful Kafka delivery callback, excludes sensor-to-ingress, includes queue/inference/storage/producer delay and polling. Median/P95 are for successful detection-topic deliveries only; failed messages counted separately. `summary.json` includes measured resolution/codec, device, model, batch, interval, per-camera FPS/drops, CPU/RAM, GPU utilization/memory if NVML available, peak and final active cameras. Host-level resource readings in containers may be host rather than cgroup values; process RSS and child RSS exclude other services. Runtime samples bounded; raw benchmark JSONL retains all recorded events. For exact long-run percentile beyond 100k observations recompute from raw JSONL. Compare batch sizes and intervals via separate runs with edited YAML and identical clips. Do not submit a zero-camera or incomplete run as capacity evidence.

## 14. Evaluate one model

Company evaluation videos are not attached. Put one or two in `data/evaluation/`, create real annotated positive and negative intervals after watching each. `data/annotations/example.json` is an example format, not a ground truth file. Use constant-FPS video; convert variable FPS if necessary (`ffmpeg -i input.mp4 -vf fps=25 -c:v libx264 -an data/evaluation/evaluation_01.mp4`). Annotation intervals are half-open `[start,end)` seconds, nonoverlapping, target class present throughout positives and absent throughout negatives; unannotated periods excluded. With dependencies installed:

```bash
python -m scripts.evaluate_model --video data/evaluation/evaluation_01.mp4 --annotations data/annotations/evaluation_01.json --consecutive 3 --output outputs/evaluation/run1
python -m scripts.render_reports evaluation outputs/evaluation/run1/evaluation.json reports/model_evaluation.md
```

Or inside running Compose container with `docker compose run --rm --no-deps pipeline python -m scripts.evaluate_model --video data/evaluation/evaluation_01.mp4 --annotations data/annotations/evaluation_01.json --output outputs/evaluation/run1` (stop the regular pipeline to avoid concurrent load). The script runs YOLO once per video frame, caches max target confidence, compares thresholds .30,.40,.50,.60,.70 for single-frame and consecutive-frame confirmation. False alarm = rising edge of a confirmed alert within an annotated negative interval, divided by negative hours. Delay = video timestamp of first confirmed hit minus interval start; missed intervals excluded from mean delay, counted separately. No samples = uncovered, not true negatives. Interval-level presence labels cannot validate box localization or per-object correctness. No results are fabricated. Recommended threshold prioritizes detected-interval coverage, then fewer false alarms, shorter delay, higher threshold. Inspect errors and add visual hypotheses before submission; consecutive confirmation is offline-only, not applied live. For a second clip repeat with its own annotations and output; summarize combined counts, negative durations and delay distribution before making a joint recommendation. Keep final model report to one page.

## 15. Scaling to 40 cameras and technical decisions

See [scaling note](reports/scaling_to_40_cameras.md): estimate decoded FPS separately from sampled inference FPS, measure GPU hardware decoding and throughput on representative 4MP H.264/H.265 streams; no unmeasured GPU count. Python/YOLO selected for simplicity and portability, FFmpeg for direct RTSP and decode options, MediaMTX for simulation, Kafka for downstream consumers, local storage because assignment allows it. On production NVIDIA hardware DeepStream or TensorRT can reduce memory copies and improve batching, but no comparative speed claim is made. The greedy IoU tracker is a deliberate simplicity trade-off. ByteTrack/BoT-SORT can be substituted for stronger association.

## 16. Logging, troubleshooting and limitations

Logs go to stdout; Docker captures them. `LOG_LEVEL=DEBUG` if needed. No per-frame INFO spam. To preserve logs: `docker compose logs --no-color pipeline > outputs/logs/pipeline.log`.

| Symptom | Action |
|---|---|
| Camera offline | `docker compose logs publisher1 mediamtx`; check sample file, stream path, FFplay; wait for retry. |
| Model download fails | Download official weights on network-enabled machine, copy to models/yolov8n.pt. |
| Kafka errors | `docker compose logs kafka kafka-init`; confirm listeners and topics. |
| CPU overloaded | use two streams, increase frame_interval, reduce image_size (e.g. 416), adjust batch; measure quality impact. |
| GPU unavailable | use CPU Compose; explicit CUDA fails without GPU, decoder can fall back. |
| No saved images | synthetic videos may contain no real targets; use real licensed video and inspect thresholds. |
| Permission denied | check ownership of mounted directories. |
| Old data | consumer defaults to latest; `--from-beginning` includes earlier runs. |

See [limitations](reports/limitations.md), [submission checklist](docs/SUBMISSION_CHECKLIST.md), [demo guide](docs/DEMO_GUIDE.md), [Git workflow](docs/GIT_WORKFLOW.md). Future work: benchmark-driven DeepStream/TensorRT migration, ByteTrack, durable Kafka outbox, security, Prometheus, ROI/line crossing, object storage. MinIO, Prometheus and ROI/line counting are not implemented.

## 17. References and licenses

- Ultralytics YOLOv8 model/library: https://docs.ultralytics.com/models/yolov8/ and https://docs.ultralytics.com/modes/predict/ (AGPL-3.0 or commercial license; review obligations before redistribution/deployment).
- PyTorch install versions: https://pytorch.org/get-started/previous-versions/ ; BSD-style license.
- FFmpeg: https://ffmpeg.org/documentation.html (LGPL/GPL depending on build and codecs).
- MediaMTX: https://github.com/bluenviron/mediamtx (MIT); Kafka: https://kafka.apache.org/39/getting-started/quickstart/ (Apache 2.0); Python client: https://github.com/confluentinc/confluent-kafka-python (Apache 2.0).
- OpenCV (Apache 2.0), NumPy (BSD), psutil (BSD), PyYAML (MIT), pytest (MIT), NVIDIA NVML Python bindings (see package license).
- Sample source attribution: `data/videos/ASSET_LICENSES.md`. No external footage or model weights bundled. The assignment itself was used as requirements, not included in archive.

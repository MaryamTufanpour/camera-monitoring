# AI Camera Monitoring

I built this as a small, CPU-first proof of concept for an AI Engineer practical assignment. It reads two or four independent RTSP streams and batches frames for one pretrained YOLOv8n model. Each camera has its own tracker for people and cars. The pipeline saves JPEGs when it finds a target and sends metadata to Kafka.

On CPU, all 56 unit tests passed with 75% source coverage. I also generated and decoded four synthetic H.264 clips. The performance report records a short two-camera CPU run. The ten-minute benchmark, live integration tests, GPU checks, and evaluation on company footage are still pending. [Performance report](reports/performance_report.md) · [Submission checklist](docs/SUBMISSION_CHECKLIST.md)

## 1. Objective and assignment requirements

Each camera has its own settings and reconnects automatically. Every processed frame produces one JSON message on `detections`. If the frame has a target detection, the pipeline also saves a JPEG. Camera health updates go to `camera-status`. The default retention for Kafka messages and saved frames is 30 days.

The assignment recommends NVIDIA DeepStream and GPU decoding. I used Python and FFmpeg so I could develop and test on my laptop's CPU. The repo also includes a GPU setup and guides for the demo and benchmark.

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

The app runs on Python 3.11, with FFmpeg and FFprobe for video, OpenCV for images, and Ultralytics YOLO on PyTorch. MediaMTX serves RTSP, and `confluent-kafka` publishes to a Kafka broker in KRaft mode. YAML holds the configuration, pytest runs the tests, and psutil and optional NVML collect resource metrics. [Architecture diagrams](reports/architecture.md)

## 3. Directory layout and modules

```text
ai-camera-monitoring/
├── config/       # four-camera, two-camera CPU, GPU and RTSP configuration
├── src/          # camera processing pipeline
│   ├── main.py, config.py
│   ├── camera.py, detector.py, tracker.py, pipeline.py
│   ├── messages.py, kafka_producer.py, frame_storage.py, metrics.py
├── scripts/      # sample preparation, evaluation, benchmark, consumer, live checks
├── tests/        # unit tests + opt-in real-service integration tests
├── data/         # videos, evaluation clips and annotations
├── models/       # weights downloaded on first use / supplied by user
├── outputs/      # frames, logs, benchmarks, evaluation
├── reports/      # architecture, performance report, and test results
├── docs/         # demo, code walkthrough, Git, submission checklist
├── Dockerfile, Dockerfile.gpu, Dockerfile.publisher
├── docker-compose.yml, docker-compose.gpu.yml
├── requirements.txt, requirements-dev.txt, pytest.ini
└── README.md
```

`main.py` loads the config and model, starts the pipeline, and handles shutdown signals. Each reader in `camera.py` probes its stream with FFprobe, decodes with FFmpeg, and samples frames into a bounded queue.

`pipeline.py` batches frames in round-robin order, and `detector.py` maps predictions to the original frame coordinates. The pipeline filters results per camera, uses `tracker.py` to match overlapping boxes of the same class, then saves images with detections and publishes metadata.

`messages.py` builds the Kafka messages, and `kafka_producer.py` handles asynchronous delivery callbacks. `frame_storage.py` writes JPEGs atomically and removes expired files. `metrics.py` records counters, delivery latency, and resource usage. [Code walkthrough](docs/CODE_WALKTHROUGH.md)

## 4. Prerequisites and Ubuntu setup

Use Ubuntu 22.04 or 24.04 on x86-64 with Docker Engine, Compose v2, and FFmpeg. Leave disk space for container images, weights, and frames. On a laptop with Intel Iris Xe graphics, I'd start with two streams and allow 8–16 GB of RAM for Docker and inference.

Follow Docker's Ubuntu setup instructions. You can run Docker with `sudo docker` or configure access through the `docker` group, which grants root-equivalent permissions. [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

```bash
sudo apt update
sudo apt install -y ffmpeg git unzip python3-venv
unzip ai-camera-monitoring.zip
cd ai-camera-monitoring
docker version
docker compose version
mkdir -p data/videos models outputs/frames outputs/benchmarks outputs/evaluation
```

Use Python 3.11 for local development to match the container. The first run needs internet access to build images and download weights. Later runs can use cached images and `models/yolov8n.pt` offline. If the download fails, save the official Ultralytics YOLOv8n weights at that path.

## 5. Prepare sample videos

Compose fills in missing `camera_001.mp4` through `camera_004.mp4` files in `data/videos/` with repeatable 640×360 H.264 clips at 15 FPS. Use them to check RTSP and empty results. For a detection demo, use footage with people or cars. The demo download uses two licensed Wikimedia videos, one for cameras 1 and 3 and the other for cameras 2 and 4.

```bash
python3 scripts/download_sample_videos.py --demo-set
# or supply a licensed direct video URL and attribution
python3 scripts/download_sample_videos.py --url 'YOUR_DIRECT_VIDEO_URL' --camera camera_001 --license 'Author, license, source page'
# Offline fallback, only fills missing clips
python3 scripts/generate_test_videos.py --missing-only
```

DNS restrictions kept me from testing the download. You can also download the source videos manually and convert them with `ffmpeg -i input.webm -an -c:v libx264 -pix_fmt yuv420p data/videos/camera_001.mp4`. [Pedestrian clip](https://commons.wikimedia.org/wiki/File:People_waiting_to_cross_the_street.webm) · [Street traffic clip](https://commons.wikimedia.org/wiki/File:Street_traffic.webm)

Use clips you have permission to use and name them `camera_001.mp4` through `camera_004.mp4`. Keep the source attribution, license, and a note about any changes with each clip. [Asset licenses](data/videos/ASSET_LICENSES.md)

FFmpeg loops each clip in real time with `-re -stream_loop -1` and publishes H.264 to a separate RTSP path. MediaMTX serves RTSP over TCP on port 8554 from `config/mediamtx.yml`. With Compose running, use `rtsp://localhost:8554/camera_001` on the host or `rtsp://mediamtx:8554/camera_001` in a container.

```bash
ffplay -rtsp_transport tcp rtsp://localhost:8554/camera_001
```

Docker restarts a failed publisher. Restart the publisher after replacing a clip. You can configure an external H.265 stream, which still needs a live test. For 4MP experiments, use representative, authorized clips.

## 6. Run on CPU with Docker (recommended)

The default CPU setup starts all four cameras.

```bash
docker compose up --build
```

For two cameras, select the CPU config and start the `pipeline` service. Compose brings up `publisher1` and `publisher2` as dependencies.

```bash
docker compose down
CONFIG_FILE=config/config.cpu.yaml docker compose up --build pipeline
```

`prepare` generates missing clips, and `kafka-init` creates topics once Kafka is healthy. Camera readers retry until their streams are ready. At startup, the pipeline fetches missing YOLOv8n weights and saves them in the mounted `models/` directory. You can also prepare them ahead of time.

```bash
docker compose build pipeline
docker compose run --rm --no-deps pipeline python -m scripts.prepare_model
```

Add `-d` to start in the background. You can follow the pipeline logs, check the services, or stop the stack with Compose.

```bash
docker compose logs -f pipeline
docker compose ps
docker compose down
```

Generated files go under `outputs/`, and Kafka data persists in the `kafka-data` volume. If containers leave root-owned files in the mounted directories, you can fix ownership with `sudo chown -R "$USER":"$(id -gn)" data models outputs`. Adding `-v` to `docker compose down` deletes the volumes, including Kafka data.

The RTSP and Kafka host ports bind to localhost. Both services use unauthenticated, unencrypted connections, so keep this setup local.

## 7. GPU and auto mode

GPU inference needs a compatible NVIDIA driver, the NVIDIA Container Toolkit, and CUDA-enabled PyTorch. The GPU Dockerfile uses PyTorch 2.5.1 with CUDA 12.4 wheels. The CPU Dockerfile uses CPU-only wheels. [NVIDIA Container Toolkit installation guide](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)

```bash
nvidia-smi
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

`config/config.gpu.yaml` requests `cuda` inference and `auto` decoding. Set `inference.device` to `cpu` for CPU inference, `cuda` to require CUDA, or `auto` to use CUDA if available. An explicit `cuda` request fails at startup if CUDA is unavailable.

For `pipeline.decoder`, use `cpu` for software decoding or choose `cuda` or `auto` to try hardware decoding. The reader falls back to CPU if FFmpeg lacks CUDA support or fails before the first frame. Decoded BGR frames go back to host memory. Check the stream logs and `nvidia-smi dmon` to confirm GPU decoding.

## 8. Local Python development

Use an existing Python 3.11 environment or create one with Conda.

```bash
conda create -n camera-monitor python=3.11 -y
conda activate camera-monitor
pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-dev.txt
python -m scripts.prepare_model
docker compose up -d kafka-init mediamtx publisher1 publisher2
RTSP_HOST=localhost KAFKA_BOOTSTRAP=localhost:29092 python -m src.main --config config/config.cpu.yaml
```

To use four cameras, start `publisher3` and `publisher4` as well and select `config/config.yaml`. For a local GPU run, install PyTorch from the CUDA 12.4 wheel index at `https://download.pytorch.org/whl/cu124` and use `config/config.gpu.yaml`. Run scripts that import `src` with `python -m` from the project root.

## 9. Configuration and live modifications

Use `config/config.yaml` for four cameras, `config/config.cpu.yaml` for two, or `config/config.gpu.yaml` for four with GPU inference. Restart the pipeline after editing its config.

- Set `id`, `enabled`, `url`, `confidence_threshold`, and `frame_interval` for each camera. The confidence threshold can range from 0 to 1, inclusive. The frame interval samples every Nth decoded frame.
- Under `inference`, set `model`, `model_name`, `model_version`, `target_classes`, `device`, `image_size`, `batch_size`, and `batch_timeout_ms`. If you change the weights, update the model name and version and check that the model supports the target classes.
- Under `pipeline`, set `queue_size`, `decoder`, `read_timeout_seconds`, `reconnect_interval_seconds`, and `status_interval_seconds`. For storage and logging, adjust `storage.directory`, `storage.retention_days`, `metrics.interval_seconds`, and `log_level`.

Compose creates `detections` and `camera-status`. If you change the topic names, create the replacement topics with retention and update the consumer.

The model loads once at startup. It runs each batch with the lowest confidence threshold in that batch, then the pipeline filters the results using each camera's own threshold. Sampling happens after decoding, so increasing `frame_interval` reduces the inference load.

```bash
# restart with selected YAML (environment used by Compose command)
CONFIG_FILE=config/config.cpu.yaml docker compose up -d --force-recreate pipeline
```

## 10. Kafka topics and message schema

Connect to the Kafka KRaft broker at `kafka:9092` from a container or `localhost:29092` from the host. Each topic has four partitions. Using the camera ID as the key keeps messages in order for each camera within a topic.

The producer uses idempotence, asynchronous delivery callbacks, and bounded buffering and retries. Broker errors count as failed deliveries. Messages buffered in memory can be lost during a prolonged outage.

**Example detection message**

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

The reader assigns a UTC timestamp on frame ingress. The integer `frame_id` starts at the wall clock in nanoseconds and increments for each decoded frame, even when sampling skips it. IDs are unique per camera and run, with collisions across restarts unlikely.

Track IDs belong to one camera and process run. The tracker resets on the first frame after a reconnect and uses the next available ID for new tracks. Bounding box coordinates and dimensions are in original frame pixels, with `x` and `y` at the top-left corner.

Frames with no detections have `results: []` and `frame_ref: null`. Failure states are `inference_error`, `storage_error`, and `processing_error`. A storage error can still include detections with a null reference. Processing time runs from the start of batch inference through tracking and storage for the frame, before publishing. Image data stays on disk.

**Example camera status message**

```json
{"camera_id":"camera_001","timestamp":"2026-12-01T10:30:05.120Z","status":"offline","reason":"RTSP connection/read failure"}
```

- `offline` means the camera is starting, retrying after a failure, or stopped.
- `online` means the reader is receiving frames.
- `degraded` means the queue overflowed in the last two seconds. The camera returns to `online` as it recovers.

Readers send status updates at the configured interval during decoding and offline retries, subject to read and reconnect timeouts. Each reader runs independently, drops the oldest sampled frame when its queue fills, and stops FFmpeg at shutdown.

The consumer can watch both topics or read a limited set of earlier messages.

```bash
docker compose exec pipeline python -m scripts.consume_messages --topic both
docker compose exec pipeline python -m scripts.consume_messages --topic detections --from-beginning --limit 5
# host environment with dependencies installed:
python -m scripts.consume_messages --bootstrap localhost:29092 --topic camera-status
```

## 11. Frame storage and retention

The pipeline saves a JPEG when a frame has a target detection that meets the camera's threshold. The default path is `outputs/frames/<camera>/<UTC date>/<frame_id>.jpg`. Strip `frames/` from `frame_ref` and join the rest to the configured storage directory to find the image. Each write uses an atomic rename.

At startup and hourly, cleanup removes JPEGs whose modification time is older than the retention period, which defaults to 30 days. Kafka also retains messages for 30 days and deletes expired segments asynchronously. Disk usage depends on frame size and detection frequency.

You can run cleanup manually and list a few saved JPEGs.

```bash
docker compose exec pipeline python -m scripts.cleanup_frames
find outputs/frames -name '*.jpg' | head
```

To see detections on a saved frame, copy one line from the consumer with a frame reference into `outputs/message.json`. Run `docker compose exec pipeline python -m scripts.visualize_frame outputs/message.json` and open `outputs/annotated.jpg` on the host.

## 12. Automated tests

Once dependencies are installed, the default test suite runs offline on CPU with fixtures and mocks for cameras, the model, and Kafka.

```bash
pytest -v
pytest -v --cov=src --cov-report=term-missing
# inside container:
docker compose run --rm --no-deps pipeline pytest -v --cov=src --cov-report=term-missing
```

I saved the CPU test run and coverage report with the project. [Test results](reports/test_results.txt)

Start the full Compose stack to run the RTSP, Kafka, and YOLO integration tests.

```bash
docker compose up -d --build
docker compose exec pipeline pytest -v -m integration
# only two live camera tests: skip four-reader case
docker compose exec pipeline pytest -v -m integration -k 'not test_live_rtsp[4]'
```

`test_live_rtsp` reads frames from two or four configured streams. `test_real_model` runs inference on two images, and `test_live_kafka_pipeline` reads both Kafka topics. To test inference in the GPU container, run `docker compose exec -e TEST_DEVICE=cuda pipeline pytest -v -m integration -k real_model`.

The live scenario guide covers positive and empty results, camera reconnects, broker interruptions, and configuration changes. [Live scenarios](docs/LIVE_SCENARIOS.md)

## 13. Ten-minute benchmark

The benchmark records delivery, inference, stream, camera status, and resource events in `raw.jsonl` and writes `summary.json`. Stop the regular pipeline and leave Kafka, MediaMTX, and the publishers running.

```bash
docker compose up -d --build
docker compose stop pipeline
docker compose run --rm --no-deps pipeline python -m scripts.benchmark --duration 600 --cameras 2 --output outputs/benchmarks/cpu-2
docker compose run --rm --no-deps pipeline python -m scripts.benchmark --duration 600 --cameras 4 --output outputs/benchmarks/cpu-4
python3 -m scripts.render_reports benchmark outputs/benchmarks/cpu-2/summary.json reports/performance_report.md
```

Use a fresh output directory for each run. For a local run, use `RTSP_HOST=localhost KAFKA_BOOTSTRAP=localhost:29092 python -m scripts.benchmark --duration 600 --cameras 2`. For GPU, use both Compose files and pass `--config config/config.gpu.yaml`.

Timing starts after model load and includes camera startup and reconnects. FPS uses the elapsed time before shutdown and the final Kafka flush. The last batch can take a little longer than the requested run, and acknowledgments during the flush still count. Processed FPS includes failed inference attempts, and successful frames have their own count.

Latency measures the time from a completed frame read to a successful Kafka delivery callback using a monotonic clock. It includes queueing, inference, storage, producer delay, and polling. Median and P95 summarize successful detection messages. Failure counts are reported separately.

`summary.json` records the stream resolution and codec, device, model, batch size, frame interval, per-camera FPS and drops, CPU and RAM usage, and peak and final active camera counts. It includes GPU utilization and memory when NVML is available. System readings from inside a container can reflect the host. Process and child RSS cover the pipeline and its subprocesses.

The pipeline keeps a bounded set of samples in memory. For exact percentiles past 100,000 samples, recompute them from all events in `raw.jsonl`. To compare batch sizes or frame intervals, edit the YAML and run with the same clips. Use completed runs with active cameras to evaluate capacity.

## 14. Evaluate one model

Place one or two company clips in `data/evaluation/` and mark the positive and negative intervals after watching each clip. See `data/annotations/example.json` for the format. Use a constant frame rate. To convert a clip, run `ffmpeg -i input.mp4 -vf fps=25 -c:v libx264 -an data/evaluation/evaluation_01.mp4`.

Use nonoverlapping `[start,end)` intervals in seconds. The target class should be present throughout positive intervals and absent throughout negative ones. The evaluation uses only annotated intervals.

```bash
python -m scripts.evaluate_model --video data/evaluation/evaluation_01.mp4 --annotations data/annotations/evaluation_01.json --consecutive 3 --output outputs/evaluation/run1
python -m scripts.render_reports evaluation outputs/evaluation/run1/evaluation.json reports/model_evaluation.md
```

To run the evaluation in Docker, stop the regular pipeline to avoid competing for resources and run `docker compose run --rm --no-deps pipeline python -m scripts.evaluate_model --video data/evaluation/evaluation_01.mp4 --annotations data/annotations/evaluation_01.json --output outputs/evaluation/run1`.

The script saves the highest target confidence from one YOLO pass per frame. It tests thresholds of 0.30, 0.40, 0.50, 0.60, and 0.70 with both single-frame and consecutive-frame confirmation in the offline evaluation.

A false alarm is a new confirmed alert in a negative interval. The rate divides the count by the total hours of negative intervals with samples. Detection delay measures from the start of a positive interval to its first confirmed hit. The mean uses detected intervals, with misses counted separately. Intervals without samples are marked uncovered. The labels measure class presence over time. Box and per-object accuracy would need more detailed annotations.

The script recommends the threshold with the highest detection rate, then prefers fewer false alarms per hour, shorter mean delay, and a higher threshold. Use the saved examples to explain likely errors. For a second clip, use its own annotations and output directory, then combine counts, negative durations, and delays before choosing a shared threshold. Keep the final model report to one page.

## 15. Scaling to 40 cameras and technical decisions

For 40 cameras, I'd measure hardware decoding throughput and sampled inference FPS separately on representative 4MP H.264 and H.265 streams. Those numbers would help estimate GPU requirements. I'd also test whether DeepStream or TensorRT could reduce memory copies and improve batching on NVIDIA hardware.

I chose Python and YOLO for portability, FFmpeg for direct RTSP and decoder options, and MediaMTX to simulate cameras. Kafka lets downstream consumers use the metadata independently, and local JPEG storage meets the assignment requirements.

I wrote a small class-aware IoU tracker to keep dependencies down. It can lose tracks when objects are occluded or move quickly. I'd consider ByteTrack or BoT-SORT if the footage calls for stronger tracking.

## 16. Logging, troubleshooting and limitations

The pipeline logs status and metrics to stdout at `INFO`, and Docker captures the output. Set `LOG_LEVEL=DEBUG` for more detail. To save a copy, run `docker compose logs --no-color pipeline > outputs/logs/pipeline.log`.

| Symptom | Action |
|---|---|
| Camera offline | Check `docker compose logs publisher1 mediamtx`. Verify the clip and stream path, then try FFplay while the reader retries. |
| Model download fails | Download the official weights on a machine with internet access and copy them to `models/yolov8n.pt`. |
| Kafka errors | Check `docker compose logs kafka kafka-init` and confirm the listeners and topics. |
| High CPU usage | Try two streams, a higher `frame_interval`, a smaller `image_size` such as 416, or a different batch size. Check how the change affects detection quality. |
| GPU unavailable | Use CPU Compose. Explicit CUDA inference requires a compatible GPU, and the decoder can fall back to CPU. |
| No saved images | Try a licensed clip with people or cars and check the camera's confidence threshold. |
| Permission denied | Check the ownership of the mounted directories. |
| Earlier messages missing | The consumer reads new messages by default. Use `--from-beginning` to read earlier runs. |

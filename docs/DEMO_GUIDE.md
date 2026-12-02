# Three-minute demo guide (record after verification)

No demo video was recorded here. Prepare authorized real sample videos, complete integration tests, record real 600-second benchmark and model evaluation before recording. Use two cameras if necessary, explicitly explain CPU fallback. Start background services and warm the model before recording; show actual output rather than waiting on builds. Screen recorder: Ubuntu built-in recording or OBS; record at most 3 minutes, no credentials or private footage.

| Time | Show / narrate |
|---|---|
| 0:00–0:25 | Architecture diagram: four separate FFmpeg loops → MediaMTX → batch YOLO → per-camera tracker → Kafka + JPEG. Explain CPU default, optional CUDA. |
| 0:25–0:45 | `docker compose ps`, show `docker compose up --build` command and existing running pipeline. Show source file names and `ffplay -rtsp_transport tcp rtsp://localhost:8554/camera_001`. |
| 0:45–1:15 | Consume actual detection metadata and show JPEG with bounding box/tracking ID using visualization script. Explain null reference for empty results. |
| 1:15–1:45 | Show camera-status topic, stop publisher1; highlight other stream messages while camera_001 reports offline. |
| 1:45–2:05 | Restart publisher1, show renewed online heartbeat and detections. If reconnect takes longer, use a clearly disclosed edited recording of actual elapsed time. |
| 2:05–2:35 | Show actual performance report and model evaluation, mention hardware, resolution, per-camera FPS, median/P95, threshold and false-alarm tradeoff. Never present unmeasured numbers. |
| 2:35–3:00 | Show YAML thresholds, frame interval, enable/disable, device options; mention limitations and scaling plan. |

Useful commands (open terminals in project root):

```bash
docker compose ps
docker compose logs --tail 15 pipeline
docker compose exec pipeline python -m scripts.consume_messages --topic detections
docker compose exec pipeline python -m scripts.consume_messages --topic camera-status
docker compose stop publisher1
docker compose start publisher1
find outputs/frames -name '*.jpg' | head
```

To show an annotated still, copy one actual JSON line containing `frame_ref` into `outputs/message.json`, then:

```bash
docker compose exec pipeline python -m scripts.visualize_frame outputs/message.json
xdg-open outputs/annotated.jpg
cat outputs/benchmarks/cpu-2/summary.json
```

Use the actual recorded benchmark directory, not the example if it does not exist. Capture `docker compose logs --no-color pipeline > outputs/logs/pipeline.log` for evidence. Do not include an invented successful run. Submit only what you can explain/change in the live 75-minute code review.

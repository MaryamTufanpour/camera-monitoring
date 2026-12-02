# Real integration scenarios

These commands must be run on your Ubuntu machine after Docker and weights are available. They are **not executed in the delivery environment**. The first run may need Internet. Use two cameras for a laptop smoke test or four for the assignment. `scripts/check_live.py` subscribes to *new* Kafka records, validates keys/schema and saved JPEG references and exits nonzero if expected streams/states are not observed before timeout. Health and detection topics do not have a common ordering; an in-flight detection can arrive after an offline status. Do not infer cross-topic order.

## Automated live flow, 4 streams

```bash
docker compose up -d --build
docker compose exec -T pipeline pytest -v -m integration
# optional automated four-camera reconnect check:
sh scripts/run_live_scenarios.sh
```

The automated script checks four active cameras, stops publisher1, verifies a new offline heartbeat plus continuing messages from 2–4, restarts publisher1, and verifies all four again. It restores publisher1 on failure. `check_live.py` consumes real Kafka records, not mocks. If CPU is too slow, run the two-camera variant using `CONFIG_FILE=config/config.cpu.yaml docker compose up -d pipeline`, and manually check `--expect camera_001 camera_002`.

## Positive and negative cases

Use real licensed or company-authorized footage for the positive case. Replace selected clips before restarting publishers. For a known no-target input, put a synthetic pattern in a camera's video slot; check visually that there are no real target objects. YOLO could produce false positives, so a no-target test may fail due to a real false alarm, not a bug in the schema. `--positive` requires at least one result with a valid frame reference; `--negative` requires at least one empty result and null frame reference.

```bash
docker compose exec -T pipeline python -m scripts.check_live --expect camera_001 camera_002 --positive --timeout 90
docker compose exec -T pipeline python -m scripts.check_live --expect camera_001 camera_002 --negative --timeout 90
```

## Config changes, frame sampling, disabled cameras

1. Save original YAML. Change camera_001 `confidence_threshold` to 0.99; recreate pipeline and compare results on the same footage. Reset threshold; change `frame_interval` from 5 to 10 and compare decoded/skipped/processed counts over the same duration (input frames vary). Unit tests cover exact threshold/interval behavior.
2. Set camera_002 `enabled: false` (keep at least two active for other checks); recreate pipeline. Inspect new messages using the consumer (not historical records); the disabled camera should produce no new metadata/status. Re-enable afterwards. Use config file matching the profile and `docker compose up -d --force-recreate pipeline` (set CONFIG_FILE if not default).
3. For invalid source change one camera URL to a nonexistent RTSP path; confirm its offline heartbeat and others keep processing. Restore and recreate. These are configuration changes, not source edits.

## Kafka interruption and recovery

```bash
docker compose stop kafka
sleep 25
docker compose logs --tail 80 pipeline
docker compose start kafka
# wait for broker health and verify new records
docker compose exec -T pipeline python -m scripts.check_live --expect camera_001 camera_002 --timeout 90
```

Expect logged delivery/queue failures and continued inference; extended outages may lose metadata. No durable spool. Confirm `detection_failed` or `kafka_failed` in metrics. If broker restart does not recover, investigate logs; do not mark as passed. Restore `kafka` before other tests.

## Retention and shutdown

Run `pytest -v tests/test_frame_storage.py` for deterministic expiry test. For a manual actual filesystem check, create a dummy JPEG in `outputs/frames/retention_test/2000-01-01/1.jpg` and set `touch -d '31 days ago'` on it. Run `docker compose exec pipeline python -m scripts.cleanup_frames`; verify removal and preserve newer JPEGs. Avoid production data. Stop via `docker compose stop pipeline`; inspect shutdown logs and `docker compose ps`. `docker compose down` stops all services; no `-v` unless you intend to delete Kafka metadata. Unit tests check reader-thread exit and producer flush; real resource release still needs verification.

## GPU and performance

GPU test: use both Compose files and `docker compose -f docker-compose.yml -f docker-compose.gpu.yml exec -e TEST_DEVICE=cuda pipeline pytest -v -m integration -k real_model`. Check `nvidia-smi` and actual decoder mode logs, then run real benchmark for 600 seconds with each profile as in README. Save raw JSONL and summary; check `peak_active_cameras`, nonzero processed FPS, delivery counts, errors, duration completion, stream properties and GPU metrics. Do not submit a run with no successful deliveries as throughput evidence.

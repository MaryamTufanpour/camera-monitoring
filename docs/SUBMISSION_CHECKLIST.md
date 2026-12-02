# Assignment requirement checklist

Status key: **Verified (unit/local)** = actual relevant isolated test or local validation, not live service; **Implemented, live unverified** = executable path provided, no real-service execution; **Pending external input** = cannot finish until hardware/assets are available; **Not implemented** = optional feature absent. A live test is not marked passed merely because a unit test passed.

| Original assignment requirement | Status | Implementation | Evidence / remaining verification |
|---|---|---|---|
| 4 RTSP streams (2 on weak hardware), MediaMTX+FFmpeg loop | Implemented, live unverified | compose, mediamtx.yml, simulation scripts, configs | 4 synthetic H.264 generated/decoded; run RTSP integration on Ubuntu |
| 4MP H.264/H.265 target | Implemented, live unverified for external input; publisher H.264 only | FFmpegReader, configurable URL | Target 4MP/H.265 benchmark pending |
| GPU hardware decoding | Implemented, live unverified | FFmpegReader, decoder config, GPU override | Capability check and CPU fallback; verify NVDEC on NVIDIA hardware |
| Batch streams, one pretrained detector | Verified (unit/local), actual weights/inference unverified | pipeline.py, detector.py | test_detector/test_pipeline; run real model test |
| CPU execution | Verified (unit/local), live unverified | CPU Dockerfile, config | unit tests without GPU; live CPU run pending |
| Stable object tracking | Verified (unit/local), real footage unverified | tracker.py | test_tracker; IoU limitations, no ByteTrack |
| JSON per processed frame, exact schema, `detections` | Verified (unit/local), live unverified | messages.py, kafka_producer.py, pipeline.py | test_messages/test_kafka_producer; real consumer pending |
| Meaningful JPEG / `frame_ref` null for nonmeaningful / no image on Kafka | Verified (unit/local), live unverified | frame_storage.py, pipeline.py | test_frame_storage/test_messages/test_pipeline |
| YAML enable/disable, confidence, interval | Verified (unit/local) | config.py/configs | test_config/test_pipeline/test_camera; restart documented |
| Failure isolation, automatic reconnect, online/offline/degraded topic | Verified (unit/local), live unverified | camera.py/pipeline.py | mocked reader tests; run live scenario script |
| 30-day metadata and image retention | Verified (unit/local) for image cleanup; broker unverified | frame_storage.py, kafka-init | cleanup test, broker config review, actual retention check pending |
| Continuous 10-minute FPS/median/P95/GPU/memory measurements | Pending external input | metrics.py, benchmark.py, report | calculation unit tests; real benchmark required |
| One-command Docker Compose | Implemented, live unverified | docker-compose.yml, Dockerfiles | YAML parsed, Docker absent; run `docker compose config` and build |
| Model evaluation on company clips, false alarms/h and time to first correct detection | Pending external input | evaluate_model.py, annotation example, report | metric unit tests; company clips/annotations needed |
| Recommended threshold and justification | Pending external input | evaluator recommend(), report | 0.5 only development default; select measured threshold |
| False-alarm strategy | Verified (unit/local) offline; not live | evaluate_model.py | consecutive-frame comparison tests; analyze real tradeoff |
| Error examples and hypotheses | Pending external input | evaluator annotated examples, model report | inspect actual examples and add conclusions |
| Git repository, commit history, branches/PR/merge knowledge | Local bundle verified; remote pending | project-history.bundle, GIT_WORKFLOW.md | actual packaging snapshot history; candidate creates private repo and real PRs |
| README, Mermaid diagrams, architecture/decision rationale | Implemented | README, architecture.md | check commands during actual run; DeepStream alternative justified |
| Measured report | Pending external input | performance_report.md/render_reports.py | template, actual JSON required |
| Model report ≤1 page | Pending external input | model_evaluation.md | populate from real evaluation, condense |
| 40-camera note ≤1 page | Conditional analysis provided; measured capacity pending | scaling_to_40_cameras.md | no GPU count invented; update with measured figures |
| Limitations list | Implemented | limitations.md | review honestly before interview |
| Demo video ≤3 min | Pending external input | DEMO_GUIDE.md | candidate records actual running system |
| Optional ROI / line counting | Not implemented | — | future work |
| Optional Prometheus | Not implemented | — | future work |
| Optional automatic config/message tests | Verified (unit/local) | tests/ | 56 passed, 75% source coverage (see test_results.txt) |
| Optional MinIO | Not implemented (local allowed) | frame_storage.py | no S3 ref falsely emitted |
| Understand and change code live | Candidate preparation required | CODE_WALKTHROUGH.md | rehearse changes and explain measured numbers |

## Before interview

1. Install Docker; validate Compose and prepare real video/model assets.
2. Start two-stream CPU profile, then four if capacity permits. Verify real RTSP, Kafka topics, positive/negative frames and outage/recovery.
3. Run actual tests, capture logs and 600-second benchmark. Record hardware/resolution/codec. GPU if accessible; otherwise disclose no NVIDIA GPU.
4. Receive/annotate company videos, evaluate and inspect errors. Complete one-page model report and scale note based on actual numbers.
5. Create private repo, commit real improvements, practice PR/merge and record three-minute demo. Verify the code and reports yourself.

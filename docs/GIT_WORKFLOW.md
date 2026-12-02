# Git and private repository workflow

The archive includes `project-history.bundle`, a local Git history snapshot created as part of packaging. It is not a fabricated record of earlier development or remote PRs. No GitHub repository or remote PR has been created. To inspect actual commits, from the extracted directory:

```bash
git bundle verify project-history.bundle   # run inside an initialized repo if required
# or clone into a separate directory from its parent:
cd ..
git clone ai-camera-monitoring/project-history.bundle ai-camera-monitoring-git
cd ai-camera-monitoring-git
git log --oneline --all --graph
```

If `git bundle verify` requires a repository, run `git init` in a temporary directory first or use `git bundle list-heads project-history.bundle`. The bundle does not include downloaded assets or logs, which are intentionally ignored. Alternatively use the extracted code and `git init -b main`, `git add .`, `git commit -m "Import implemented camera monitoring prototype"` (do not represent it as independent prior development).

Create a private empty repository on GitHub (New repository → Private → no README initialization for existing history); set your actual remote and push:

```bash
git remote -v
git remote remove origin  # only if cloned bundle created an origin
git remote add origin git@github.com:YOUR_USERNAME/ai-camera-monitoring.git
git push -u origin main
```

Use your real SSH key or authenticated HTTPS. Keep model weights, licensed clips unless permitted, secrets and output logs out of commits. Use feature branches for genuine further changes and record actual tests before opening PRs; do not backdate/fabricate PR history.

| Suggested branch | Related files | Suggested commit / PR summary (for actual changes only) |
|---|---|---|
| feature/rtsp-simulation | camera.py, mediamtx.yml, simulate_cameras.sh | `feat: add paced looping RTSP publishers` — real two/four stream check |
| feature/object-detection | detector.py, config | `feat: configure batched YOLO inference` — validate mapping/thresholds |
| feature/object-tracking | tracker.py, pipeline.py | `feat: keep independent camera tracking state` — association tests |
| feature/kafka-integration | kafka_producer.py, messages.py, compose | `feat: publish keyed detection and health metadata` — schema and delivery |
| feature/frame-storage | frame_storage.py | `feat: retain meaningful JPEGs with expiry` — atomic writes, cleanup |
| feature/fault-tolerance | camera.py, pipeline.py | `fix: isolate failed streams and reconnect` — fault scenario |
| feature/benchmarking | metrics.py, benchmark.py | `feat: record actual ingress-to-ack latency` — measured run |
| feature/model-evaluation | evaluate_model.py | `feat: evaluate threshold and alert episodes` — interval tests |
| feature/automated-tests | tests/ | `test: cover camera and Kafka failure scenarios` — exact pytest results |
| feature/documentation | README.md, docs, reports | `docs: record verified local measurements` — limits and evidence |

Example for a real threshold change after local verification:

```bash
git switch main
git pull --ff-only origin main
git switch -c feature/tune-camera-threshold
# edit active YAML and add actual measurement notes
pytest -v tests/test_config.py tests/test_pipeline.py
git add config reports
git commit -m "Tune camera threshold using annotated evaluation clip"
git push -u origin feature/tune-camera-threshold
```

Open PR on GitHub, describe motivation/changes/test command and actual result, link related issue if any, review diff, merge with merge commit (preserves branch history), then:

```bash
git switch main
git pull --ff-only origin main
git branch -d feature/tune-camera-threshold
```

For local merge practice without a remote: `git switch main`, `git merge --no-ff feature/tune-camera-threshold`. Only describe PRs actually opened. Show `git log --graph --oneline --all` in interview and explain your choices.

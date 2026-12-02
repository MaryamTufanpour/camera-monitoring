#!/bin/sh
# Requires a running default four-camera Compose system. Mutates publisher1 temporarily.
set -eu
# Bring the first camera publisher back up during cleanup.
restore() { docker compose start publisher1 >/dev/null 2>&1 || true; }
trap restore EXIT HUP INT TERM
all='camera_001 camera_002 camera_003 camera_004'
docker compose exec -T pipeline python -m scripts.check_live --expect $all --timeout 90
docker compose stop publisher1
docker compose exec -T pipeline python -m scripts.check_live --expect camera_002 camera_003 camera_004 --offline camera_001 --timeout 90
docker compose start publisher1
docker compose exec -T pipeline python -m scripts.check_live --expect $all --timeout 90
trap - EXIT HUP INT TERM
echo 'Live four-camera disconnect/reconnect scenario passed.'

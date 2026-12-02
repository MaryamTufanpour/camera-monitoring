#!/bin/sh
# One publisher per container; exec lets Docker terminate FFmpeg cleanly.
set -eu
camera=${1:?camera ID required}
video_dir=${VIDEO_DIR:-/videos}
host=${RTSP_HOST:-mediamtx}
input="$video_dir/$camera.mp4"
[ -s "$input" ] || { echo "Missing video: $input" >&2; exit 1; }
# Re-encode to predictable H.264 with 1-second keyframes; -re paces input.
exec ffmpeg -nostdin -hide_banner -loglevel warning -re -stream_loop -1 -i "$input" \
  -map 0:v:0 -an -c:v libx264 -threads 2 -preset ultrafast -tune zerolatency \
  -g 15 -pix_fmt yuv420p -f rtsp -rtsp_transport tcp "rtsp://$host:8554/$camera"

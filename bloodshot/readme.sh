#!/usr/bin/env bash
# Refresh the two tracked README assets only when a cut is ready to publish.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../docs/video
source_video=out/blood_storm-720p.mp4
ffmpeg -v error -y -i "$source_video" -an \
  -vf 'fps=10,scale=800:450:flags=lanczos,hqdn3d=1:1:3:3' \
  -c:v libwebp_anim -quality 68 -loop 0 out/preview.webp
cp "$source_video" out/preview.webp ../docs/video/

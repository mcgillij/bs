#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Lossless RGB and interframe prediction keep the original text and graphs sharp.
mkdir -p sources
pack() {
    ffmpeg -loglevel error -y -framerate 1 -start_number "$1" -i "$2" -frames:v "$3" \
        -c:v libx264rgb -threads 5 -preset medium -crf 0 -g 15 -pix_fmt rgb24 "sources/$4.mkv"
}
pack 59 out/desktop/capture-%d.png 14 desktop
pack 28 out/camera/tty-%d.png 8 terminal
pack 73 out/desktop/capture-%d.png 4 paused

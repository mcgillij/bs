#!/usr/bin/env bash
# Preserve Bloodshot's picture and mux a frame-synced stereo mix.
set -euo pipefail
cd "$(dirname "$0")"
python3 foley.py
cd out
mix=(-i foley.wav -af 'loudnorm=I=-14.6:LRA=11:TP=-2.0')
if [[ -f ../sources/score.flac ]]; then
    mix=(-i foley.wav -i ../sources/score.flac -filter_complex
        '[2:a]afade=t=in:d=0.03,afade=t=out:st=29:d=1[m];[1:a][m]amix=inputs=2:duration=first:weights=0.62 1:normalize=0,loudnorm=I=-14.6:LRA=11:TP=-2.0[a]')
fi
track=1:a
if [[ -f ../sources/score.flac ]]; then track='[a]'; fi
ffmpeg -v error -y -i picture.mp4 "${mix[@]}" -map 0:v -map "$track" -t 30 \
    -c:v copy -c:a aac -b:a 256k -ar 48000 -ac 2 -movflags +faststart \
    -metadata title='blood_storm | Linux system monitor' blood_storm.mp4

mkdir -p qa
ffmpeg -v error -y -i blood_storm.mp4 -vf 'fps=1,scale=320:180,tile=5x6' -frames:v 1 contact.jpg \
    -an -vf scale=480:270 -pix_fmt rgb24 -threads 4 qa/%04d.png
bloodshot qa --frames qa --fps 30 --json >qa.json
ffprobe -v error -show_streams -show_format -of json blood_storm.mp4 >streams.json
python3 - <<'PY'
import json
with open('streams.json') as f:
    video, audio = json.load(f)['streams']
with open('qa.json') as f:
    report = json.load(f)
assert report['passed'] and report['picture']['frames'] == 900, report['picture']
assert (video['width'], video['height'], video['nb_frames']) == (1920,1080,'900')
assert audio['channels'] == 2 and audio['sample_rate'] == '48000'
assert all(abs(float(s['duration'])-30) < .005 for s in (video, audio))
print('Verified 30 s, 1080p, 900 frames, 48 kHz stereo. See out/blood_storm.mp4')
PY
# A small attachment for a project page or release notes.
ffmpeg -v error -y -i blood_storm.mp4 -vf scale=1280:720:flags=lanczos \
    -c:v libx264 -preset medium -threads 8 -crf 18 -maxrate 2080k -bufsize 3200k \
    -c:a aac -b:a 160k -movflags +faststart blood_storm-720p.mp4

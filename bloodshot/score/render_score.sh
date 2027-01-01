#!/usr/bin/env bash
# Render the blood_storm trailer score with a blood-sound checkout and encode sources/score.flac.
# Never plays audio: scripts/sounds sets BLOOD_SOUND_SILENT=1. The temporary example copy is removed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
bs="${BLOOD_SOUND_ROOT:-$HOME/blood-sound}"
name="blood_storm_trailer"
tmp_example="$bs/examples/scores/${name}.blood"
out_dir="${1:-/tmp/opencode/blood_storm_trailer}"
out_wav="$out_dir/${name}.wav"
out_png="$out_dir/${name}.png"
flac="$repo/bloodshot/sources/score.flac"

if [[ ! -d "$bs/examples/scores" || ! -x "$bs/scripts/sounds" ]]; then
    echo "blood-sound checkout not found at $bs (set BLOOD_SOUND_ROOT)" >&2
    exit 1
fi
mkdir -p "$out_dir" "$repo/bloodshot/sources"
cleanup() { rm -f "$tmp_example"; }
trap cleanup EXIT

cp "$here/${name}.blood" "$tmp_example"
export BLOOD_SOUND_SILENT=1
cd "$bs"
./scripts/sounds render "$name" "$out_wav"
./scripts/sounds qa "$out_wav" --lufs -16.5 --json
./scripts/sounds spec "$out_wav" "$out_png" --lufs -16.5
ffmpeg -v error -y -i "$out_wav" -c:a flac -sample_fmt s32 -ar 48000 -ac 2 "$flac"
ffprobe -v error -show_entries stream=codec_name,sample_rate,channels,bits_per_raw_sample,duration \
    -of default=noprint_wrappers=1 "$flac"
ls -lh "$flac"

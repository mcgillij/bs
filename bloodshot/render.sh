#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out
./timeline.sh
# Decompress in the working folder. Keep the bundled originals intact.
cp ../fonts/*.woff2 out/
(cd out && for f in *.woff2; do woff2_decompress "$f"; done)
for name in desktop terminal paused; do
    rm -f "out/$name"-*.png
    ffmpeg -v error -y -i "sources/$name.mkv" -threads 4 "out/$name-%02d.png"
done
if [[ ${1:-} == --proof ]]; then
    python3 motion.py --proof
    exit
fi
if [[ ${1:-} != --edit ]]; then
    python3 motion.py "$@"
fi
bloodshot project validate out/film.json
bloodshot project render --replace out/film.json -o out/picture.mp4
./finish.sh

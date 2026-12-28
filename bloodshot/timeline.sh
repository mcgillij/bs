#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Isolate the film package from the desktop workspace.
mkdir -p out/edit
cp edit/*.blood out/edit/
cd out/edit
blood check
blood build -o stormfilm
./stormfilm > ../film.json

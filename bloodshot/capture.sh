#!/usr/bin/env bash
# Rebuild the demo footage without changing the shipping application.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out/desktop out/camera
clang terminal.c -lvterm -o out/vt
python3 terminal.py &
terminal_pid=$!
cp -R ../{desktop,monitor,fonts,workspace.blood,package.lock,wgpu-cc} out/desktop/
cd out/desktop
sed -i '/^pub fn main()/,$d' desktop/main.blood
cat ../../capture.blood.in >>desktop/main.blood
if [[ -d "$HOME/blood/.git" ]]; then
    export BLOOD_PKG_OFFICIAL_REPO="${BLOOD_PKG_OFFICIAL_REPO:-file://$HOME/blood}"
fi
export BLOOD_CC="$PWD/wgpu-cc"
blood build desktop.main -o camera
./camera --headless-render check.png --frames 100
wait "$terminal_pid"
cd ../..
./pack.sh

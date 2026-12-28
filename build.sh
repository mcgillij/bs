#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Blood resolves the canonical .Blood dependency URLs against this local mirror.
if [ -d "$HOME/blood/.git" ]; then
    export BLOOD_PKG_OFFICIAL_REPO="${BLOOD_PKG_OFFICIAL_REPO:-file://$HOME/blood}"
fi
# A distinct compiler wrapper avoids reusing pre-install headless host objects.
if [ -z "${BLOOD_CC:-}" ] && { [ -f /usr/include/webgpu/wgpu.h ] ||
    [ -f "$HOME/.local/wgpu-native/include/webgpu/wgpu.h" ]; }; then
    export BLOOD_CC="$PWD/wgpu-cc"
fi
# Exercise the tray over an isolated socket pair, without a running desktop.
(
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    clang -std=c23 -Wall tests/tray.c -lsystemd -o "$tmp/tray-test"
    "$tmp/tray-test"
)
blood pkg fetch
blood test
blood check
blood lint
blood build desktop.main -o bs
if LC_ALL=C grep -aqF 'built without the wgpu-native' ./bs; then
    echo "Desktop host built without wgpu-native. Rebuild with a clean Blood cache." >&2
    exit 1
fi
if ! ldd ./bs | grep -q 'libwgpu_native.so => /'; then
    echo "No dynamic wgpu-native renderer detected. Use ./sampler.sh --watch for terminal monitoring." >&2
fi

#!/bin/sh
# Isolate the standard-library-only package from desktop dependency resolution.
set -eu
cd "$(dirname "$0")"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cp monitor/*.blood "$scratch/"
(
    cd "$scratch"
    blood test
    blood check
    blood build
    ./monitor "$@"
)

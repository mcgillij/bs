#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL=C
[[ $(uname -sm) == 'Linux x86_64' ]] || { echo 'Requires Linux x86-64' >&2; exit 1; }
version=${1:-$(git describe --tags --always --dirty)}
[[ $version =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]] || { echo 'Invalid release name' >&2; exit 1; }
blood_src=${BLOOD_SOURCE:-"$HOME/blood"}
export BLOOD_PKG_OFFICIAL_REPO=${BLOOD_PKG_OFFICIAL_REPO:-"file://$blood_src"}
export WGPU_ARCHIVE=${WGPU_ARCHIVE:-/usr/lib/libwgpu_native.a}
[[ -f $WGPU_ARCHIVE ]] || { echo "Missing $WGPU_ARCHIVE" >&2; exit 1; }
./build.sh
mkdir -p dist
tmp=$(mktemp -d "$PWD/dist/tmp.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
# Some runtime images ship versioned objects without the usual SONAME links.
# Create the links locally. Nothing from the target directory is distributed.
if [[ -n ${BS_TARGET_LIBDIR:-} ]]; then
    target=$(realpath "$BS_TARGET_LIBDIR")
    mkdir "$tmp/libs"
    for file in "$target"/*.so.*; do
        [[ -f $file ]] || continue
        soname=$(readelf -Wd "$file" 2>/dev/null | sed -n 's/.*SONAME.*\[\([^/]*\)\]/\1/p' || true)
        if [[ -n $soname ]]; then ln -sf "$file" "$tmp/libs/$soname"; fi
    done
    for lib in libc.so.6 libm.so.6 libwayland-client.so.0 libxkbcommon.so.0 libxcb.so.1 \
               libxcb-randr.so.0 libharfbuzz.so.0 libfontconfig.so.1 libfreetype.so.6 libsystemd.so.0; do
        [[ -f $tmp/libs/$lib ]] || { echo "Missing target $lib" >&2; exit 1; }
        ln -s "$lib" "$tmp/libs/${lib%.*}"
    done
    export BS_TARGET_LIBDIR="$tmp/libs"
fi
root=$tmp/blood_storm
mkdir -p "$root/fonts" "$root/licenses/blood" "$root/licenses/wgpu-native"
BLOOD_CC="$PWD/packaging/release-cc" blood build desktop.main -o "$root/bs"
readelf -Wd "$root/bs" > "$tmp/dynamic"
if grep -Eq 'libwgpu_native|RPATH|RUNPATH' "$tmp/dynamic"; then
    echo 'Unexpected dynamic renderer or local search path' >&2
    exit 1
fi
ldd -r "$root/bs" > "$tmp/linkage" 2>&1
if grep -E 'not found|undefined symbol' "$tmp/linkage"; then exit 1; fi
glibc=$(readelf -WV "$root/bs" | grep -oE 'GLIBC_[0-9.]+' | sort -Vu | tail -1)
glibc=${glibc#GLIBC_}
name="blood_storm-$version-linux-x86_64-glibc$glibc.tar.gz"
install -m644 fonts/*.woff2 fonts/*OFL.txt "$root/fonts/"
install -m644 LICENCE "$root/"
rev=$(awk -F'"' '/commit:/{print $2;exit}' package.lock)
for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
    git -C "$blood_src" show "$rev:$file" > "$root/licenses/blood/$file"
done
install -m644 "${WGPU_LICENSE_DIR:-/usr/share/licenses/wgpu-native}"/LICENSE.{MIT,APACHE} "$root/licenses/wgpu-native/"
python3 packaging/notices.py "$root/licenses/wgpu-native"
{
    echo "blood_storm $version | Linux x86-64 | glibc $glibc or newer"
    echo "Blood $rev | wgpu-native $(pkg-config --modversion wgpu_native)"
    cat packaging/USAGE.txt
    awk '/NEEDED/{print "  " $NF}' "$tmp/dynamic" | tr -d '[]'
} > "$root/README.txt"

tar -C "$tmp" --sort=name --mtime="@${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct)}" --owner=0 --group=0 --numeric-owner -czf "$tmp/$name" blood_storm
mkdir "$tmp/unpacked"
tar -xzf "$tmp/$name" -C "$tmp/unpacked"
(cd "$tmp" && ./unpacked/blood_storm/bs --bench)
if [[ -n ${BS_TARGET_LIBDIR:-} ]]; then
    "$tmp/libs/ld-linux-x86-64.so.2" --library-path "$tmp/libs" "$tmp/unpacked/blood_storm/bs" --bench
fi
mv "$tmp/$name" dist/
(cd dist && sha256sum "$name" > "$name.sha256" && sha256sum -c "$name.sha256")
echo "Created dist/$name and dist/$name.sha256"

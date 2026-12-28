# Linux x86-64 release

## Runtime requirements

The tarball includes the executable with wgpu-native linked in, both fonts, their licenses, third-party notices and a quick start. Extract the whole directory. No root access, Blood compiler, development headers or separate wgpu-native installation is needed.

Both modes load glibc, libgcc_s, the Wayland client, xkbcommon, XCB with RandR, HarfBuzz, Fontconfig, FreeType and libsystemd. The desktop needs X11 or Wayland and a Vulkan driver. The TUI can run over SSH when those shared libraries are installed.

Check the glibc version in the archive name against `getconf GNU_LIBC_VERSION`. This is the highest glibc symbol version requested by the executable. Other libraries also need compatible versions. The included README.txt lists the exact library names. Run `ldd -r ./bs` on a trusted build to diagnose missing libraries or symbols.

## Build the release assets

From the repository root run `./packaging/linux.sh` or pass a release label, for example `./packaging/linux.sh v0.1.0`. The default label comes from Git. Upload the resulting `.tar.gz` and `.sha256` in `dist/` together. The script runs the normal build and tests, makes a separate release binary, checks its linkage, extracts the archive and runs the benchmark. It leaves the development binary in place.

The release build uses the normal build prerequisites plus Bash, GNU tar, binutils, pkg-config, Python 3.11+, and these local build inputs for attribution and linking.

- The locked Blood checkout at `~/blood` or `BLOOD_SOURCE`.
- The wgpu-native v29 static archive at `/usr/lib/libwgpu_native.a` or `WGPU_ARCHIVE`, matching pkg-config metadata, and license files in `/usr/share/licenses/wgpu-native` or `WGPU_LICENSE_DIR`.
- The matching wgpu-native Cargo.lock via `WGPU_LOCK` or the source tarball cached by yay, Cargo registry sources, and the Rust toolchain's library copyright file. Set `RUSTUP_TOOLCHAIN` if the renderer was built with a toolchain other than stable.

By default, linking uses the build host's glibc. For wider compatibility, build on the oldest supported system or set `BS_TARGET_LIBDIR` to an absolute path to a compatible x86-64 runtime library directory. The script creates temporary linker symlinks and tests with the target loader. This option still uses the host compiler, headers and nonshared startup routines. Confirm the resulting filename and test on target systems before publishing.

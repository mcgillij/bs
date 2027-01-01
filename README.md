# blood_storm

A Linux system monitor built with [Blood](https://github.com/anomalyco/blood). One executable gives you a desktop dashboard and a terminal view of per-core CPU load, RAM, swap, GPUs, and physical drives.

[![Watch blood_storm in action on the desktop and in the terminal](docs/video/preview.webp)](docs/video/blood_storm-720p.mp4)

[▶ Watch with sound · 30 seconds · 720p MP4](docs/video/blood_storm-720p.mp4)

## Run a prebuilt release

For Linux x86-64, look for a binary archive and its matching `.sha256` file on the [Releases page](https://github.com/mcgillij/bs/releases). Check your glibc version with `getconf GNU_LIBC_VERSION` against the version in the filename.

Verify the download with `sha256sum -c <filename>.sha256`, extract the archive and run `./bs` or `./bs --tui` inside the extracted folder. Keep `fonts/` beside `bs`. The archive includes the renderer. Both modes still need [system runtime libraries](packaging/README.md), and the desktop needs a working Vulkan driver.

## Build from source

Install [Blood v0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30), Clang 19 or newer, Git, a Vulkan driver, and **wgpu-native v29**. On Arch Linux, the AUR package is `wgpu-native`. You also need development headers for libsystemd, Wayland, XCB, xkbcommon, FreeType, HarfBuzz, and Fontconfig. See the [Blood UI Linux requirements](https://github.com/anomalyco/blood/blob/v0.0.30/pkg/ui/README.md).

From the repository root, run the build once and choose either view.

```sh
./build.sh     # Fetch dependencies, run tests and checks, and build bs
./bs           # Desktop
./bs --tui     # Terminal
```

Terminal mode runs without a graphical session.

### Command-line flags

| Flag | Effect |
| --- | --- |
| `--tui` | Run the terminal interface instead of the desktop. |
| `--no-tray` | Do not create a tray icon; closing the window exits the app. |
| `--no-tray-metrics` | Hide CPU, RAM, and GPU readings from the tray tooltip. The tooltip still shows pause and refresh status, and tray controls stay available. |
| `--bench` | Run the headless benchmark and print CPU sample and dashboard rebuild timings. Must be the first argument. |
| `--help` | Print usage, including keyboard shortcuts, and exit. |
| `--version` | Print the version and exit. |

Unknown flags and arguments print an error with the usage to standard error and exit with status 2.

## Desktop

![Dashboard with 64 logical CPU histories beside memory, two GPUs, and two NVMe drives](docs/images/dashboard.png)

**Dashboard** shows a history for each logical CPU. Switch to **Overview** for larger device charts and compact CPU meters. Click a meter to return to Dashboard. Click **LIVE** to change the refresh interval. The interval cycles through 1, 2, 5, 10, 30, 60, and 100 seconds.

| Key | Action |
| --- | --- |
| `p` | Pause or resume |
| `r` | Cycle the refresh interval (1, 2, 5, 10, 30, 60, 100 s) |
| `v` | Switch between Dashboard and Overview |

![Overview with compact CPU meters, memory, GPU load and VRAM charts, and drive activity](docs/images/overview.png)

GPU readings depend on driver support. On supported AMD cards, violet bars show GPU load and the cyan line tracks VRAM usage.

### System tray

![Tray icon at 0%, 25%, 50%, 75%, and 100% CPU load](docs/images/tray.png)

The drop fills as CPU usage rises. With a compatible tray, closing the window hides it. Left-click the drop to hide or restore the window. Right-click for hide/show, pause/resume, **Refresh now**, refresh interval, and **Quit** controls. **Refresh now** samples immediately when live and keeps the paused state when paused. While hidden to the tray, sampling is clamped to at least 10 seconds between samples, even when the selected interval is shorter. Use `./bs --no-tray` to quit on close, or `./bs --no-tray-metrics` to show only pause and refresh status in the tray tooltip.

## Terminal

Run `./bs --tui` in a UTF-8 terminal. Use at least 40 × 6 cells. Wider windows show more history.

![Terminal Dashboard with per-core sparklines, memory, GPU temperatures and fan speeds, and disk throughput](docs/images/tui.png)

| Key | Action |
| --- | --- |
| Space | Pause or resume |
| r | Cycle the refresh interval (1, 2, 5, 10, 30, 60, 100 s) |
| v | Switch between Dashboard and Overview |
| ↑ / ↓ | Scroll one row |
| PgUp / PgDn | Scroll one page |
| Home / End | Jump to top or bottom |
| q or Ctrl+C | Quit |

## License

[MIT](LICENCE). Bundled fonts use the SIL Open Font License. See [Anton](fonts/anton-OFL.txt) and [OpenMono](fonts/OpenMono-OFL.txt).

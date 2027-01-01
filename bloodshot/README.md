# blood_storm · 30-second launch film

Run `./bloodshot/render.sh` from the repository root. The three lossless recordings in `sources/` and the project fonts are enough to reproduce the film without a desktop session, graphics driver, or live hardware scan.

| Output in `bloodshot/out/` | Use |
| --- | --- |
| `blood_storm.mp4` | 1920 × 1080 master, 30 fps, stereo AAC at 48 kHz |
| `blood_storm-720p.mp4` | Smaller copy for sharing |
| `contact.jpg` | One frame per second |
| `proof.jpg` | Still storyboard for all 13 shots |
| `film.json` | Bloodshot project alongside its generated MOV clips |
| `qa.json` and `streams.json` | Picture checks and final stream metadata |

## Render

Use Blood 0.0.30, Bloodshot 0.1.2, FFmpeg with libx264, ffprobe, woff2_decompress, Bash and Python 3 with NumPy, SciPy, Pillow and OpenCV. Allow 1 GiB for working files. The default is four simultaneous shots. Set `JOBS=2` on smaller machines.

```sh
./bloodshot/render.sh --proof        # Still storyboard in out/proof.jpg
./bloodshot/render.sh                # All shots, picture edit, audio and QA
./bloodshot/render.sh tray signature # Replace two shots after a full render
./bloodshot/render.sh --edit         # Reuse the current MOV clips
./bloodshot/finish.sh                # Remix and verify the existing picture
```

[edit/main.blood](edit/main.blood) sets the cut order and duration in frames. [timeline.sh](timeline.sh) builds it separately from the application workspace. The cut is 15 bars on a 120 BPM grid: 900 frames at 30 fps across 13 shots (`pulse`, `cli`, `dashboard`, `threads`, `pause`, `graphics`, `storage`, `tray`, `command`, `terminal`, `keys`, `pair`, `signature`). [motion.py](motion.py) animates the captured screens, titles, enlarged tray illustration, CLI and shortcut callouts, dynamic terminal title strip and signal field. The tray percentage is illustrative. The other readings came from a live machine. Bloodshot validates the timeline and cuts the 13 clips together.

[score/blood_storm_trailer.blood](score/blood_storm_trailer.blood) is the original 15-bar soundtrack, composed with [blood-sound](https://github.com/anomalyco/blood-sound); [sources/score.flac](sources/score.flac) is its rendered 30-second master. [score/render_score.sh](score/render_score.sh) re-renders it from a blood-sound checkout (`~/blood-sound` or `BLOOD_SOUND_ROOT`). [foley.py](foley.py) times original stereo UI effects to the markers. [finish.sh](finish.sh) mixes the score and foley, masters the result, and verifies the finished film.

## Update the project README

After reviewing the cut, run `./bloodshot/readme.sh` from the repository root. It copies the 720p MP4 and generates a silent, looping WebP in `docs/video/`. This step needs FFmpeg with the `libwebp_anim` encoder. A normal render leaves the published files unchanged.

## Refresh the recordings

This optional step **replaces all three MKV files in sources/** with readings from your own computer. Review hardware names and the crops before publishing. The featured arrangement has 64 logical CPUs, two GPUs and two NVMe drives.

Build `./bs` first. Capture also requires libvterm headers, Clang, rsvg-convert, JetBrainsMono Nerd Font Mono and a Vulkan device suitable for Blood UI offscreen rendering. Run `./bloodshot/capture.sh` and then `./bloodshot/render.sh`.

The capture script builds an instrumented copy of the desktop app under `out/`. It waits for 60 samples and records Dashboard and Overview at 1 Hz, then pauses the Dashboard and records `paused.mkv` with the CPU and device histories intact. [terminal.py](terminal.py) runs the original `./bs --tui` in a 112 × 21 pseudo-terminal. [terminal.c](terminal.c) resolves its output into cells using libvterm. The recordings use independent sampling clocks. [pack.sh](pack.sh) encodes the captured frames as lossless RGB for subsequent edits, including the paused frames used by the pause shot.

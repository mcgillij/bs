"""Build the stereo effects track from the 13-shot trailer markers. No external samples."""
import json
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000
DUR = 30.0
rng = np.random.default_rng(419)
project = json.loads(Path("out/film.json").read_text())
fps = int(project["rate"])
cue = {name: frame / fps for name, frame in project["markers"].items()}
bus = np.zeros((int(round(DUR * SR)), 2))


def seconds(length):
    return np.arange(round(length * SR)) / SR


def noise(t, low, high):
    filt = butter(2, (low, high), btype="bandpass", fs=SR, output="sos")
    source = sosfilt(filt, rng.standard_normal(len(t)))
    return source / max(.0001, np.std(source))


def put(at, signal, pan=0):
    start = round(SR * at)
    if start >= len(bus):
        return
    if start < 0:
        signal = signal[-start:]
        start = 0
    end = min(len(bus), start + len(signal))
    p = np.clip(pan, -1, 1)
    bus[start:end] += signal[:end - start, None] * np.sqrt(np.array([1 - p, 1 + p]) / 2)


def impact(at, gain, depth=55):
    t = seconds(1.55)
    body = np.sin(2 * np.pi * (depth * t + 2.5 * (1 - np.exp(-26 * t)))) * np.exp(-4.7 * t)
    thud = noise(t, 70, 350) * np.exp(-21 * t) * .34
    click = noise(t, 1300, 5800) * np.exp(-165 * t) * .12
    put(at, gain * (body + thud + click) * np.minimum(1, t * 900))


def passby(at, length, gain, reverse=False):
    t = seconds(length)
    pos = t / length
    env = np.sin(np.pi * pos) ** 2
    for direction in (-1, 1):
        pan = direction * (-1 if reverse else 1)
        gust = noise(t, 85, 490) * .68 + noise(t, 790, 8000) * .22
        put(at - length * .58, gain * gust * env * (1 + pan * (2 * pos - 1)), direction * .8)


def key(at, pan, gain):
    # Keycap travel, contact against the plate and a lighter return click.
    t = seconds(.115)
    for delay, amp in [(0, 1), (.008, .8), (.061, .36)]:
        spring = np.sin(2 * np.pi * rng.uniform(1140, 1780) * t) * np.exp(-124 * t)
        snap = noise(t, 1950, 7900) * np.exp(-430 * t)
        case = noise(t, 245, 940) * np.exp(-86 * t)
        put(at + delay, gain * amp * (.38 * spring + snap + .83 * case), pan)


def click(at, gain, pan=0):
    # Short dry mechanical switch contact (no resonant spring tail).
    t = seconds(.045)
    snap = noise(t, 1700, 7600) * np.exp(-360 * t)
    case = noise(t, 220, 1050) * np.exp(-110 * t)
    put(at, gain * (snap + .8 * case), pan)


def ping(at, freq, gain, pan=0, length=.34):
    # Small terminal/confirmation chime.
    t = seconds(length)
    env = np.minimum(1, t * 700) * np.exp(-13 * t)
    tone = np.sin(2 * np.pi * freq * t) + .35 * np.sin(2 * np.pi * freq * 2 * t)
    put(at, gain * tone * env, pan)


def bubble(at, gain, pan=.4):
    t = seconds(.22)
    sweep = np.sin(2 * np.pi * rng.uniform(340, 860) * (t + 2 * t * t))
    put(at, gain * sweep * np.exp(-44 * t) * np.minimum(t * 480, 1), pan)


# The air changes with camera distance and falls away for the command prompt and the 8.0-8.5 hold.
t = seconds(DUR)
bed = np.interp(t, [0, .35, 2.0, 2.2, 3.8, 4.0, 5.8, 6.0, 7.8, 8.0, 8.25, 8.45, 8.5, 9.0, 10.0,
                    11.8, 12.0, 14.0, 15.8, 16.0, 16.85, 17.0, 19.8, 20.0, 22.0, 23.8, 24.0,
                    25.8, 26.2, 29.0, 30.0],
                [0, .055, .048, .022, .016, .062, .016, .062, .05, .022, .015, .018, .058,
                 .06, .062, .05, .06, .062, .06, .042, .012, .014, .052, .06, .06, .058, .064,
                 .06, .05, .06, 0])
for side in (-1, 1):
    fan = noise(t, 44, 125) + noise(t, 240, 660) * .24 + noise(t, 1500, 4400) * .055
    put(0, fan * bed * (1 + .13 * np.sin(8 * t + side)), side * .88)

# pulse 0.0 (2 s): logo/title reveal - paired pressure pulses follow the phosphor sweep.
impact(cue["pulse"] + .02, .82, 49)
impact(cue["pulse"] + .205, .52, 64)
passby(cue["pulse"] + .72, 1.35, .095)

# cli 2.0 (2 s): `./bs --help` then `--version` typing + return/confirmation.
for i, char in enumerate("./bs --help"):
    key(cue["cli"] + .22 + i * .048 + rng.uniform(-.008, .008), rng.uniform(-.3, .3), rng.uniform(.12, .18))
for i, char in enumerate("--version"):
    key(cue["cli"] + 1.05 + i * .048 + rng.uniform(-.008, .008), rng.uniform(-.3, .3), rng.uniform(.12, .18))
key(cue["cli"] + 1.62, .16, .23)            # return
ping(cue["cli"] + 1.66, 880.0, .055, .18, .28)  # confirmation blip

# dashboard 4.0 (2 s): dashboard reveal - switch click + air sweep + impact.
click(cue["dashboard"] - .015, .20, .22)
passby(cue["dashboard"] + .05, .62, .22)
impact(cue["dashboard"], .93, 46)

# threads 6.0 (2 s): per-CPU close-up - scattered actuator ticks across stereo field.
impact(cue["threads"], .62, 50)
passby(cue["threads"] + .18, .72, .11, True)
for offset in sorted(rng.uniform(.16, 1.86, 18)):
    key(cue["threads"] + offset, offset / 2.0 * 1.6 - .8, rng.uniform(.022, .055))

# pause 8.0 (2 s): pause pressed -> 8.0-8.5 hold/drop -> 8.5 clean resume.
click(cue["pause"], .24, -.12)
key(cue["pause"] + .01, -.12, .16)
impact(cue["pause"] + .01, .30, 68)
passby(cue["pause"] + 2.0 - .53, .50, .17)   # reverse breath into the resume
impact(cue["pause"] + .5, .58, 48)
click(cue["pause"] + .5, .22, .12)
key(cue["pause"] + .515, .12, .18)

# graphics 10.0 (2 s): GPU close-up - sweep + impact + bright fan tick layer.
impact(cue["graphics"], .86, 45)
passby(cue["graphics"] + .06, .78, .18)
key(cue["graphics"] + .12, .42, .16)
for offset in (.42, .66, .90, 1.14, 1.38, 1.62):
    click(cue["graphics"] + offset, rng.uniform(.028, .052), rng.uniform(-.55, .55))

# storage 12.0 (2 s): memory/storage GiB/s close-up - fast data stream ticks + impact.
impact(cue["storage"], .68, 52)
passby(cue["storage"] + .04, .58, .14)
for i in range(18):
    click(cue["storage"] + .12 + i * .083, .025 + .022 * (i / 18.0), (i % 2) * .9 - .45)

# tray 14.0 (2 s): Refresh now click, then bubbles as the tray fills.
key(cue["tray"], -.34, .20)
click(cue["tray"] + .008, .22, -.2)
impact(cue["tray"] + .04, .64, 51)
impact(cue["tray"] + .235, .34, 67)
for i in range(4):
    bubble(cue["tray"] + .27 + i * .21, .080 + i * .006, .42)

# command 16.0 (1 s): typing `./bs --tui` on the quiet keyboard shot.
click(cue["command"], .10, -.08)
for i, char in enumerate("./bs --tui"):
    key(cue["command"] + .15 + i * .058 + rng.uniform(-.008, .008), rng.uniform(-.28, .28), rng.uniform(.13, .19))

# terminal 17.0 (3 s): enter key + terminal reveal impact, then light output ticks.
key(cue["terminal"] - .05, .30, .22)
passby(cue["terminal"] + .02, .56, .22)
impact(cue["terminal"], .90, 46)
for offset in (.72, .96, 1.22, 1.50, 1.78, 2.10, 2.42):
    click(cue["terminal"] + offset, .020 + rng.uniform(0, .016), rng.uniform(-.35, .35))

# keys 20.0 (2 s): `p` / `r` / `v` shortcut key hits at 20.5, 21.0, 21.5.
impact(cue["keys"], .50, 54)
for i, pan in enumerate((-.36, 0.0, .36)):
    at = cue["keys"] + .5 + i * .5
    key(at, pan, .25 + i * .018)
    click(at, .16 + i * .012, pan)
    ping(at + .01, 440.0 * (2 ** (i * 2 / 12.0)), .035, pan, .16)

# pair 22.0 (2 s): one binary, desktop + TUI - stereo call and response.
impact(cue["pair"], .72, 48)
passby(cue["pair"] + .12, .90, .095, True)
for i, pan in enumerate((-.68, .68, -.68, .68)):
    key(cue["pair"] + i * .25, pan, .20)
    click(cue["pair"] + i * .25 + .012, .09, pan)

# signature 24.0 (6 s): outro logo/version/GitHub - paired pressure pulses + air sweep,
# then a long fade to silence by 30 s.
impact(cue["signature"], .90, 49)
impact(cue["signature"] + .185, .54, 64)
passby(cue["signature"] + 1.05, 1.85, .095)
ping(cue["signature"] + .02, 587.33, .028, -.18, .55)

# A short stereo room tail joins the transients.
t = seconds(.78)
for channel in range(2):
    ir = noise(t, 85, 4200) * np.exp(-7 * t)
    ir[:960] = 0
    ir *= .21 / np.linalg.norm(ir)
    bus[:, channel] += fftconvolve(bus[:, channel], ir)[:len(bus)]
# Final 1.8 s fade to silence (smooth, ends at exact zero) matching the score's outro.
fade_n = int(1.8 * SR)
env = (1.0 - np.linspace(0.0, 1.0, fade_n, endpoint=True)) ** 2.0
bus[-fade_n:] *= env[:, None]
wavfile.write("out/foley.wav", SR, np.tanh(bus * 1.15).astype("float32"))

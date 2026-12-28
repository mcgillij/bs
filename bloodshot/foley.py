"""Build the stereo effects track from shot markers. No external samples."""
import json
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000
rng = np.random.default_rng(419)
project = json.loads(Path("out/film.json").read_text())
fps = int(project["rate"])
cue = {name: frame/fps for name, frame in project["markers"].items()}
bus = np.zeros((30*SR, 2))


def seconds(length):
    return np.arange(round(length*SR))/SR


def noise(t, low, high):
    filt = butter(2, (low, high), btype="bandpass", fs=SR, output="sos")
    source = sosfilt(filt, rng.standard_normal(len(t)))
    return source/max(.0001, np.std(source))


def put(at, signal, pan=0):
    start = round(SR*at)
    end = min(len(bus), start+len(signal))
    p = np.clip(pan, -1, 1)
    bus[start:end] += signal[:end-start, None]*np.sqrt(np.array([1-p,1+p])/2)


def impact(at, gain, depth=55):
    t = seconds(1.55)
    body = np.sin(2*np.pi*(depth*t+2.5*(1-np.exp(-26*t))))*np.exp(-4.7*t)
    thud = noise(t, 70, 350)*np.exp(-21*t)*.34
    click = noise(t, 1300, 5800)*np.exp(-165*t)*.12
    put(at, gain*(body+thud+click)*np.minimum(1,t*900))


def passby(at, length, gain, reverse=False):
    t = seconds(length)
    pos = t/length
    env = np.sin(np.pi*pos)**2
    for direction in (-1,1):
        pan = direction*(-1 if reverse else 1)
        gust = noise(t, 85, 490)*.68 + noise(t, 790, 8000)*.22
        put(at-length*.58, gain*gust*env*(1+pan*(2*pos-1)), direction*.8)


def key(at, pan, gain):
    # Keycap travel, contact against the plate and a lighter return click.
    t = seconds(.115)
    for delay, amp in [(0,1),(.008,.8),(.061,.36)]:
        spring = np.sin(2*np.pi*rng.uniform(1140,1780)*t)*np.exp(-124*t)
        snap = noise(t, 1950, 7900)*np.exp(-430*t)
        case = noise(t, 245, 940)*np.exp(-86*t)
        put(at+delay, gain*amp*(.38*spring + snap + .83*case), pan)


# The air changes with camera distance and falls away for the command prompt.
t = seconds(30)
bed = np.interp(t, [0,.45,2.6,3,3.8,4,7,13,16.8,17,18.8,19.1,24,26,30],
                [0,.06,.05,.012,.012,.07,.055,.08,.014,.009,.008,.047,.04,.06,0])
for side in (-1,1):
    fan = noise(t, 44, 125) + noise(t, 240, 660)*.24 + noise(t, 1500, 4400)*.055
    put(0, fan*bed*(1+.13*np.sin(8*t+side)), side*.88)

# Paired pressure pulses follow the phosphor sweep.
for name in ("pulse","signature"):
    for offset in (.16, 2.83):
        if name == "pulse" and offset > 2:
            continue
        impact(cue[name]+offset, .84, 49)
        impact(cue[name]+offset+.185, .53, 64)
    passby(cue[name]+1.28, 2.13, .095)

for name, cmd, speed in [("desktop","./bs",4), ("command","./bs --tui",3)]:
    for i, char in enumerate(cmd):
        key(cue[name]+(2+speed*(i+1))/fps, rng.uniform(-.3,.3), rng.uniform(.12,.19))
for name in ("dashboard", "terminal"):
    key(cue[name]-.16, .35, .29)
    passby(cue[name], .56, .23)
    impact(cue[name], .97, 46)
for i, name in enumerate(("threads","graphics","storage","tray","shortcuts","pair","signature")):
    at = cue[name]
    if name in ("storage", "shortcuts"):
        key(at, -.42, .20)
        key(at+.10, .42, .14)
        impact(at, .29, 82)
    elif name == "tray":
        impact(at+.04, .73, 51)
        impact(at+.235, .37, 67)
    elif name == "pair":
        passby(at, .9, .095, True)
        key(at, -.68, .20)
        key(at+.18, .68, .20)
    else:
        passby(at, (.68 if i==0 else .41 if i==1 else 1.10), .13, i%2)
        impact(at, .64 if name!="signature" else .91)
        key(at+.12, .5, .083)
# Scatter quick actuator sounds across the CPU and storage close-ups.
for name, duration in (("threads", 2.6), ("storage", 1.65)):
    for offset in sorted(rng.uniform(.18, duration, 16)):
        key(cue[name]+offset, offset/duration*1.6-.8, rng.uniform(.015,.049))
# Short rising water bubbles as the tray fills.
for i in range(4):
    t = seconds(.22)
    bubble = np.sin(2*np.pi*rng.uniform(340,860)*(t+2*t*t))
    put(cue["tray"]+.27+i*.21, .083*bubble*np.exp(-44*t)*np.minimum(t*480,1), .45)

# A short stereo room tail joins the transients.
t = seconds(.78)
for channel in range(2):
    ir = noise(t, 85, 4200)*np.exp(-7*t)
    ir[:960] = 0
    ir *= .21 / np.linalg.norm(ir)
    bus[:,channel] += fftconvolve(bus[:,channel],ir)[:len(bus)]
bus[-SR:] *= np.linspace(1,0,SR)[:,None]**1.5
wavfile.write("out/foley.wav", SR, np.tanh(bus*1.15).astype("float32"))

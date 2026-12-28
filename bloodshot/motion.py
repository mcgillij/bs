"""Render camera moves, type, light and the pulse field at the edit's frame rate."""
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cv.setNumThreads(1)
OUT = Path("out")
CUT = json.loads((OUT / "film.json").read_text())
W, H = CUT["size"]
FPS = int(CUT["rate"])
RED = (255, 50, 77)
WHITE = (250, 245, 237)
ASH = (179, 177, 182)
MINT = (76, 238, 190)
LILAC = (191, 148, 255)
BLUE = (77, 211, 255)
INK = (12, 10, 13)
FACE = "anton"
MONO = "openmono-kinky-400"


def clamp(x):
    return max(0, min(x, 1))


def ease(x):
    x = clamp(x)
    return x*x*(3-2*x)


def arrive(x):
    return 1 - (1-clamp(x))**4


@lru_cache(100)
def lettering(words, size, face, tracking):
    font = ImageFont.truetype(str(OUT / f"{face}.ttf"), size)
    buf = Image.new("L", (int(font.getlength(words)) + size*2 + len(words)*tracking, size*2))
    pen = ImageDraw.Draw(buf)
    x = size // 2
    for c in words:
        pen.text((round(x), size), c, font=font, fill=255, anchor="ls")
        x += font.getlength(c) + tracking
    return np.asarray(buf.crop(buf.getbbox()))


def tint(img, mask, x, y, color, opacity=1):
    h, w = mask.shape
    x, y = round(x), round(y)
    a, b = max(0, -x), max(0, -y)
    c, d = min(w, W-x), min(h, H-y)
    if a >= c or b >= d or opacity <= 0:
        return
    roi = img[y+b:y+d, x+a:x+c]
    alpha = mask[b:d, a:c, None].astype(np.float32) * (opacity/255.)
    roi[:] = roi*(1-alpha) + np.array(color, np.float32)*alpha


def text(im, words, x, y, size, color=WHITE, face=FACE, track=0, center=False, alpha=1):
    mask = lettering(words, size, face, track)
    if center:
        x -= mask.shape[1]/2
    tint(im, mask, x, y, color, alpha)
    return mask.shape[1]


def mono(im, words, x, y, size=26, color=ASH, track=3, center=False, alpha=1):
    return text(im, words, x, y, size, color, MONO, track, center, alpha)


def line(im, a, b, rgb, thickness=1):
    cv.line(im, tuple(map(round, a)), tuple(map(round, b)), rgb, thickness, cv.LINE_AA)


# An oscilloscope surface sampled in depth. Phase wraps at the edges of the stage.
Y, X = np.mgrid[-1:1:270j, -1:1:480j].astype(np.float32)
rng = np.random.default_rng(512)
dust = rng.random((550, 4))
U = np.linspace(-1, 1, 800, dtype=np.float32)
GX = np.arange(0, W, 32)
GY = np.arange(0, H, 32)
GRAIN = np.random.default_rng(83).normal(0, 1.6, (H+64, W+64)).astype(np.int16)


def stage(t, hue=RED, power=1, horizon=590):
    q = .45 * math.sin(t*1.4)
    glow = np.exp(-2.2*(X-q)**2 - 4*(Y-.12)**2)
    base = (np.array((8, 7, 10)) + glow[..., None]*np.array(hue)*.095*power).astype(np.uint8)
    im = cv.resize(base, (W, H))
    im[GY[:, None], GX] = (44, 33, 38)
    # A travelling line of light runs over the crest of the surface.
    haze = np.zeros((H//4, W//4, 3), np.uint8)
    key = np.array(hue, np.float32)
    for x, y, speed, seed in dust:
        px = int((x*W + (speed+.2)*t*46) % W)
        py = round((y-.5)*H*.83 + horizon + 58*math.sin(t*1.4 + x*8))
        if 0 <= py < H:
            value = power * (.08 + .72*seed**3)*(.7+.3*math.sin(t*4+35*y))
            cv.circle(im, (px,py), int(speed*1.26), tuple(map(float, key*value)), -1, cv.LINE_AA)

    for z in range(42):
        depth = z/41
        u = U + .08*depth
        env = .25 + .9*np.sin(2.2*u+1.3*depth+t*.8)**2
        wave = np.sin(6*u + t*1.7 + depth*2.8) + .38*np.cos(10*u-t*1.8+3*depth)
        pts = np.stack(((U+1)*W/2, horizon + (depth-.5)*270 + wave*env*152), axis=1)
        strength = .095 + .42*depth**4 + .48*math.exp(-((depth-.68)/.072)**2)
        col = tuple(int(c*power*strength) for c in hue)
        if z % 3 == 0:
            cv.polylines(haze, [np.int32(pts/4)], False, col, 2, cv.LINE_AA)
        cv.polylines(im, [np.int32(pts)], False, col, 1, cv.LINE_AA)
    return cv.addWeighted(im, 1, cv.resize(cv.GaussianBlur(haze, (0,0), 5), (W,H)), .74, 0)


def drop(im, cx, cy, h, fill, solid=False):
    # Same tangent and circular base as desktop/tray.c, sampled at film scale.
    k = h / 29.5
    y, x = np.mgrid[:round(h+2), :round(22*k)]
    u, v = x/k-11, y/k-19
    distance = np.where(v < -10.5*10.5/19, abs(u)*.8334-v*10.5/19, np.hypot(u, v))
    edge = np.clip((10.5-distance)*k, 0, 1)
    inner = np.clip((9.8-distance)*k, 0, 1)
    surface = 9.8 - 27.5*fill + (.22*np.sin(u*.55+fill*15) if not solid else 0)
    level = np.clip((v-surface)*k, 0, 1)
    ox, oy = cx-11*k, cy-h/2
    tint(im, edge*255, ox, oy, (255, 65, 89))
    tint(im, inner*255, ox, oy, (23, 9, 15))
    tint(im, inner*level*255, ox, oy, (232, 19, 53))
    tint(im, inner*level*np.clip((surface+.24-v)*k, 0, 1)*255, ox, oy, (255, 115, 122))


def pulse(im, t, y):
    # Sweep a pair of diagnostic pulses through a bed of fine vertical bars.
    x = np.arange(0, W, 8)
    p = x - (t*900 % 2400 - 160)
    amp = 7 + 7*np.sin(x*.01-t*2.4)**2
    for shift, strength in [(0, 113), (90, 16)]:
        amp += strength*np.exp(-((p-shift)/41)**2)
    glow = np.zeros((H//4, W//4), np.uint8)
    for xx, a in zip(x, amp):
        line(im, (xx,y-a), (xx,y+a), (248, 92, 110), 2)
        cv.line(glow, (xx//4, round((y-a)/4)), (xx//4, round((y+a)/4)), 255, 2)
    bloom = cv.resize(cv.GaussianBlur(glow, (0,0), 7), (W,H))
    im[:,:,0] = cv.addWeighted(im[:,:,0], 1, bloom, .55, 0)


@lru_cache(4)
def screen(src, i):
    pic = cv.imread(str(OUT / f"{src}-{i:02d}.png"))
    if pic is None:
        raise FileNotFoundError(src)
    return cv.cvtColor(pic, cv.COLOR_BGR2RGB)


def panel(im, img, cx, cy, width, skew=0, outline=(88,64,71)):
    # A perspective camera on the original lossless screen recording.
    h, w = img.shape[:2]
    a = width/2
    b = a*h/w
    src = np.float32([[0,0],[w,0],[w,h],[0,h]])
    xy = np.float32([[cx-a,cy-b*(1-skew)], [cx+a,cy-b*(1+skew)],
                     [cx+a,cy+b*(1+skew)], [cx-a,cy+b*(1-skew)]])
    cv.warpPerspective(img, cv.getPerspectiveTransform(src, xy), (W,H), dst=im,
                       flags=cv.INTER_LINEAR, borderMode=cv.BORDER_TRANSPARENT)
    cv.polylines(im, [np.int32(xy)], True, outline, 2, cv.LINE_AA)


def logo(im, f, end):
    s = arrive(f/15)
    y = 358 + 82*(1-s)
    mask = lettering("blood_storm", 212, FACE, 0)
    x = (W-195-mask.shape[1])/2
    drop(im, x+78, y+108, 212, 1 if end else arrive(f/21), True)
    tint(im, mask, x+195, y, WHITE, s)
    if end:
        mono(im, "github.com/mcgillij/bs", 960, 697, 44, WHITE, 2, True, ease((f-10)/10))
    else:
        mono(im, "LINUX SYSTEM MONITOR", 960, 660, 32, WHITE, 9, True, ease((f-9)/10))


def command(im, f, tui):
    cmd = "./bs --tui" if tui else "./bs"
    speed = 3 if tui else 4
    shown = cmd[:max(0, (f-2)//speed)]
    size = 134
    x = (W-lettering(cmd, size, MONO, 0).shape[1]-120)/2
    mono(im, ">", x, 494, size, RED, 0)
    dx = mono(im, shown, x+119, 468, size, WHITE, 0) if shown else 0
    if not tui or f < 40 or f > 48:
        x0 = round(x+125+dx)
        cv.rectangle(im, (x0,457), (x0+38,600), RED, -1)


def split_title(im, f, label, top, bottom, color):
    p = arrive(f/14)
    q = arrive((f-3)/15)
    line(im, (104,316), (104+92*p,316), color, 6)
    mono(im, label, 104, 350, 26, color, 4, alpha=p)
    text(im, top, 100, 433+50*(1-p), 128, WHITE, alpha=p)
    text(im, bottom, 100, 595+50*(1-q), 128, color, alpha=q)


def shot(name, f, length, at):
    t = (at+f)/FPS
    u = f/length
    if name in ("pulse", "signature"):
        end = name == "signature"
        im = stage(t, power=1, horizon=690)
        r = arrive((f-7)/17)
        pulse(im, f/FPS, round(540+(355 if end else 300)*r))
        if f >= 8:
            logo(im, f-8, end)
    elif name in ("desktop", "command"):
        im = stage(t, power=.26)
        command(im, f, name == "command")
    elif name == "dashboard":
        im = stage(t)
        p = arrive(f/25)
        panel(im, screen("desktop", 1+f//30), 960, 540+150*(1-p),
              1420+220*p+92*u, -.10*(1-p))
    elif name == "threads":
        im = stage(t, power=.76)
        # Track the busiest four rows at full scale.
        pic = screen("desktop", 4+f//30)[838:1468,38:1190]
        panel(im, pic, 1290-36*u, 548, 1170-57*u, -.12+.07*u)
        split_title(im, f, "PER-CPU HISTORY", "Every", "thread.", RED)
    elif name in ("graphics", "storage"):
        gpu = name == "graphics"
        color = LILAC if gpu else MINT
        im = stage(t, color, .77)
        pic = screen("desktop", (9 if gpu else 12)+f//30)
        cards = [pic[584:942,38:1358],pic[584:942,1378:2700]] if gpu else [
                 pic[206:566,1378:2700],pic[962:1322,38:1358]]
        for j, card in enumerate(cards):
            p = arrive((f-4*j)/15)
            panel(im, card, 1270+500*(1-p), 357+365*j, 1114+44*u, -.028*(1-u), (55,47,60))
        if gpu:
            split_title(im, f, "GRAPHICS", "GPU load.", "VRAM.", color)
        else:
            split_title(im, f, "MEMORY + STORAGE", "RAM.", "Disk I/O.", color)
    elif name == "tray":
        im = stage(t, power=.64, horizon=715)
        load = .08+.81*ease(f/46)-.35*ease((f-47)/25)
        drop(im, 1410, 520, 570, load)
        split_title(im, f, "SYSTEM TRAY", "CPU load", "in a drop.", RED)
        mono(im, f"{round(load*100)}%", 1410, 864, 50, WHITE, 3, True)
    elif name == "terminal":
        im = stage(t, power=.85)
        p = arrive(f/20)
        panel(im, screen("terminal", 1+f//30), 960, 540, 1550+210*p+70*u, .13*(1-p))
    elif name == "shortcuts":
        im = stage(t, MINT, power=.5)
        # Push into the footer and the storage rows as the keyboard takes over.
        pic = screen("terminal", 4+f//30)[666:1260, :]
        panel(im, pic, 960, 686, 1700+92*u, -.028*(1-u))
        text(im, "No desktop required.", 960, 200+68*(1-arrive(f/12)),
             128, WHITE, center=True, alpha=arrive(f/12))
    elif name == "pair":
        im = stage(t, power=.76)
        p = arrive(f/14)
        text(im, "One binary.", 960, 101+44*(1-p), 128, WHITE, center=True, alpha=p)
        panel(im, screen("desktop", 5+f//30), 502, 580, 838+35*u, -.07*(1-u))
        panel(im, screen("terminal", 6+f//30), 1418, 580, 838+35*u, .07*(1-u))
        mono(im, "./bs", 502, 899, 44, RED, 1, True)
        mono(im, "./bs --tui", 1418, 899, 44, RED, 1, True)
    else:
        raise ValueError(name)
    # A fast phosphor wipe from the cursor to each live view.
    if name in ("desktop", "command") and f >= length-5:
        w = int(W*ease((f-length+5)/6))
        im[:,:w] = RED
    if name in ("dashboard", "terminal") and f < 5:
        im[:,int(W*ease((f+1)/5)):] = RED
    a = (f*17)%64
    b = (f*31)%64
    return cv.add(im, np.broadcast_to(GRAIN[a:a+H,b:b+W,None], im.shape).copy(), dtype=cv.CV_8U)


def render(clip):
    name = clip["id"]
    n = clip["duration"]
    cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pixel_format","rgb24",
           "-s",f"{W}x{H}","-r",str(FPS),"-i","-","-an","-vf",
           "scale=out_color_matrix=bt709,format=yuv420p","-color_primaries","bt709",
           "-colorspace","bt709","-color_trc","bt709","-c:v","libx264","-crf","12",
           "-threads","4","-preset","veryfast","-g","30",str(OUT/CUT["media"][name])]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for f in range(n):
            proc.stdin.write(shot(name, f, n, clip["at"]))
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(name)
    print(name, n, flush=True)


if __name__ == "__main__":
    clips = CUT["clips"]
    if "--proof" in sys.argv:
        previews = []
        for c in clips:
            frame = shot(c["id"], int(.7*c["duration"]), c["duration"], c["at"])
            previews.append(cv.resize(frame, (512,288), interpolation=cv.INTER_AREA))
        previews.append(np.zeros_like(previews[0]))
        proof = np.vstack([np.hstack(previews[i:i+3]) for i in range(0,12,3)])
        cv.imwrite("out/proof.jpg", cv.cvtColor(proof,cv.COLOR_RGB2BGR))
    else:
        with ProcessPoolExecutor(int(os.getenv("JOBS", "4"))) as pool:
            list(pool.map(render, [c for c in clips if len(sys.argv)==1 or c["id"] in sys.argv]))

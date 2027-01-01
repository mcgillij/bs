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
AMBER = (255, 202, 80)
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


@lru_cache(512)
def lettering(words, size, face, tracking):
    font = ImageFont.truetype(str(OUT / f"{face}.ttf"), size)
    buf = Image.new("L", (int(sum(font.getlength(c) + tracking for c in words)) + size*2 + 4, size*2))
    pen = ImageDraw.Draw(buf)
    x = size // 2
    for c in words:
        pen.text((round(x), size), c, font=font, fill=255, anchor="ls")
        x += font.getlength(c) + tracking
    box = buf.getbbox()
    if box is None:
        return np.zeros((1, 1), np.uint8)
    return np.asarray(buf.crop(box))


@lru_cache(512)
def text_width(words, size, face, tracking=0):
    font = ImageFont.truetype(str(OUT / f"{face}.ttf"), size)
    if not words:
        return 0
    return sum(font.getlength(c) + tracking for c in words)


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
    if not words or alpha <= 0:
        return 0
    mask = lettering(words, size, face, track)
    if center:
        x -= mask.shape[1]/2
    tint(im, mask, x, y, color, alpha)
    return mask.shape[1]


def soft_text(im, words, cx, y, size, color=WHITE, face=MONO, track=0, alpha=1):
    if not words or alpha <= 0:
        return
    mask = lettering(words, size, face, track)
    x = int(round(cx - mask.shape[1]/2))
    pad = 12
    sm = np.zeros((mask.shape[0]+2*pad, mask.shape[1]+2*pad), np.uint8)
    sm[pad:pad+mask.shape[0], pad:pad+mask.shape[1]] = mask
    sh = cv.GaussianBlur(sm, (0, 0), 5)
    tint(im, sh, x-pad, y-pad, (0, 0, 0), alpha*.9)
    tint(im, mask, x, y, color, alpha)


def mono(im, words, x, y, size=26, color=ASH, track=3, center=False, alpha=1):
    return text(im, words, x, y, size, color, MONO, track, center, alpha)


def rtext(im, words, x, y, size=26, color=ASH, face=MONO, track=3, alpha=1):
    w = text_width(words, size, face, track)
    return text(im, words, x - w, y, size, color, face, track, False, alpha)


def rmono(im, words, x, y, size=26, color=ASH, track=3, alpha=1):
    return rtext(im, words, x, y, size, color, MONO, track, alpha)


def parts(im, seq, x, y, size=26, face=MONO, track=0, alpha=1):
    for words, color in seq:
        text(im, words, x, y, size, color, face, track, False, alpha)
        x += text_width(words, size, face, track)


def line(im, a, b, rgb, thickness=1):
    cv.line(im, tuple(map(round, a)), tuple(map(round, b)), rgb, thickness, cv.LINE_AA)


def rect(im, x0, y0, x1, y1, fill=None, outline=None, thickness=2, alpha=1.0):
    x0, y0, x1, y1 = map(round, (x0, y0, x1, y1))
    if x1 <= x0 or y1 <= y0:
        return
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x1), min(H, y1)
    if cx0 >= cx1 or cy0 >= cy1 or alpha <= 0:
        return
    if fill is not None:
        roi = im[cy0:cy1, cx0:cx1]
        if alpha >= .999:
            roi[:] = fill
        else:
            blend = roi.astype(np.float32)*(1-alpha) + np.array(fill, np.float32)*alpha
            roi[:] = np.clip(blend, 0, 255).astype(np.uint8)
    if outline is not None:
        if alpha >= .999:
            cv.rectangle(im, (x0, y0), (x1-1, y1-1), outline, thickness, cv.LINE_AA)
        else:
            mask = np.zeros((cy1-cy0, cx1-cx0), np.uint8)
            cv.rectangle(mask, (x0-cx0, y0-cy0), (x1-1-cx0, y1-1-cy0), 255, thickness)
            roi = im[cy0:cy1, cx0:cx1].astype(np.float32)
            a = mask[..., None].astype(np.float32)*(alpha/255.)
            roi[:] = roi*(1-a) + np.array(outline, np.float32)*a
            im[cy0:cy1, cx0:cx1] = np.clip(roi, 0, 255).astype(np.uint8)


def fill_poly(im, pts, color=(0, 0, 0), alpha=1.0):
    if alpha <= 0:
        return
    pts = np.int32(np.round(pts))
    x0 = max(0, int(pts[:, 0].min()) - 2)
    x1 = min(W, int(pts[:, 0].max()) + 3)
    y0 = max(0, int(pts[:, 1].min()) - 2)
    y1 = min(H, int(pts[:, 1].max()) + 3)
    if x1 <= x0 or y1 <= y0:
        return
    mask = np.zeros((y1-y0, x1-x0), np.uint8)
    cv.fillPoly(mask, [pts - np.array([x0, y0])], 255)
    roi = im[y0:y1, x0:x1].astype(np.float32)
    a = mask[..., None].astype(np.float32)*(alpha/255.)
    roi[:] = roi*(1-a) + np.array(color, np.float32)*a
    im[y0:y1, x0:x1] = np.clip(roi, 0, 255).astype(np.uint8)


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
    im[GY[:, None], GX] = (42, 32, 37)
    # A travelling line of light runs over the crest of the surface.
    haze = np.zeros((H//4, W//4, 3), np.uint8)
    key = np.array(hue, np.float32)
    for x, y, speed, seed in dust:
        px = int((x*W + (speed+.2)*t*46) % W)
        py = round((y-.5)*H*.83 + horizon + 58*math.sin(t*1.4 + x*8))
        if 0 <= py < H:
            value = power * (.08 + .72*seed**3)*(.7+.3*math.sin(t*4+35*y))
            cv.circle(im, (px, py), int(speed*1.26), tuple(map(float, key*value)), -1, cv.LINE_AA)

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
    return cv.addWeighted(im, 1, cv.resize(cv.GaussianBlur(haze, (0, 0), 5), (W, H)), .74, 0)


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
        line(im, (xx, y-a), (xx, y+a), (248, 92, 110), 2)
        cv.line(glow, (xx//4, round((y-a)/4)), (xx//4, round((y+a)/4)), 255, 2)
    bloom = cv.resize(cv.GaussianBlur(glow, (0, 0), 7), (W, H))
    im[:, :, 0] = cv.addWeighted(im[:, :, 0], 1, bloom, .55, 0)


@lru_cache(12)
def screen(src, i):
    pic = cv.imread(str(OUT / f"{src}-{i:02d}.png"))
    if pic is None:
        raise FileNotFoundError(src)
    return cv.cvtColor(pic, cv.COLOR_BGR2RGB)


@lru_cache(16)
def resized(src, i, width):
    img = screen(src, i)
    height = round(width * img.shape[0] / img.shape[1])
    return cv.resize(img, (width, height), interpolation=cv.INTER_AREA)


def panel(im, img, cx, cy, width, skew=0, outline=(88, 64, 71), shadow=True):
    # A perspective camera on the original lossless screen recording.
    h, w = img.shape[:2]
    a = width/2
    b = a*h/w
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    xy = np.float32([[cx-a, cy-b*(1-skew)], [cx+a, cy-b*(1+skew)],
                     [cx+a, cy+b*(1+skew)], [cx-a, cy+b*(1-skew)]])
    if shadow:
        fill_poly(im, xy + np.float32([0, 16]), (0, 0, 0), .5)
    cv.warpPerspective(img, cv.getPerspectiveTransform(src, xy), (W, H), dst=im,
                       flags=cv.INTER_LINEAR, borderMode=cv.BORDER_TRANSPARENT)
    cv.polylines(im, [np.int32(xy)], True, outline, 2, cv.LINE_AA)


def frame_index(f, length, first, count):
    return first + min(count - 1, int(f * count / max(1, length)))


def typed(cmd, f, start, end):
    if f < start:
        return ""
    if f >= end:
        return cmd
    span = max(1, end - start)
    n = 1 + int((f - start) / max(1, span - 1) * (len(cmd) - 1))
    return cmd[:max(1, min(len(cmd), n))]


def kicker(im, label, x, y, color=RED, alpha=1, track=4):
    if alpha <= 0:
        return
    line(im, (x, y), (x + 92*arrive(alpha), y), color, 6)
    mono(im, label, x, y+34, 26, color, track, alpha=alpha)


def title_block(im, f, label, entries, x=104, y=316, color=RED):
    p = arrive(f/14)
    line(im, (x, y), (x + 92*p, y), color, 6)
    mono(im, label, x, y+34, 26, color, 4, alpha=p)
    cy = y + 117
    for words, size, col, delay in entries:
        q = arrive((f-delay)/15)
        text(im, words, x-4, cy + 44*(1-q), size, col, alpha=q)
        cy += round(size*1.27)
    return p


def logo(im, f, end=False):
    s = arrive(f/16)
    mask = lettering("blood_storm", 212, FACE, 0)
    x = (W-195-mask.shape[1])/2
    if end:
        y = 262 + 66*(1-s)
        drop(im, x+78, y+108, 212, .12 + .88*arrive(f/22), True)
        tint(im, mask, x+195, y, WHITE, s)
        return
    y = 336 + 72*(1-s)
    drop(im, x+78, y+108, 212, arrive((f-2)/21), True)
    tint(im, mask, x+195, y, WHITE, s)


def shot(name, f, length, at):
    t = (at+f)/FPS
    u = f/length
    if name == "pulse":
        im = stage(t, power=1, horizon=700)
        r = arrive((f-4)/16)
        pulse(im, f/FPS, round(542 + 330*r))
        if f >= 4:
            logo(im, f-4)
        q = arrive((f-13)/12)
        if q > 0:
            soft_text(im, "LINUX SYSTEM MONITOR", 960, 654+14*(1-q), 32, WHITE, MONO, 9, q)
            soft_text(im, "v0.0.3  ·  BLOOD 0.0.30", 960, 712+10*(1-q), 24, ASH, MONO, 4, q*.95)
    elif name == "cli":
        im = stage(t, power=.38, horizon=770)
        p = arrive(f/10)
        kicker(im, "CLI / NEW IN 0.0.3", 104, 56, RED, p)
        rmono(im, "blood_storm 0.0.3", 1816, 88, 24, ASH, 3, alpha=p)
        # Terminal window
        x0, x1, y0, y1 = 150, 1770, 170, 870
        rect(im, x0+12, y0+16, x1+12, y1+16, fill=(0, 0, 0), alpha=.48)
        rect(im, x0, y0, x1, y1, fill=(14, 11, 15), alpha=.94)
        rect(im, x0, y0, x0+48, y0+58, fill=(25, 18, 22), alpha=.98)
        rect(im, x0, y0, x1, y0+58, fill=(25, 18, 22), alpha=.94)
        line(im, (x0+2, y0+58), (x1-2, y0+58), (74, 50, 57), 2)
        for j, col in enumerate((RED, AMBER, MINT)):
            cv.circle(im, (x0+34+28*j, y0+29), 7, col, -1, cv.LINE_AA)
        mono(im, "bs 0.0.3 — shell", x0+126, y0+19, 24, ASH, 2)
        rect(im, x0, y0, x1, y1, outline=(96, 66, 74), thickness=2)
        px = x0 + 58
        # Row 1: ./bs --help
        if f >= 0:
            r1 = 0
            a0 = arrive((f-r1)/4)
            text(im, "$", px, 264, 44, RED, MONO, 0, alpha=a0)
            cmd1 = "./bs --help"
            shown1 = typed(cmd1, f, 0, 10)
            cx = px + text_width("$ ", 44, MONO, 0)
            if shown1:
                text(im, shown1, cx, 264, 44, WHITE, MONO, 0, alpha=a0)
            if f < 10:
                curx = cx + text_width(shown1, 44, MONO, 0) + 4
                rect(im, curx, 260, curx+18, 304, fill=RED, alpha=.9)
            else:
                o1 = arrive((f-10)/8)
                text(im, "usage: bs [OPTIONS]", px, 326+8*(1-o1), 34, WHITE, MONO, 0, alpha=o1)
                text(im, "--tui   --no-tray   --no-tray-metrics   --bench   --help   --version",
                     px, 374+8*(1-o1), 24, ASH, MONO, 0, alpha=o1)
                rmono(im, "usage + shortcuts", x1-42, 330, 22, MINT, 2, alpha=o1)
        line(im, (x0+46, 426), (x1-46, 426), (52, 38, 44), 1)
        # Row 2: ./bs --version
        if f >= 9:
            a1 = arrive((f-9)/4)
            text(im, "$", px, 458, 44, RED, MONO, 0, alpha=a1)
            cmd2 = "./bs --version"
            shown2 = typed(cmd2, f, 9, 21)
            cx = px + text_width("$ ", 44, MONO, 0)
            if shown2:
                text(im, shown2, cx, 458, 44, WHITE, MONO, 0, alpha=a1)
            if 9 <= f < 21:
                curx = cx + text_width(shown2, 44, MONO, 0) + 4
                rect(im, curx, 454, curx+18, 498, fill=RED, alpha=.9)
            elif f >= 21:
                o2 = arrive((f-21)/8)
                parts(im, [("blood_storm ", WHITE), ("0.0.3", MINT)],
                      px, 520+8*(1-o2), 44, MONO, 0, alpha=o2)
                rmono(im, "prints version", x1-42, 532, 22, MINT, 2, alpha=o2)
        line(im, (x0+46, 592), (x1-46, 592), (52, 38, 44), 1)
        # Row 3: ./bs --bogus error
        if f >= 20:
            a2 = arrive((f-20)/4)
            text(im, "$", px, 626, 44, RED, MONO, 0, alpha=a2)
            cmd3 = "./bs --bogus"
            shown3 = typed(cmd3, f, 20, 32)
            cx = px + text_width("$ ", 44, MONO, 0)
            if shown3:
                text(im, shown3, cx, 626, 44, WHITE, MONO, 0, alpha=a2)
            if 20 <= f < 32:
                curx = cx + text_width(shown3, 44, MONO, 0) + 4
                rect(im, curx, 622, curx+18, 666, fill=RED, alpha=.9)
            elif f >= 32:
                o3 = arrive((f-32)/8)
                text(im, "error: unknown argument: --bogus", px, 688+8*(1-o3), 34, RED, MONO, 0, alpha=o3)
                text(im, "prints usage to stderr · exits 2", px, 742+8*(1-o3), 24, ASH, MONO, 0, alpha=o3)
                rmono(im, "exit 2", x1-42, 692, 24, RED, 2, alpha=o3)
    elif name == "dashboard":
        im = stage(t)
        p = arrive(f/15)
        q = arrive(f/9)
        kicker(im, "DESKTOP / DASHBOARD", 104, 50, RED, q)
        rmono(im, "v0.0.3  ·  LIVE HISTORY", 1816, 86, 24, ASH, 3, alpha=q)
        idx = frame_index(f, length, 1, 8)
        w = 1460 + 80*p + 20*u
        panel(im, screen("desktop", idx), 960, 590 + 60*(1-p), w,
              -.08*(1-p), (104, 60, 68))
    elif name == "threads":
        im = stage(t, power=.72, horizon=680)
        title_block(im, f, "PER-CPU HISTORY",
                    [("Every", 128, WHITE, 0), ("thread.", 128, RED, 4)], color=RED)
        q = arrive((f-18)/12)
        mono(im, "60 SAMPLES PER CORE", 104, 744, 26, ASH, 3, alpha=q)
        p = arrive(f/15)
        idx = frame_index(f, length, 1, 8)
        pic = screen("desktop", idx)
        crop = pic[846:1470, 36:1432]
        panel(im, crop, 1300 + 90*(1-p), 545, 1080 + 40*p + 20*u,
              -.09*(1-p), (104, 60, 68))
    elif name == "pause":
        im = stage(t, power=.55, horizon=710)
        p = arrive(f/12)
        kicker(im, "PAUSE / RESUME", 104, 56, AMBER, p)
        t2 = arrive((f-3)/14)
        text(im, "Pause.", 100, 128+34*(1-t2), 96, WHITE, alpha=t2)
        w1 = text_width("Pause.", 96, FACE, 0)
        text(im, "History stays.", 100+w1+32, 128+34*(1-t2), 96, AMBER, alpha=t2)
        rmono(im, "60 SAMPLES STAY IN VIEW", 1816, 166, 26, ASH, 3, alpha=arrive((f-16)/12))
        a = arrive(f/15)
        pic = screen("paused", frame_index(f, length, 1, 4))
        crop = pic[36:1500, 36:2724]
        panel(im, crop, 960, 640 + 90*(1-a), 1320 + 50*a + 20*u,
              -.05*(1-a), (150, 112, 58))
    elif name == "graphics":
        im = stage(t, LILAC, power=.72, horizon=680)
        title_block(im, f, "GRAPHICS",
                    [("GPU load.", 128, WHITE, 0), ("VRAM.", 128, LILAC, 3)], color=LILAC)
        q = arrive((f-12)/12)
        mono(im, "SENSOR READOUTS · GPU 0", 104, 736, 22, LILAC, 3, alpha=q)
        readouts = [("VRAM", "0.1 / 31.9 GiB"), ("TEMP", "28 °C"),
                    ("POWER", "16 W"), ("FAN", "1073 RPM")]
        for j, (k, val) in enumerate(readouts):
            yy = 778 + j*33
            mono(im, k, 104, yy+10*(1-q), 25, ASH, 2, alpha=q)
            mono(im, val, 250, yy+10*(1-q), 25, WHITE, 1, alpha=q)
        idx = (9, 10, 11, 13)[min(3, int(f * 4 / length))]
        pic = screen("desktop", idx)
        cards = [pic[588:939, 41:1354], pic[588:939, 1381:2694]]
        for j, card in enumerate(cards):
            pp = arrive((f-2-5*j)/15)
            panel(im, card, 1300 + 70*(1-pp), (354 if j == 0 else 700),
                  1080 + 40*pp + 25*u, -.03*(1-u), (88, 67, 108))
    elif name == "storage":
        im = stage(t, MINT, power=.68, horizon=690)
        title_block(im, f, "MEMORY + STORAGE",
                    [("RAM.", 128, WHITE, 0), ("Disk I/O.", 128, MINT, 4)], color=MINT)
        q = arrive((f-13)/12)
        mono(im, "DISK THROUGHPUT", 104, 732, 22, MINT, 3, alpha=q)
        text(im, "GiB/s", 100, 756+12*(1-q), 86, MINT, alpha=q)
        mono(im, "ABOVE 1024 MiB/s", 330, 782+8*(1-q), 24, ASH, 3, alpha=q)
        mono(im, "Read / Write auto-format", 330, 818+8*(1-q), 24, WHITE, 1, alpha=q)
        idx = frame_index(f, length, 9, 6)
        pic = screen("desktop", idx)
        cards = [pic[211:562, 1381:2694], pic[965:1316, 41:1354]]
        for j, card in enumerate(cards):
            pp = arrive((f-2-5*j)/15)
            panel(im, card, 1300 + 70*(1-pp), (354 if j == 0 else 700),
                  1080 + 40*pp + 25*u, -.03*(1-u), (74, 140, 116))
    elif name == "tray":
        im = stage(t, RED, power=.64, horizon=740)
        title_block(im, f, "SYSTEM TRAY",
                    [("Refresh", 112, WHITE, 0), ("now.", 112, RED, 4)], color=RED)
        # Hidden sampling floor card
        b = arrive((f-8)/14)
        bx0, by0, bx1, by1 = 104, 700, 640, 884
        rect(im, bx0+10, by0+12, bx1+10, by1+12, fill=(0, 0, 0), alpha=.38*b)
        rect(im, bx0, by0, bx1, by1, fill=(24, 14, 17), alpha=.74*b, outline=(130, 66, 76), thickness=2)
        mono(im, "HIDDEN TO TRAY", bx0+26, by0+20, 22, RED, 3, alpha=b)
        text(im, "10 s", bx0+22, by0+50+10*(1-b), 66, WHITE, alpha=b)
        mono(im, "between samples while hidden", bx0+26, by0+124, 23, ASH, 1, alpha=b)
        # Tray drop
        a = arrive((f-2)/14)
        load = .20 + .52*ease(f/34) + .015*math.sin(f*.25)
        drop(im, 890, 470 + 70*(1-a), 440, load)
        pct = round(load*100)
        mono(im, f"{pct}%", 890, 712+10*(1-a), 46, WHITE, 3, True, a)
        mono(im, "CPU LOAD", 890, 770+10*(1-a), 22, ASH, 4, True, a)
        # Tray menu card
        m = arrive((f-2)/16)
        mx0, mx1 = 1140 + 150*(1-m), 1750 + 150*(1-m)
        my0, my1 = 200, 800
        rect(im, mx0+12, my0+16, mx1+12, my1+16, fill=(0, 0, 0), alpha=.48*m)
        rect(im, mx0, my0, mx1, my1, fill=(16, 13, 16), alpha=.94*m)
        rect(im, mx0, my0, mx1, my0+64, fill=(25, 18, 22), alpha=.95*m)
        line(im, (mx0+2, my0+64), (mx1-2, my0+64), (74, 50, 57), 2)
        mono(im, "blood_storm", mx0+26, my0+21, 27, WHITE, 1, alpha=m)
        rmono(im, "0.0.3", mx1-26, my0+23, 22, ASH, 2, alpha=m)
        rect(im, mx0, my0, mx1, my1, outline=(102, 66, 74), thickness=2, alpha=m)
        items = ["Hide blood_storm", "Pause", "Refresh now",
                 "Refresh: 1s → 2s", "Quit blood_storm"]
        for j, label in enumerate(items):
            ry = my0 + 88 + j*86
            if j == 2:
                hi = arrive((f-18)/10)
                rect(im, mx0+12, ry+4, mx1-12, ry+82, fill=(152, 22, 38), alpha=.48*hi*m)
                rect(im, mx0+12, ry+4, mx0+19, ry+82, fill=RED, alpha=.95*hi*m)
                if hi > 0:
                    rect(im, mx1-104, ry+29, mx1-28, ry+59, outline=RED, thickness=2, alpha=hi*m)
                    mono(im, "NEW", mx1-66, ry+34, 20, WHITE, 1, True, hi*m)
            color = ASH if j == 3 else WHITE
            mono(im, label, mx0+32, ry+27, 30, color, 1, alpha=m)
        mono(im, "Right-click the drop", mx0+26, my1-40, 21, ASH, 1, alpha=m)
    elif name == "command":
        im = stage(t, power=.30, horizon=660)
        p = arrive(f/8)
        mono(im, "TERMINAL MODE", 960, 360, 26, RED, 6, True, p)
        cmd = "./bs --tui"
        size = 126
        shown = typed(cmd, f, 2, 20)
        total = lettering(cmd, size, MONO, 0).shape[1]
        x = (W - total - 120)/2
        mono(im, ">", x, 494, size, RED, 0, alpha=p)
        if shown:
            mono(im, shown, x+119, 468, size, WHITE, 0, alpha=p)
        dx = lettering(shown, size, MONO, 0).shape[1] if shown else 0
        cx = round(x + 125 + dx)
        rect(im, cx, 457, cx+38, 600, fill=RED, alpha=.95*p)
    elif name == "terminal":
        im = stage(t, power=.58, horizon=770)
        p = arrive(f/14)
        mono(im, "TERMINAL VIEW", 960, 54, 26, RED, 6, True, arrive(f/10))
        text(im, "No desktop required.", 960, 96+36*(1-p), 104, WHITE, center=True, alpha=p)
        q = arrive((f-3)/18)
        ww = 1460
        th = round(ww * 1272 / 2784)
        x0 = (W - ww)//2
        y0 = round(246 + 70*(1-q))
        chrome = 58
        rect(im, x0+10, y0+14, x0+ww+10, y0+chrome+th+14, fill=(0, 0, 0), alpha=.45)
        img = resized("terminal", frame_index(f, length, 1, 8), ww)
        im[y0+chrome:y0+chrome+th, x0:x0+ww] = img
        rect(im, x0, y0, x0+ww, y0+chrome, fill=(25, 18, 23), alpha=1)
        for j, col in enumerate((RED, AMBER, MINT)):
            cv.circle(im, (x0+30+26*j, y0+chrome//2), 7, col, -1, cv.LINE_AA)
        title = "blood_storm · Dashboard · LIVE · CPU 3.1%"
        tw = text_width(title, 26, MONO, 1)
        mono(im, title, 960 - tw/2, y0+17, 26, WHITE, 1, alpha=q)
        rmono(im, "DYNAMIC TITLE", x0+ww-24, y0+20, 20, MINT, 3, alpha=q)
        rect(im, x0, y0, x0+ww, y0+chrome+th, outline=(96, 66, 74), thickness=2)
        q2 = arrive((f-16)/16)
        mono(im, "Title updates with page, mode, and CPU.", 960,
             994+10*(1-q2), 25, ASH, 2, True, q2)
    elif name == "keys":
        im = stage(t, power=.40, horizon=790)
        p = arrive(f/12)
        mono(im, "NEW DESKTOP SHORTCUTS", 960, 112, 28, RED, 6, True, p)
        text(im, "Press a key.", 960, 172+30*(1-arrive(f/14)), 116, WHITE,
             center=True, alpha=arrive(f/14))
        keys = [("p", "Pause / Resume", RED), ("r", "Cycle rate", MINT),
                ("v", "Dashboard / Overview", LILAC)]
        for j, (key, label, col) in enumerate(keys):
            cx = 420 + 540*j
            a = arrive((f-3-7*j)/13)
            if a <= 0:
                continue
            press = max(0, 1 - abs(f-(19+13*j))/5)
            size = 208 - 6*press
            off = 10*press
            cy = 520 + 56*(1-a) + off
            rect(im, cx-size/2+4, cy-size/2+18, cx+size/2+4, cy+size/2+18,
                 fill=(0, 0, 0), alpha=.42*a)
            rect(im, cx-size/2, cy-size/2+12, cx+size/2, cy+size/2+12,
                 fill=(38, 26, 31), alpha=.96*a, outline=col, thickness=2)
            rect(im, cx-size/2, cy-size/2, cx+size/2, cy+size/2,
                 fill=(23, 17, 21), alpha=.96*a, outline=col, thickness=4)
            mask = lettering(key, 122, MONO, 0)
            tint(im, mask, cx - mask.shape[1]/2, cy - mask.shape[0]/2 - 2, WHITE, a)
            lb = arrive((f-8-7*j)/12)
            text(im, label, cx, 672+12*(1-lb), 44, WHITE, center=True, alpha=lb)
            line(im, (cx-24*lb, 732), (cx+24*lb, 732), col, 4)
        mono(im, "Try them in the desktop window.", 960, 820, 24, ASH, 2, True,
             arrive((f-24)/14))
    elif name == "pair":
        im = stage(t, power=.65, horizon=740)
        p = arrive(f/13)
        mono(im, "ONE EXECUTABLE", 960, 56, 26, RED, 6, True, p)
        text(im, "One binary.", 960, 96+34*(1-arrive(f/14)), 120, WHITE,
             center=True, alpha=arrive(f/14))
        a = arrive(f/15)
        b = arrive((f-4)/16)
        idx = frame_index(f, length, 1, 8)
        panel(im, screen("desktop", idx), 460-150*(1-a), 562,
              780+10*u, -.06*(1-a), (104, 60, 68))
        panel(im, screen("terminal", idx), 1380+150*(1-b), 562,
              980+10*u, .06*(1-b), (96, 66, 74))
        lab = arrive((f-10)/12)
        mono(im, "./bs", 460, 842+10*(1-lab), 40, RED, 1, True, lab)
        mono(im, "./bs --tui", 1380, 842+10*(1-lab), 40, RED, 1, True, lab)
        mono(im, "DESKTOP", 460, 898, 22, ASH, 4, True, lab)
        mono(im, "TERMINAL", 1380, 898, 22, ASH, 4, True, lab)
    elif name == "signature":
        im = stage(t, power=.95, horizon=780)
        r = arrive((f-4)/20)
        pulse(im, f/FPS, round(590 + 320*r))
        logo(im, f, end=True)
        p1 = arrive((f-22)/16)
        p2 = arrive((f-30)/16)
        p3 = arrive((f-40)/18)
        if p1 > 0:
            line(im, (960-46*p1, 520), (960+46*p1, 520), RED, 4)
            mono(im, "v0.0.3  ·  BLOOD 0.0.30", 960, 552+12*(1-p1), 28,
                 WHITE, 4, True, p1)
        if p2 > 0:
            mono(im, "CLI · Refresh now · Pause/resume · Shortcuts · Dynamic title",
                 960, 604+10*(1-p2), 24, ASH, 2, True, p2)
        if p3 > 0:
            mono(im, "github.com/mcgillij/bs", 960, 710+12*(1-p3), 44,
                 WHITE, 2, True, p3)
    else:
        raise ValueError(name)
    a = (f*17) % 64
    b = (f*31) % 64
    im = cv.add(im, np.broadcast_to(GRAIN[a:a+H, b:b+W, None], im.shape).copy(),
                dtype=cv.CV_8U)
    if name == "signature" and f > 150:
        fade = 1 - ease((f-150)/29)
        if fade <= 0:
            return np.zeros_like(im)
        im = cv.convertScaleAbs(im, alpha=fade)
    return im


def render(clip):
    name = clip["id"]
    n = clip["duration"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-vf",
           "scale=out_color_matrix=bt709,format=yuv420p", "-color_primaries", "bt709",
           "-colorspace", "bt709", "-color_trc", "bt709", "-c:v", "libx264", "-crf", "12",
           "-threads", "4", "-preset", "veryfast", "-g", "30", str(OUT/CUT["media"][name])]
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
        cols = 4
        previews = []
        for c in clips:
            frame = shot(c["id"], min(c["duration"]-1, int(.7*c["duration"])),
                         c["duration"], c["at"])
            previews.append(cv.resize(frame, (480, 270), interpolation=cv.INTER_AREA))
        while len(previews) % cols:
            previews.append(np.zeros_like(previews[0]))
        rows = [np.hstack(previews[i:i+cols]) for i in range(0, len(previews), cols)]
        proof = np.vstack(rows)
        cv.imwrite("out/proof.jpg", cv.cvtColor(proof, cv.COLOR_RGB2BGR))
    else:
        with ProcessPoolExecutor(int(os.getenv("JOBS", "4"))) as pool:
            list(pool.map(render, [c for c in clips if len(sys.argv) == 1 or c["id"] in sys.argv]))

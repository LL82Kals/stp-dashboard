# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Les 11 configurations STP "dynamiques" (themes res/themes/STPD_1 a STPD_11).
# Chaque configuration = un fond fixe (background.png, dessine par tools/stp_build_dynamic.py) + des elements animes
# redessines a chaque image. La liaison USB est lente (environ 128 Ko/s) : seuls les petits carres qui changent sont
# envoyes, dans la limite d'un budget par image ; ce qui n'a pas pu partir passe en priorite a l'image suivante.
import math
import random
import time
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from library.stp_screens import Screen, _duotone, SOURCE, S, B, R, CY, BL, MG, VI, RD, GO, GR, WH, dim, clean
from library.stp_style import font

MV = (150, 90, 240)  # mauve du logo STP

NAMES = {1: "Orbes Jarvis", 2: "Aiguilles sur aurore", 3: "Anneaux tournants", 4: "Hyperespace", 5: "Mer réactive",
         6: "Réacteur", 7: "Radar", 8: "Égaliseur", 9: "Flux d'énergie", 10: "Pouls", 11: "Topographie"}

HOT = {"ct": 88, "gt": 80}  # temperature a partir de laquelle la valeur clignote en rouge


def pol(cx, cy, r, a):
    return cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))


def bez(p0, p1, p2, n=24):
    return [tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2))
            for t in (i / n for i in range(n + 1))]


def mean(v):
    return int(round((v["cpu"] + v["gpu"]) / 2))


# ====================================================================================================================
# Dessin des images animees (rapide : petits calques en double resolution, textes et points mis en cache)
# ====================================================================================================================
@lru_cache(maxsize=1024)
def _text_sprite(t, size, color, f, glow, sp):
    k = 3
    ft = font(f, int(size * k))
    w = sum(ft.getlength(c) for c in t) + sp * k * max(len(t) - 1, 0)
    pad = int(glow * k * 3) + 6
    W, H = int(w) + 2 * pad, int(size * k * 1.5) + 2 * pad
    W, H = W + (-W) % k, H + (-H) % k
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    x = pad
    for c in t:
        d.text((x, H / 2), c, font=ft, fill=255, anchor="lm")
        x += ft.getlength(c) + sp * k
    out = Image.new("RGBA", (W, H))
    for mask in ([m.filter(ImageFilter.GaussianBlur(glow * k))] if glow else []) + [m]:
        layer = Image.new("RGBA", (W, H), color + (255,))
        layer.putalpha(mask)
        out.alpha_composite(layer)
    return out.resize((W // k, H // k), Image.LANCZOS), pad / k, w / k


@lru_cache(maxsize=256)
def _dot_sprite(r4, color, glow, fx, fy):
    k, r = 4, r4 / 4
    n = int(r + glow) + 3
    m = Image.new("L", (2 * n * k, 2 * n * k), 0)
    c = (n + fx / 4) * k, (n + fy / 4) * k
    ImageDraw.Draw(m).ellipse([c[0] - r * k, c[1] - r * k, c[0] + r * k, c[1] + r * k], fill=255)
    out = Image.new("RGBA", m.size)
    for mask in ([m.filter(ImageFilter.GaussianBlur(glow * k * 0.45))] if glow else []) + [m]:
        layer = Image.new("RGBA", m.size, color + (255,))
        layer.putalpha(mask)
        out.alpha_composite(layer)
    return out.resize((2 * n, 2 * n), Image.BOX), n


class Frame:
    """Une image 480x320 en cours de dessin, par-dessus le fond fixe."""

    def __init__(self, background: Image.Image):
        self.im = background.copy()

    def paste(self, sprite, x, y):
        self.im.paste(sprite, (int(x), int(y)), sprite)

    def text(self, x, y, t, size, color=WH, f=B, anchor="m", glow=1.5, sp=0.0):
        sprite, pad, w = _text_sprite(clean(t), size, tuple(color), f, glow, sp)
        x -= {"l": 0, "m": w / 2, "r": w}[anchor]
        self.paste(sprite, round(x - pad), round(y - sprite.height / 2))

    def temp(self, x, y, v, key, size, color, t, suffix="°"):
        hot = v[key] >= HOT[key]
        if hot:
            color = RD if int(t * 2) % 2 == 0 else WH
        self.text(x, y, f"{v[key]}{suffix}", size, color)

    def dot(self, x, y, r, color, glow=4):
        qx, qy = int(round(x * 4)), int(round(y * 4))
        sprite, n = _dot_sprite(max(1, int(round(r * 4))), tuple(color), glow, qx % 4, qy % 4)
        self.paste(sprite, qx // 4 - n, qy // 4 - n)

    def shape(self, box, fn, color, alpha=255):
        """fn(draw, point, k) dessine un masque en double resolution, colore puis pose dans la zone box."""
        x0, y0 = max(int(box[0]) - 2, 0), max(int(box[1]) - 2, 0)
        x1, y1 = min(int(box[2]) + 3, 480), min(int(box[3]) + 3, 320)
        if x1 <= x0 or y1 <= y0:
            return
        m = Image.new("L", ((x1 - x0) * 2, (y1 - y0) * 2), 0)
        fn(ImageDraw.Draw(m), lambda x, y: ((x - x0) * 2, (y - y0) * 2), 2)
        m = m.resize((x1 - x0, y1 - y0), Image.BOX)
        if alpha < 255:
            m = m.point(lambda a: a * alpha // 255)
        self.im.paste(tuple(color), (x0, y0, x1, y1), m)

    def line(self, pts, color, w=1.0, alpha=255):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.shape((min(xs) - w, min(ys) - w, max(xs) + w, max(ys) + w), lambda d, p, k: d.line(
            [p(*q) for q in pts], fill=255, width=max(1, int(round(w * k))), joint="curve"), color, alpha)

    def poly(self, pts, color, alpha=255):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.shape((min(xs), min(ys), max(xs), max(ys)),
                   lambda d, p, k: d.polygon([p(*q) for q in pts], fill=255), color, alpha)

    def arcs(self, cx, cy, r, spans, color, w):
        """Plusieurs arcs d'un meme cercle, spans = [(debut, ouverture)] en degres."""
        def fn(d, p, k):
            for a, span in spans:
                d.arc([*p(cx - r, cy - r), *p(cx + r, cy + r)], a % 360, (a + span) % 360, fill=255,
                      width=max(1, int(round(w * k))))
        self.shape((cx - r, cy - r, cx + r, cy + r), fn, color)


class State:
    """Etat d'animation : temps, valeurs lissees (inertie des aiguilles), objets mobiles."""

    def __init__(self, values):
        self.t = 0.0
        self.v = values
        self.smooth = {k: float(values[k]) for k in ("cpu", "gpu", "ram", "ssd")}
        self.data = {}

    def step(self, values, dt):
        self.v = values
        self.t += dt
        a = 1 - math.exp(-dt * 3)
        for k in self.smooth:
            self.smooth[k] += (values[k] - self.smooth[k]) * a

    def load(self, key=None):
        return (self.smooth[key] if key else (self.smooth["cpu"] + self.smooth["gpu"]) / 2) / 100

    def phase(self, name, speed, dt):
        self.data[name] = self.data.get(name, 0.0) + speed * dt
        return self.data[name]


def clock(f, v, y=18):
    f.text(240, y, v["hour"], 20, WH, glow=2)
    f.text(240, y + 18, v["date_short"], 8, VI, R, glow=0, sp=3)


def big_date(f, v):
    f.text(240, 28, v["hour"], 32, WH, glow=2)
    f.text(240, 54, v["date_short"], 15, (255, 255, 255), R, glow=0, sp=1.5)


def a1(f, st, v, dt):  # orbes Jarvis
    for cx, key, tk, c, way in ((125, "cpu", "ct", CY, 1), (355, "gpu", "gt", MG, -1)):
        cy, load = 166, st.load(key)
        p = st.phase("a" + key, way * (14 + 70 * load), dt)
        f.arcs(cx, cy, 94, [(a + p, s) for a, s in ((-80, 58), (-8, 22), (30, 80), (130, 16), (158, 96))], c, 7)
        for a in (200, 318, 40):
            f.dot(*pol(cx, cy, 109, a - p * 1.6), 2.4, WH, 4)
        f.arcs(cx, cy, 70, [(a - p * 0.7, 96) for a in (15, 135, 255)], c, 2.5)
        for k in range(36):  # blocs allumes selon la charge
            if k % 9 < 6 and k < 36 * load:
                f.arcs(cx, cy, 80, [(k * 10 + 4, 6)], c, 4)
        f.text(cx, 156, f"{v[key]}%", 34)
        f.temp(cx, 202, v, tk, 15, c, st.t)
    clock(f, v)


def _needle(f, st, cx, cy, key, c, k_len):
    value = st.smooth[key]
    a = 135 + 2.7 * value
    prev = st.data.get("n" + key, value)
    st.data["n" + key] = prev + (value - prev) * 0.45
    back = 135 + 2.7 * st.data["n" + key]
    lag = max(min(a - back, 40), -40)
    if abs(lag) < 6:
        lag = 6
    for k in range(5, 0, -1):  # trainee
        f.poly([pol(cx, cy, 13, a - lag * k / 5), pol(cx, cy, k_len - 3, a - lag * k / 5),
                pol(cx, cy, k_len - 3, a - lag * (k - 1) / 5)], c, 110 - 18 * k)
    f.line([pol(cx, cy, -15, a), pol(cx, cy, k_len, a)], c, 3.5)
    f.dot(cx, cy, 9, WH, 3)


def _gauges(f, st, v, cy):
    for cx, key, tk, c in ((118, "cpu", "ct", CY), (362, "gpu", "gt", MV)):
        _needle(f, st, cx, cy, key, c, 89)
        f.text(cx, cy + 46, f"{v[key]}%", 26, glow=2)
        f.temp(cx, cy + 85, v, tk, 15, c, st.t)
    big_date(f, v)


def a2(f, st, v, dt):
    _gauges(f, st, v, 192)


def a11(f, st, v, dt):
    _gauges(f, st, v, 190)


def a3(f, st, v, dt):  # anneaux tournants : seules les extremites des arcs changent
    load = st.load()
    p = st.phase("p", 20 + 90 * load, dt)
    for r, starts, span, c, w, speed in ((112, (200, 20), 110, CY, 3, 1.0), (96, (300,), 220, MG, 6, -0.7),
                                         (78, (80, 220, 340), 70, VI, 3, 1.3), (62, (120,), 300, GR, 1.5, -1.0)):
        f.arcs(240, 194, r, [(a + p * speed, span) for a in starts], dim(c, 0.8), w)
        for a in starts:
            head = a + p * speed + (span if speed > 0 else 0)
            f.dot(*pol(240, 194, r - w / 2, head), max(w * 0.8, 2), WH, 4)
    f.text(240, 186, f"{mean(v)}%", 34)
    for x, key, tk, c in ((54, "cpu", "ct", CY), (426, "gpu", "gt", MG)):
        f.text(x, 135, f"{v[key]}%", 28)
        f.temp(x, 232, v, tk, 28, WH, st.t)
    big_date(f, v)


def a4(f, st, v, dt):  # hyperespace
    stars = st.data.setdefault("stars", [[random.uniform(0, 360), random.uniform(52, 280),
                                          random.choice((CY, BL, VI, WH, WH, MG))] for _ in range(52)])
    speed = 0.25 + 1.6 * st.load()
    for s in stars:
        s[1] += s[1] * speed * dt
        if s[1] > 285:
            s[0], s[1] = random.uniform(0, 360), random.uniform(50, 90)
        a, r, c = s
        p0, p1 = pol(240, 160, r, a), pol(240, 160, r * 1.14, a)
        # les etoiles passent derriere les boucliers et le bandeau du bas
        if any(math.hypot(p[0] - x, p[1] - 160) < 90 for p in (p0, p1) for x in (80, 400)) or p1[1] > 288 > p0[1] - 30:
            continue
        f.line([p0, p1], c, 0.8 + r / 200)
    for x, key, tk, c, side in ((80, "cpu", "ct", CY, -1), (400, "gpu", "gt", MG, 1)):
        for k in range(round(12 * st.load(key))):
            y, xx = 195 - k * 6.4, x + side * 70
            f.poly([(xx, y), (xx + side * 8, y - 3), (xx + side * 8, y + 1.5), (xx, y + 4.5)], c)
        f.text(x, 142, f"{v[key]}%", 38)
        f.temp(x, 196, v, tk, 18, c, st.t)
    f.text(240, 150, v["hour"], 22, glow=2)
    f.text(240, 177, v["short"], 8, CY, R, glow=0, sp=3)


@lru_cache(maxsize=1)
def _boat():
    """Voilier dessine une fois, dans un calque transparent 480x320."""
    s = Screen(Image.new("RGB", (480, 320)))
    s.im = Image.new("RGBA", s.im.size)
    main = bez((244, 100), (298, 146), (300, 205)) + bez((300, 205), (272, 200), (244, 207))
    jib = bez((237, 112), (212, 164), (178, 208)) + bez((178, 208), (212, 200), (237, 205))
    shade(s, main, (255, 245, 250), (255, 70, 180))
    shade(s, jib, (235, 255, 255), (30, 180, 240))
    for y, x1 in ((138, 268), (168, 287)):
        s.line(bez((244, y), ((244 + x1) / 2, y + 9), (x1, y + 5)), (200, 90, 170), 0.8)
    s.line([(240.5, 92), (240.5, 216)], (245, 240, 255), 2.2)
    poly(s, [(240, 91), (219, 96), (240, 103)], GO)
    hull = (bez((166, 212), (236, 223), (316, 208)) + bez((316, 208), (300, 233), (272, 240))
            + bez((272, 240), (236, 247), (205, 238)) + bez((205, 238), (182, 230), (166, 212)))
    shade(s, hull, (86, 98, 165), (12, 14, 40))
    s.line(bez((166, 212), (236, 223), (316, 208)), WH, 2, 2)
    s.line(bez((186, 226), (240, 235), (302, 221)), MG, 2.4, 2)
    return s.im.resize((480, 320), Image.LANCZOS).crop((140, 70, 340, 270))


@lru_cache(maxsize=64)
def _boat_at(angle):
    return _boat().rotate(angle, Image.BICUBIC, center=(100, 155))


def a5(f, st, v, dt):  # mer reactive
    load = st.load()
    p = st.phase("p", 0.4 + 1.4 * load, dt)
    k = 0.35 + 1.1 * load

    def wave(base_y, amp, ph, c, a):
        pts = [(x, base_y + k * amp * (math.sin(x / 38 + ph) + 0.35 * math.sin(x / 13 + ph * 2)))
               for x in range(0, 486, 6)]
        f.poly(pts + [(480, 320), (0, 320)], dim(c, 0.5), a)
        f.line(pts, c, 2)

    wave(212, 20, p * 0.6, VI, 170)
    boat = _boat_at(int(round(5 + 6 * k * math.sin(p * 0.9))))
    f.paste(boat, 140, 70 + round(5 * k * math.sin(p * 1.3)))
    wave(238, 14, 1.9 - p, BL, 215)
    wave(264, 14, 4.0 + p * 1.4, CY, 170)
    for x, key, tk, c in ((70, "cpu", "ct", CY), (345, "gpu", "gt", MG)):
        f.text(x, 48, f"{v[key]}%", 34)
        f.temp(x, 100, v, tk, 15, c, st.t)
    f.text(207, 24, v["hour"], 18, glow=2)
    f.text(240, 303, "HOULE = CHARGE", 9, WH, R, glow=0, sp=3)


def a6(f, st, v, dt):  # reacteur
    parts = st.data.setdefault("parts", [[random.uniform(0, 360), random.uniform(66, 138), random.uniform(0.5, 1.3),
                                          random.uniform(1.2, 2.6), random.choice((GO, (255, 120, 30), WH, MG))]
                                         for _ in range(30)])
    speed = 18 + 110 * st.load()
    for p in parts:
        p[0] = (p[0] + speed * p[2] * dt) % 360
        a, r, _, size, c = p
        x, y = pol(240, 162, r, a)
        if y < 40 or (abs(x - 240) > 130 and (y < 112 or y > 232)):
            continue  # ne passe pas sur les textes
        f.line([pol(240, 162, r, a - 700 / r), (x, y)], dim(c, 0.6), 1)
        f.dot(x, y, size, c, 3)
    f.text(240, 153, f"{mean(v)}%", 34)
    for x, y, key, c in ((54, 70, "cpu", GO), (426, 70, "gpu", (255, 120, 30))):
        f.text(x, y, f"{v[key]}%", 24)
    f.temp(54, 255, v, "ct", 24, WH, st.t)
    f.temp(426, 255, v, "gt", 24, WH, st.t)
    clock(f, v, 14)


def a7(f, st, v, dt):  # radar
    cx, cy, r0 = 158, 154, 130
    sweep = st.phase("p", 55, dt) % 360
    for k in range(4, -1, -1):
        f.line([(cx, cy), pol(cx, cy, r0, sweep - k * 4)], WH, 1.6, 255 - 52 * k)
    for a, key, lab, c in ((225, "cpu", "CPU", CY), (315, "gpu", "GPU", MG), (45, "ram", "RAM", BL),
                           (135, "ssd", "SSD", WH)):
        r = r0 * max(st.smooth[key], 4) / 100
        x, y = pol(cx, cy, r, a)
        f.line([(cx, cy), (x, y)], dim(c, 0.75), 1.4)
        lit = (sweep - a) % 360 < 50
        f.dot(x, y, 7.5 if lit else 5.5, c, 9 if lit else 4)
        f.text(*pol(cx, cy, r + 19, a), lab, 11, c, glow=1)
    for i, (key, c) in enumerate((("cpu", CY), ("gpu", MG), ("ram", BL), ("ssd", WH))):
        f.text(470, 40 + i * 37, f"{v[key]}%", 20, WH, anchor="r", glow=2)
        if i < 2:
            tk = "ct" if i == 0 else "gt"
            f.text(332, 53 + i * 37, f"charge · {v[tk]}°", 9, RD if v[tk] >= HOT[tk] else WH, R, "l", 0)
    f.text(470, 306, v["hour"], 14, WH, anchor="r", glow=0)


def a8(f, st, v, dt):  # egaliseur : barres pilotees par la charge (moitie gauche CPU, droite GPU)
    bars = st.data.setdefault("bars", [[4.0, 4.0, 4.0, 0.0] for _ in range(30)])  # hauteur, cible, crete, delai
    for i, b in enumerate(bars):
        load = st.load("cpu" if i < 15 else "gpu")
        b[3] -= dt
        if b[3] <= 0:
            shape = 0.55 + 0.45 * abs(math.sin(i / 4.3 + st.t * 0.4))
            b[1] = max(1.0, min(20.0, (2 + 19 * load) * shape + random.uniform(-3, 3)))
            b[3] = random.uniform(0.25, 0.9)
        b[0] += (b[1] - b[0]) * min(1.0, dt * 6)
        b[2] = max(b[0], b[2] - dt * 4)
        x, h = round(15 + i * 15.2), int(round(b[0]))
        for j in range(h):
            c = CY if j < 8 else VI if j < 13 else MG
            f.im.paste(c, (x, 278 - j * 9, x + 11, 285 - j * 9))
        y = 278 - (int(round(b[2])) + 1) * 9
        f.im.paste(WH, (x, y + 4, x + 11, y + 6))
    for x, key, c in ((60, "cpu", CY), (315, "gpu", MG)):
        f.text(x, 30, f"{v[key]}%", 28)
    f.temp(165, 30, v, "ct", 28, WH, st.t)
    f.temp(420, 30, v, "gt", 28, WH, st.t)
    f.text(240, 36, v["hour"], 17, glow=2)


D9_ITEMS = ((70, 78, "cpu", CY), (410, 78, "gpu", MG), (70, 244, "ram", GR), (410, 244, "ssd", GO))


def d9_path(x, y):
    sx = 1 if x < 240 else -1
    return [(x + 52 * sx, y), (x + 82 * sx, y), pol(240, 160, 64, math.degrees(math.atan2(y - 160, x - 240)))]


def a9(f, st, v, dt):  # flux d'energie
    for x, y, key, c in D9_ITEMS:
        load = st.load(key)
        pts = d9_path(x, y)
        (ax, ay), (bx, by) = pts[1], pts[2]
        n = 2 + int(load * 4)
        p = st.phase("p" + key, 0.15 + 0.8 * load, dt)
        for i in range(n):
            t = (p + i / n) % 1
            f.dot(ax + (bx - ax) * t, ay + (by - ay) * t, 3.4, c, 5)
        f.text(x, y - 8, f"{v[key]}%", 28)
    f.text(240, 24, v["hour"], 20, glow=2)
    hot = v["ct"] >= HOT["ct"] or v["gt"] >= HOT["gt"]
    f.text(240, 300, f"CPU {v['ct']}°   ·   GPU {v['gt']}°", 9,
           RD if hot and int(st.t * 2) % 2 == 0 else WH, R, glow=0, sp=3)


def _beat(u):
    """Forme d'un battement (0 a 120 pixels)."""
    pts = ((0, 0), (40, 0), (46, -8), (52, 10), (58, -48), (64, 24), (70, 0), (90, -12), (96, -14), (104, -9),
           (112, 0), (4000, 0))
    for (a, ya), (b, yb) in zip(pts, pts[1:]):
        if a <= u <= b:
            return ya + (yb - ya) * (u - a) / (b - a)
    return 0


def a10(f, st, v, dt):  # pouls : balayage facon moniteur cardiaque
    for y0, key, tk, c in ((118, "cpu", "ct", CY), (226, "gpu", "gt", MG)):
        tr = st.data.setdefault("tr" + key, {"x": 12.0, "u": 0.0, "y": [None] * 160})
        period = 190 - 115 * st.load(key)  # battements rapproches quand la charge monte
        target = tr["x"] + 85 * dt
        x = tr["x"]
        while x < target:
            tr["u"] = (tr["u"] + 2) % period
            x += 2
            if x > 330:
                x, target = 12, target - 318
            tr["y"][int(x - 12) // 2] = y0 + _beat(tr["u"])
        tr["x"] = x
        head = int(x - 12) // 2
        run = []
        for i, y in enumerate(tr["y"]):
            if y is None or 0 < i - head < 14:  # trou devant le point
                if len(run) > 1:
                    f.line(run, c, 2.2)
                run = []
            else:
                run.append((12 + i * 2, y))
        if len(run) > 1:
            f.line(run, c, 2.2)
        if tr["y"][head] is not None:
            f.dot(12 + head * 2, tr["y"][head], 4.5, WH, 7)
        f.text(408, y0 - 24, f"{v[key]}%", 36)
        f.temp(408, y0 + 28, v, tk, 18, c, st.t)
    clock(f, v)


ANIMATE = {1: a1, 2: a2, 3: a3, 4: a4, 5: a5, 6: a6, 7: a7, 8: a8, 9: a9, 10: a10, 11: a11}


def draw(number: int, background: Image.Image, state: State, dt: float) -> Image.Image:
    f = Frame(background)
    ANIMATE[number](f, state, state.v, dt)
    return f.im


# ====================================================================================================================
# Envoi des seules zones modifiees
# ====================================================================================================================
TILE = 8
BUDGET = 24000  # pixels envoyes au maximum par image (environ 0,4 s de liaison USB)
# la mer est envoyee en entier a chaque image : coupee en deux, les vagues seraient dechirees
BUDGETS = {5: 480 * 320}


def _rectangles(dirty, age):
    """Regroupe les carres modifies en rectangles, les plus anciens d'abord."""
    open_, done = {}, []
    for row in range(dirty.shape[0] + 1):
        runs = []
        if row < dirty.shape[0]:
            edges = np.flatnonzero(np.diff(np.concatenate(([0], dirty[row].view(np.int8), [0]))))
            runs = list(zip(edges[::2].tolist(), edges[1::2].tolist()))
        for run in list(open_):
            if run not in runs or row - open_[run] >= 6:
                done.append((run[0], open_.pop(run), run[1], row))
        for run in runs:
            open_.setdefault(run, row)
    return sorted(done, key=lambda r: (-int(age[r[1]:r[3], r[0]:r[2]].max()), r[1], r[0]))


def send(lcd, frame: Image.Image, background: Image.Image, budget: int = BUDGET) -> int:
    """Envoie les differences avec ce que l'ecran affiche deja. Renvoie le nombre de pixels envoyes."""
    with lcd.update_queue_mutex:  # pas de mise en veille / reveil au milieu d'une image
        cache = lcd.__dict__.setdefault("stp_sent", {})  # vide au reveil de l'ecran et au changement de theme
        if "frame" not in cache:
            cache["frame"] = np.array(background)
            cache["age"] = np.zeros((320 // TILE, 480 // TILE), np.int32)
        shown, age = cache["frame"], cache["age"]
        new = np.array(frame)
        mask = np.array((248, 252, 248), np.uint8)  # l'ecran n'affiche que 65 536 couleurs
        diff = ((new & mask) != (shown & mask)).any(axis=2)
        dirty = diff.reshape(320 // TILE, TILE, 480 // TILE, TILE).any(axis=(1, 3))
        age[dirty] += 1
        age[~dirty] = 0
        total = 0
        for c0, r0, c1, r1 in _rectangles(dirty, age):
            x0, y0, x1, y1 = c0 * TILE, r0 * TILE, c1 * TILE, r1 * TILE
            size = (x1 - x0) * (y1 - y0)
            if total and total + size > budget:
                continue
            lcd.DisplayPILImage(frame.crop((x0, y0, x1, y1)), x0, y0)
            shown[y0:y1, x0:x1] = new[y0:y1, x0:x1]
            age[r0:r1, c0:c1] = 0
            total += size
        return total


class Player:
    """Anime une configuration : un appel a step() = une image."""

    def __init__(self, lcd, number, background_path, read_values):
        self.lcd, self.number, self.read = lcd, number, read_values
        self.background = lcd.open_image(background_path).convert("RGB")
        self.state = State(self._values())
        self.next_read = self.last = time.monotonic()
        self.values = self.state.v
        self.frames, self.since = 0, self.last

    def _values(self):
        v = self.read()
        v["date_short"] = f"{v['day'][:3]}. {v['short']}"
        return v

    def step(self):
        queue = self.lcd.update_queue
        if queue is not None and not queue.empty():
            return None  # l'image precedente n'est pas encore partie : ne jamais laisser grossir la file
        now = time.monotonic()
        if now >= self.next_read:
            self.next_read = now + 1.0
            self.values = self._values()
        dt = min(now - self.last, 0.6)
        self.last = now
        self.state.step(self.values, dt)
        send(self.lcd, draw(self.number, self.background, self.state, dt), self.background,
             BUDGETS.get(self.number, BUDGET))
        self.frames += 1
        if self.since and now - self.since >= 6:
            rate = self.frames / (now - self.since)
            self.since = 0  # une seule mesure par chargement
            return rate
        return None


# ====================================================================================================================
# Fonds fixes (utilises seulement par tools/stp_build_dynamic.py)
# ====================================================================================================================
def disc(s, cx, cy, r, color, glow=0):
    s.draw(lambda d: d.ellipse(s.circle(cx, cy, r), fill=255), color, glow)


def poly(s, pts, color, a=255):
    o = Image.new("RGBA", s.im.size)
    ImageDraw.Draw(o).polygon([s.pt(*p) for p in pts], fill=color + (a,))
    s.im.alpha_composite(o)


def shade(s, pts, c0, c1):
    """Polygone rempli d'un degrade vertical."""
    m = Image.new("L", s.im.size, 0)
    ImageDraw.Draw(m).polygon([s.pt(*p) for p in pts], fill=255)
    bb = m.getbbox()
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    g = Image.new("RGBA", (1, h))
    for y in range(h):
        g.putpixel((0, y), tuple(round(a + (b - a) * y / max(h - 1, 1)) for a, b in zip(c0, c1)) + (255,))
    g = g.resize((w, h))
    g.putalpha(m.crop(bb))
    s.im.alpha_composite(g, bb[:2])


def soft(s, cx, cy, r, color, a=150, blur=14):
    m = Image.new("L", s.im.size, 0)
    ImageDraw.Draw(m).ellipse(s.circle(cx, cy, r), fill=a)
    layer = Image.new("RGBA", s.im.size, color + (255,))
    layer.putalpha(m.filter(ImageFilter.GaussianBlur(blur * S)))
    s.im.alpha_composite(layer)


def ellipse(s, box, fill, outline=None, width=1, radius=None, blur=0):
    o = Image.new("RGBA", s.im.size)
    d = ImageDraw.Draw(o)
    if radius is None:
        d.ellipse(box, fill=fill, outline=outline, width=width)
    else:
        d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    s.im.alpha_composite(o.filter(ImageFilter.GaussianBlur(blur * S)) if blur else o)


def _logo():
    logo = Image.open(SOURCE / "Logo STP + ombre.png").convert("RGBA")
    return logo.crop(logo.getbbox())


def base(c0, c1, c2, logo_a=0.14, lw=300):
    Image.MAX_IMAGE_PIXELS = None
    clouds = Image.open(SOURCE / "STP fond vide.jpg").convert("L").resize((720, 320)).crop((120, 0, 600, 320))
    bg = Image.blend(_duotone(clouds, (c0, c1, c2)), Image.new("RGB", (480, 320), c0), 0.5).convert("RGBA")
    if logo_a:
        logo = _logo()
        logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS)
        logo.putalpha(logo.getchannel("A").point(lambda v: int(v * logo_a)))
        bg.alpha_composite(logo, ((480 - lw) // 2, (320 - logo.height) // 2))
    return Screen(bg)


def mesh(top, bottom, blobs):
    im = Image.new("RGBA", (480, 320))
    d = ImageDraw.Draw(im)
    for y in range(320):
        d.line([(0, y), (480, y)], fill=tuple(round(a + (b - a) * y / 319) for a, b in zip(top, bottom)) + (255,))
    for cx, cy, r, c, a in blobs:
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=a)
        layer = Image.new("RGBA", im.size, c + (255,))
        layer.putalpha(m.filter(ImageFilter.GaussianBlur(r * 0.5)))
        im.alpha_composite(layer)
    return Screen(im)


def label(s, x, y, t, color, size=9):
    s.label(x, y, t, color, size)


def date_frame(s):
    ellipse(s, [*s.pt(150, 5), *s.pt(330, 70)], (1, 3, 12, 240), CY + (255,), int(1.4 * S), 14 * S)


def b1():
    s = base((9, 9, 11), (42, 40, 44), (188, 172, 160))
    for cx, c, lab in ((125, CY, "CPU"), (355, MG, "GPU")):
        cy = 166
        soft(s, cx, cy, 80, c, 95, 18)
        s.ticks(cx, cy, 101, dim(c, 0.75), 90, 2.5)
        s.arc(cx, cy, 109, 0, 360, dim(c, 0.35), 1)
        s.arc(cx, cy, 94, 0, 360, dim(c, 0.3), 7)
        for k in range(36):
            s.arc(cx, cy, 80, k * 10 + 4, k * 10 + 10, dim(c, 0.4 if k % 9 < 6 else 0.15), 4)
        disc(s, cx, cy, 55, dim(c, 0.2))
        for k in range(48):
            s.arc(cx, cy, 58, k * 7.5, k * 7.5 + 3, dim(c, 0.8), 1.5)
        a = 180 if cx < 240 else 0
        poly(s, [pol(cx, cy, 117, a), pol(cx, cy, 124, a - 3), pol(cx, cy, 124, a + 3)], WH)
        label(s, cx, 181.5, lab, c)
    s.label(240, 303, "segments qui défilent en sens opposés", WH, 8)
    return s


def _gauge_face(s, cx, cy, c, lab):
    s.ticks(cx, cy, 83, dim(c, 0.85), 40, 5, 135, 270)
    s.arc(cx, cy, 99, 135 + 270 * 0.75, 45, RD, 3, 3)
    for i in range(11):
        s.text(*pol(cx, cy, 69, 135 + 27 * i), str(i), 10, WH)
    s.label(cx, cy + 68, lab, c, 10)


def _topo_or_aurora(kind):
    scale = 3
    gy, gx = np.mgrid[0:320 * scale, 0:480 * scale] / scale
    cyan, mauve = np.array(CY, float), np.array(MV, float)
    cy_ = 192 if kind == "aurora" else 190
    dist = np.minimum(np.hypot(gx - 118, gy - cy_), np.hypot(gx - 362, gy - cy_))

    def calm(k):
        return k + (1 - k) * np.clip((dist - 92) / 45, 0, 1)

    rs = np.random.RandomState(31 if kind == "topo" else 4)
    if kind == "topo":
        field = np.zeros_like(gx)
        for size, amp in ((3, 1.0), (6, 0.5), (11, 0.18)):
            small = rs.rand(size, int(size * 1.5)).astype(np.float32)
            field += amp * np.asarray(Image.fromarray(small).resize((1440, 960), Image.BICUBIC))
        lv = field * 17
        dy, dx = np.gradient(lv)
        d = np.abs(lv - np.round(lv)) / np.maximum(np.hypot(dx, dy), 1e-6)
        major = (np.round(lv) % 4 == 0)
        line = np.clip((np.where(major, 2.6, 1.3) - d), 0, 1)
        color = cyan + (mauve - cyan) * np.clip((gx - 90) / 300, 0, 1)[..., None]
        halo = np.asarray(Image.fromarray((line * major * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(4 * scale))) / 255
        strength = (line * np.where(major, 1.0, 0.42) + halo * 0.9) * calm(0.16)
        t = np.clip((field - field.min()) / np.ptp(field), 0, 1)[..., None]
        rgb = np.array((3, 6, 18)) + color * t * 0.14 + color * strength[..., None]
    else:
        x = gx / 480
        low = np.array((2, 4, 16))
        rgb = low + (np.array((16, 10, 42)) - low) * (gy / 320)[..., None]
        for color, y0, amp, ph, height, power in ((mauve, 150, 46, 0.6, 130, 0.85), (cyan, 238, 38, 3.4, 150, 0.95),
                                                  (mauve, 292, 22, 5.2, 80, 0.55)):
            edge = y0 + amp * np.sin(x * 5.2 + ph) + amp * 0.4 * np.sin(x * 13 + ph * 2)
            up = edge - gy
            glow_ = np.where(up >= 0, np.exp(-np.maximum(up, 0) / (height * 0.42)),
                             np.exp(-(np.minimum(up, 0) / 7.0) ** 2))
            rays = rs.rand(1, 150).astype(np.float32)
            rays = np.asarray(Image.fromarray(rays).resize((1440, 1), Image.BICUBIC))[0]
            rgb = rgb + color * (glow_ * (0.45 + 0.75 * rays[None, :]) * power)[..., None]
        rgb = low + (rgb - low) * calm(0.55)[..., None]
    s = Screen(Image.new("RGB", (480, 320)))
    s.im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")
    return s


def b2():
    s = _topo_or_aurora("aurora")
    random.seed(9)
    for _ in range(110):
        disc(s, random.uniform(0, 480), random.uniform(0, 140), random.choice((0.4, 0.6, 1.0)), (210, 230, 255))
    ridge = [(0, 268), (52, 240), (96, 266), (150, 250), (215, 292), (268, 276), (322, 296), (390, 252), (430, 268),
             (480, 236)]
    poly(s, ridge + [(480, 320), (0, 320)], (5, 7, 22))
    s.line(ridge, dim(CY, 0.55), 0.9, 3)
    for cx, c, lab in ((118, CY, "CPU"), (362, MV, "GPU")):
        ellipse(s, s.circle(cx, 192, 106), (2, 4, 14, 230))
        s.arc(cx, 192, 106, 0, 360, c, 1.6, 6)
        _gauge_face(s, cx, 192, c, lab)
    date_frame(s)
    return s


def b11():
    s = _topo_or_aurora("topo")
    for x in (40, 120, 360, 440):
        for y in (24, 300):
            s.line([(x - 4, y), (x + 4, y)], WH, 0.7)
            s.line([(x, y - 4), (x, y + 4)], WH, 0.7)
    for cx, c, lab, x0, x1 in ((118, CY, "CPU", 8, 226), (362, MV, "GPU", 254, 472)):
        pts = [(x0 + 30, 80), (x1 - 12, 80), (x1, 92), (x1, 286), (x1 - 30, 314), (x0 + 12, 314), (x0, 302), (x0, 108)]
        poly(s, pts, (2, 4, 14), 232)
        s.line(pts + pts[:1], dim(c, 0.7), 1.2, 3)
        for i, j in ((7, 0), (3, 4)):
            s.line([pts[i], pts[j]], c, 3.5, 5)
        for (px, py), dx, dy in ((pts[2], -1, -1), (pts[6], 1, 1)):
            for k in range(3):
                s.line([(px + dx * (8 + k * 7), py + dy), (px + dx * (12 + k * 7), py + dy)], c, 3)
        _gauge_face(s, cx, 190, c, lab)
    date_frame(s)
    return s


def b3():
    s = base((2, 14, 18), (10, 70, 80), (90, 240, 220))
    soft(s, 240, 194, 56, CY, 80, 20)
    for r, c, w in ((112, CY, 3), (96, MG, 6), (78, VI, 3), (62, GR, 1.5)):
        s.arc(240, 194, r, 0, 360, dim(c, 0.18), w)
    label(s, 240, 211.5, "charge", CY)
    for x, lab, c in ((54, "CPU", CY), (426, "GPU", MG)):
        label(s, x, 156, lab, c)
        label(s, x, 253, "temp", c)
    date_frame(s)
    return s


def b4():
    random.seed(21)
    s = mesh((3, 4, 16), (3, 4, 16), ((240, 160, 170, (45, 40, 150), 200), (240, 160, 60, (120, 200, 255), 190)))
    ellipse(s, s.circle(240, 160, 46), (3, 5, 20, 215), blur=5)
    for x, c, lab in ((80, CY, "CPU"), (400, MG, "GPU")):
        side = -1 if x < 240 else 1

        def hexa(r, x=x):
            return [pol(x, 160, r, a) for a in range(-90, 271, 60)]

        soft(s, x, 160, 66, c, 90, 14)
        shade(s, hexa(70), dim(c, 0.34), (4, 5, 22))
        pts = hexa(70)
        s.line(pts, dim(c, 0.65), 1.2)
        for k in range(6):
            (ax, ay), (bx, by) = pts[k], pts[k + 1]
            for t0, t1 in ((0, 0.22), (0.78, 1)):
                s.line([(ax + (bx - ax) * t0, ay + (by - ay) * t0), (ax + (bx - ax) * t1, ay + (by - ay) * t1)], c, 3, 4)
        s.line(hexa(61), dim(c, 0.45), 0.8)
        for k in range(12):
            y, xx = 195 - k * 6.4, x + side * 70
            poly(s, [(xx, y), (xx + side * 8, y - 3), (xx + side * 8, y + 1.5), (xx, y + 4.5)], dim(c, 0.4))
        s.line([(x - 22, 180), (x + 22, 180)], c, 1.2, 2)
        label(s, x, 170.5, lab, c)
    s.arc(240, 160, 47, 0, 360, CY, 1.5, 7)
    s.label(240, 303, "vitesse des étoiles = charge", WH, 9)
    return s


def b5():
    s = mesh((6, 9, 32), (48, 34, 92), ((428, 66, 70, (255, 190, 150), 130), (240, 205, 120, (255, 90, 160), 100)))
    disc(s, 432, 62, 20, (255, 232, 200), 12)
    for x, lab, c in ((70, "CPU", CY), (345, "GPU", MG)):
        label(s, x, 73.5, lab, c)
    return s


def b6():
    s = base((14, 8, 2), (90, 45, 8), (255, 200, 100), 0.1)
    soft(s, 240, 162, 95, (255, 120, 30), 190, 24)
    disc(s, 240, 162, 52, (35, 16, 3))
    s.arc(240, 162, 54, 0, 360, GO, 3, 6)
    label(s, 240, 178.5, "énergie", GO)
    for x, y, lab, c in ((54, 70, "CPU", GO), (426, 70, "GPU", (255, 120, 30)), (54, 255, "t. CPU", GO),
                         (426, 255, "t. GPU", (255, 120, 30))):
        label(s, x, y + 18, lab, c)
    return s


def b7():
    s = base((1, 12, 8), (8, 55, 35), (110, 255, 160), 0.06)
    cx, cy, r0 = 158, 154, 130
    for r, c in ((r0, RD), (r0 * 0.75, GO), (r0 * 0.5, GR)):
        ellipse(s, s.circle(cx, cy, r), dim(c, 0.3) + (255,))
    for r, c in ((r0 * 0.5, GR), (r0 * 0.75, GO), (r0, RD)):
        s.arc(cx, cy, r, 0, 360, c, 1.2, 2)
    s.line([(cx - r0, cy), (cx + r0, cy)], dim(WH, 0.4), 0.8)
    s.line([(cx, cy - r0), (cx, cy + r0)], dim(WH, 0.4), 0.8)
    for r, t in ((0.5, "50"), (0.75, "75"), (1.0, "100")):
        s.text(cx + 3, cy + r0 * r - 7, t, 8, WH, anchor="l")
    s.label(312, 20, "points", WH, 9, "l")
    for i, (lab, sub, c) in enumerate((("CPU", "", CY), ("GPU", "", MG), ("RAM", "mémoire utilisée", BL),
                                       ("SSD", "disque rempli", WH))):
        y = 44 + i * 37
        disc(s, 318, y, 6, c, 4)
        s.text(332, y - 7, lab, 13, c, B, "l")
        if sub:
            s.text(332, y + 9, sub, 9, WH, anchor="l")
    s.line([(312, 190), (470, 190)], dim(WH, 0.4), 0.8)
    s.label(312, 207, "zones", WH, 9, "l")
    for i, (c, a, b) in enumerate(((GR, "0 à 50 %", "calme"), (GO, "50 à 75 %", "soutenu"), (RD, "75 à 100 %", "élevé"))):
        y = 231 + i * 23
        poly(s, [(312, y - 7), (326, y - 7), (326, y + 7), (312, y + 7)], c)
        s.text(334, y, a, 10, WH, anchor="l")
        s.text(470, y, b, 10, c, anchor="r")
    s.text(158, 306, "plus loin du centre = valeur plus haute", 9, WH)
    return s


def b8():
    s = base((10, 4, 24), (55, 15, 110), (200, 110, 255), 0.22, 360)
    for x, lab, c in ((60, "CPU", CY), (165, "t. CPU", CY), (315, "GPU", MG), (420, "t. GPU", MG)):
        label(s, x, 51, lab, c)
    s.label(240, 303, "barres = activité, crêtes qui retombent", WH, 8)
    return s


def metal(s, cx, cy, r):
    """Disque en metal brosse."""
    n = int(2 * r * S)
    yy, xx = np.mgrid[0:n, 0:n] - (n - 1) / 2
    rr, a = np.hypot(xx, yy), np.arctan2(yy, xx)
    grain = np.random.RandomState(9).normal(0, 1, n)[np.clip(rr.astype(int), 0, n - 1)]
    light = 62 + 90 * np.cos(2 * (a + 0.8)) ** 4 * np.clip(rr / (n * 0.2), 0, 1) + 22 * np.cos(a + 2.2) + 13 * grain
    rgb = np.clip(light[..., None] * np.array([0.80, 0.82, 1.0]), 0, 255).astype(np.uint8)
    im = Image.fromarray(rgb).convert("RGBA")
    m = Image.new("L", (n, n), 0)
    ImageDraw.Draw(m).ellipse([0, 0, n - 1, n - 1], fill=255)
    im.putalpha(m)
    s.im.alpha_composite(im, tuple(int(v) for v in s.pt(cx - r, cy - r)))
    s.arc(cx, cy, r - 1, 0, 360, (225, 230, 255), 1.2)
    s.arc(cx, cy, r - 7, 0, 360, (20, 18, 40), 2.5)


def b9():
    s = base((2, 8, 22), (12, 40, 100), (100, 170, 255), 0.1)
    soft(s, 240, 160, 76, VI, 150, 16)
    logo = _logo()
    logo = logo.resize((104, round(logo.height * 104 / logo.width)), Image.LANCZOS)
    metal(s, 240, 160, 62)
    s.arc(240, 160, 63, 0, 360, VI, 2, 6)
    s.im.alpha_composite(logo.resize((logo.width * S, logo.height * S), Image.LANCZOS),
                         tuple(int(v) for v in s.pt(188, 160 - logo.height / 2)))
    for (x, y, _, c), lab in zip(D9_ITEMS, ("CPU", "GPU", "RAM", "SSD")):
        s.line(d9_path(x, y), dim(c, 0.55), 3)
        s.frame(x - 52, y - 36, x + 52, y + 38, c)
        label(s, x, y + 13, lab, c)
    return s


def b10():
    s = base((16, 2, 14), (80, 10, 70), (255, 110, 200), 0.16)
    for x in range(0, 481, 24):
        s.line([(x, 60), (x, 276)], dim(MG, 0.16), 0.6)
    for y in range(60, 277, 24):
        s.line([(0, y), (480, y)], dim(MG, 0.16), 0.6)
    for y0, lab, c in ((118, "CPU", CY), (226, "GPU", MG)):
        label(s, 408, y0 + 3, lab, c)
    s.label(240, 300, "rythme cardiaque = charge", WH, 9)
    return s


BACKGROUNDS = {1: b1, 2: b2, 3: b3, 4: b4, 5: b5, 6: b6, 7: b7, 8: b8, 9: b9, 10: b10, 11: b11}


def make_background(number: int) -> Image.Image:
    return BACKGROUNDS[number]().im.resize((480, 320), Image.LANCZOS).convert("RGB")

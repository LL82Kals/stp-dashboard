# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Les 9 configurations d'ecran STP (themes res/themes/STP9_1 a STP9_9).
# Chaque configuration = un decor fixe (enregistre dans background.png) + des zones vivantes qui ne se chevauchent
# pas. Une zone n'est redessinee que si ses valeurs changent, et seule la partie modifiee est envoyee a l'ecran.
import datetime
import math
import os
import time
from collections import deque
from pathlib import Path

import babel.dates
import psutil
from PIL import Image, ImageDraw, ImageFilter

from library.stp_style import font
from library.stp_widgets import _send

S = 3
B, R = "jetbrains-mono/JetBrainsMono-Light.ttf", "roboto-mono/RobotoMono-Medium.ttf"
CY, BL, MG, VI = (0, 229, 255), (50, 130, 255), (255, 46, 196), (150, 90, 255)
RD, GO, OR, GR, WH = (255, 55, 50), (255, 190, 60), (255, 120, 30), (70, 255, 170), (230, 245, 255)
# images d'origine, utilisees seulement pour regenerer les fonds (tools/stp_build_*.py)
SOURCE = Path(os.environ.get("STP_SOURCE_DIR", Path(__file__).parents[1] / "res" / "stp_source"))


def dim(c, k=0.28):
    return tuple(int(v * k) for v in c)


class Screen:
    """Zone de dessin : coordonnees toujours exprimees dans l'ecran 480x320, quelle que soit la zone."""

    def __init__(self, base: Image.Image, box=(0, 0, 480, 320)):
        self.box = box
        self.ox, self.oy = box[0] * S, box[1] * S
        self.im = base.crop(box).convert("RGBA").resize(((box[2] - box[0]) * S, (box[3] - box[1]) * S),
                                                        Image.LANCZOS)

    def pt(self, x, y):
        return x * S - self.ox, y * S - self.oy

    def circle(self, cx, cy, r):
        return [*self.pt(cx - r, cy - r), *self.pt(cx + r, cy + r)]

    def draw(self, fn, color, glow=0.0):
        m = Image.new("L", self.im.size, 0)
        fn(ImageDraw.Draw(m))
        bb = m.getbbox()
        if not bb:
            return
        p = int(glow * S * 3) + 2
        bb = (max(bb[0] - p, 0), max(bb[1] - p, 0), min(bb[2] + p, m.width), min(bb[3] + p, m.height))
        m = m.crop(bb)
        for mask in ([m.filter(ImageFilter.GaussianBlur(glow * S))] if glow else []) + [m]:
            layer = Image.new("RGBA", m.size, color + (255,))
            layer.putalpha(mask)
            self.im.alpha_composite(layer, bb[:2])

    def text(self, x, y, t, size, color=WH, f=R, anchor="m", glow=0.0, sp=0.0):
        t = clean(t)
        ft = font(f, int(size * S))
        w = sum(ft.getlength(c) for c in t) + sp * S * (len(t) - 1)
        px, py = self.pt(x, y)
        px -= {"l": 0, "m": w / 2, "r": w}[anchor]

        def fn(d):
            xx = px
            for c in t:
                d.text((xx, py), c, font=ft, fill=255, anchor="lm")
                xx += ft.getlength(c) + sp * S
        self.draw(fn, color, glow)

    def label(self, x, y, t, color=CY, size=10, anchor="m"):
        self.text(x, y, t.upper(), size, color, anchor=anchor, sp=3)

    def line(self, pts, color, w=1.0, glow=0.0):
        self.draw(lambda d: d.line([self.pt(*p) for p in pts], fill=255, width=max(1, int(w * S)), joint="curve"),
                  color, glow)

    def arc(self, cx, cy, r, a0, a1, color, w=1.0, glow=0.0):
        self.draw(lambda d: d.arc(self.circle(cx, cy, r), a0, a1, fill=255, width=max(1, int(w * S))), color, glow)

    def ring(self, cx, cy, r, pct, color, n=36, w=8, a0=135, span=270, gap=0.3):
        step = span / n
        lit = round(n * pct / 100)
        for on, col, gl in ((False, dim(color), 0), (True, color, 3)):
            def fn(d):
                for i in range(n):
                    if (i < lit) == on:
                        a = a0 + i * step
                        d.arc(self.circle(cx, cy, r), a, a + step * (1 - gap), fill=255, width=w * S)
            self.draw(fn, col, gl)

    def ticks(self, cx, cy, r, color, n=60, ln=4, a0=0, span=360):
        def fn(d):
            for i in range(n + 1):
                a = math.radians(a0 + span * i / n)
                end = r + ln * (1.8 if i % 5 == 0 else 1)
                d.line([self.pt(cx + r * math.cos(a), cy + r * math.sin(a)),
                        self.pt(cx + end * math.cos(a), cy + end * math.sin(a))], fill=255, width=S - 1)
        self.draw(fn, color)

    def frame(self, x0, y0, x1, y1, color, k=10, fill=True):
        p = [(x0 + k, y0), (x1 - k, y0), (x1, y0 + k), (x1, y1 - k), (x1 - k, y1), (x0 + k, y1), (x0, y1 - k),
             (x0, y0 + k)]
        if fill:
            o = Image.new("RGBA", self.im.size)
            ImageDraw.Draw(o).polygon([self.pt(*q) for q in p], fill=dim(color, 0.2) + (140,))
            self.im.alpha_composite(o)
        self.line(p + p[:1], dim(color, 0.6), 0.8)
        for i in (1, 3, 5, 7):
            self.line([p[i], p[(i + 1) % 8]], color, 2, 2)

    def bar(self, x, y, w, h, pct, color, n=24):
        sw = w / n
        for on, col, gl in ((False, dim(color), 0), (True, color, 2)):
            def fn(d):
                for i in range(n):
                    if (i < round(n * min(pct, 100) / 100)) == on:
                        xx = x + i * sw
                        d.polygon([self.pt(xx + 2, y), self.pt(xx + sw, y), self.pt(xx + sw - 2, y + h),
                                   self.pt(xx, y + h)], fill=255)
            self.draw(fn, col, gl)

    def graph(self, x, y, w, h, color, history):
        pts = [(x + w * i / 40, y + h - h * min(max(v, 0), 100) / 100) for i, v in enumerate(history)]
        if len(pts) > 1:
            self.line(pts, color, 1.6, 3)


# Chaque configuration : fonction qui dessine le decor fixe sur s et renvoie les zones vivantes
# [(zone, cles des valeurs, dessin(s, v))]
def c1(s):
    z = []
    for cx, n, p, t, c in ((100, "CPU", "cpu", "ct", CY), (380, "GPU", "gpu", "gt", MG)):
        s.ticks(cx, 130, 83, dim(c, 0.7), 54, 4, 135, 270)
        s.arc(cx, 130, 58, 0, 360, dim(c, 0.5))
        s.label(cx, 152, n, c, 13)
        z.append(((cx - 82, 46, cx + 82, 142), (p,), lambda s, v, cx=cx, p=p, c=c: (
            s.ring(cx, 130, 78, v[p], c, w=11), s.text(cx, 122, f"{v[p]}%", 34, f=B, glow=4))))
        # le bas de l'anneau, sous le texte
        z.append(((cx - 82, 160, cx + 82, 198), (p,), lambda s, v, cx=cx, p=p, c=c: s.ring(cx, 130, 78, v[p], c, w=11)))
        z.append(((cx - 50, 200, cx + 50, 232), (t,), lambda s, v, cx=cx, t=t, c=c: s.text(
            cx, 215, f"{v[t]}°C", 24, c, B, glow=3)))
        z.append(((cx - 82, 142, cx - 36, 160), (p,), lambda s, v, cx=cx, p=p, c=c: s.ring(cx, 130, 78, v[p], c, w=11)))
        z.append(((cx + 36, 142, cx + 82, 160), (p,), lambda s, v, cx=cx, p=p, c=c: s.ring(cx, 130, 78, v[p], c, w=11)))
    z.append(((197, 42, 283, 224), ("day", "short", "hh", "mm"), lambda s, v: (
        s.label(240, 55, v["day"], VI, 10), s.text(240, 112, v["hh"], 46, CY, B, glow=4),
        s.text(240, 160, v["mm"], 46, CY, B, glow=4), s.label(240, 205, v["short"], VI, 9))))
    for y, n, p, c in ((262, "RAM", "ram", CY), (294, "VRAM", "vram", MG)):
        s.label(18, y, n, c, 11, "l")
        z.append(((72, y - 12, 472, y + 12), (p,), lambda s, v, y=y, p=p, c=c: (
            s.bar(80, y - 6, 330, 12, v[p], c, 36), s.text(462, y, f"{v[p]}%", 15, anchor="r"))))
    return z


def c2(s):
    s.ticks(240, 150, 100, dim(GO, 0.8), 90, 5)
    s.ring(240, 150, 90, 100, GO, 10, 9, -90, 360, 0.18)
    s.arc(240, 150, 72, 0, 360, OR, 2, 4)
    for a in (20, 140, 260):
        s.arc(240, 150, 64, a, a + 80, RD, 4, 3)
    z = [((190, 124, 290, 187), ("hour", "short"), lambda s, v: (
        s.text(240, 142, v["hour"], 30, WH, B, glow=5), s.label(240, 175, v["short"], GO, 9))),
        ((60, 10, 420, 34), ("day", "date"), lambda s, v: s.label(240, 22, f"{v['day']} · {v['date']}", GO, 11))]
    for x0, n, p, t in ((8, "CPU", "cpu", "ct"), (360, "GPU", "gpu", "gt")):
        cx = x0 + 56
        s.frame(x0, 46, x0 + 112, 256, RD, 18)
        s.label(cx, 66, n, GO, 15)
        s.label(cx, 142, "charge %", OR, 8)
        s.label(cx, 232, "temp", OR, 9)
        z.append(((x0 + 8, 84, x0 + 104, 134), (p,), lambda s, v, cx=cx, p=p: s.text(
            cx, 112, f"{v[p]}", 44, WH, B, glow=6)))
        z.append(((x0 + 8, 152, x0 + 104, 174), (p,), lambda s, v, x0=x0, p=p: s.bar(
            x0 + 12, 158, 88, 10, v[p], OR, 11)))
        z.append(((x0 + 8, 180, x0 + 104, 222), (t,), lambda s, v, cx=cx, t=t: s.text(
            cx, 202, f"{v[t]}°", 34, GO, B, glow=4)))
    s.frame(8, 272, 472, 312, GO, 12)
    for x, n, k in ((86, "RAM", "ram"), (240, "VRAM", "vram"), (394, "SSD", "ssd")):
        z.append(((x - 62, 281, x + 62, 303), (k,), lambda s, v, x=x, n=n, k=k: s.label(x, 292, f"{n} {v[k]}%", GO, 11)))
    return z


def c3(s):
    s.frame(6, 6, 474, 62, CY, 14)
    z = [((16, 12, 200, 56), ("hour",), lambda s, v: s.text(22, 34, v["hour"], 38, CY, B, "l", 4)),
         ((280, 12, 464, 56), ("day", "date"), lambda s, v: (
             s.label(458, 24, v["day"], MG, 13, "r"), s.label(458, 45, v["date"], WH, 10, "r")))]
    for i, (n, k, u, c) in enumerate((("CPU charge", "cpu", "%", CY), ("GPU charge", "gpu", "%", MG),
                                      ("CPU temp", "ct", "°C", CY), ("GPU temp", "gt", "°C", MG))):
        x, y = 6 + (i % 2) * 238, 72 + (i // 2) * 121
        s.frame(x, y, x + 230, y + 113, c, 16)
        s.label(x + 16, y + 18, n, c, 11, "l")
        z.append(((x + 10, y + 30, x + 220, y + 105), (k,), lambda s, v, x=x, y=y, k=k, u=u, c=c: (
            s.text(x + 115, y + 60, f"{v[k]}{u}", 48, WH, B, glow=6), s.bar(x + 16, y + 90, 198, 10, v[k], c, 22))))
    return z


def c4(s):
    s.line([(8, 62), (300, 62), (316, 74), (472, 74)], CY, 1.4, 3)
    z = [((8, 10, 200, 55), ("day", "date"), lambda s, v: (
        s.label(14, 22, v["day"], CY, 14, "l"), s.label(14, 44, v["date"], WH, 10, "l"))),
        ((330, 8, 474, 56), ("hour",), lambda s, v: s.text(466, 32, v["hour"], 40, CY, B, "r", 4))]
    rows = (("CPU", "cpu", "%", CY), ("T° CPU", "ct", "°C", GR), ("GPU", "gpu", "%", MG),
            ("T° GPU", "gt", "°C", GO), ("RAM", "ram", "%", BL), ("VRAM", "vram", "%", VI))
    for i, (n, k, u, c) in enumerate(rows):
        y = 98 + i * 39
        s.frame(8, y - 16, 112, y + 16, c, 8)
        s.label(60, y, n, c, 11)
        z.append(((118, y - 17, 474, y + 17), (k,), lambda s, v, y=y, k=k, u=u, c=c: (
            s.bar(124, y - 10, 252, 20, v[k], c, 28), s.text(466, y, f"{v[k]}{u}", 22, WH, B, "r", 3))))
    return z


def c5(s):
    cx, cy = 240, 162
    s.ticks(cx, cy, 140, dim(CY, 0.6), 120, 5)

    def center(s, v):
        for r, k, c, w in ((126, "cpu", CY, 12), (106, "ct", GR, 9), (87, "gpu", MG, 12), (67, "gt", GO, 9)):
            s.ring(cx, cy, r, v[k], c, 48, w, 135, 270, 0.25)
        s.text(cx, 150, v["hour"], 28, WH, B, glow=5)
        s.label(cx, 178, v["short"], VI, 9)
        s.label(cx, 197, v["day"], VI, 8)

    z = [((110, 32, 370, 262), ("cpu", "ct", "gpu", "gt", "hour", "short", "day"), center)]
    for x, a, n, k, u, c in ((10, "l", "CPU", "cpu", "%", CY), (10, "l", "T° CPU", "ct", "°C", GR),
                             (470, "r", "GPU", "gpu", "%", MG), (470, "r", "T° GPU", "gt", "°C", GO)):
        y = 34 if not n.startswith("T") else 256
        s.label(x, y, n, c, 11, a)
        s.line([(x, y + 52), (x + (70 if a == "l" else -70), y + 52)], c, 1.5, 2)
        box = (4, y + 12, 100, y + 47) if a == "l" else (380, y + 12, 476, y + 47)
        z.append((box, (k,), lambda s, v, x=x, y=y, k=k, u=u, c=c, a=a: s.text(
            x, y + 30, f"{v[k]}{u}", 30, c, B, a, 4)))
    return z


def c6(s):
    z = [((20, 10, 460, 34), ("day", "date", "hour"), lambda s, v: s.label(
        240, 22, f"{v['day']}  {v['date']}  ·  {v['hour']}", WH, 11))]
    for x0, n, p, t, c in ((6, "CPU", "cpu", "ct", CY), (244, "GPU", "gpu", "gt", OR)):
        cx = x0 + 115
        s.frame(x0, 42, x0 + 230, 312, c, 24)
        s.label(cx, 66, n, c, 18)
        s.label(cx, 202, "charge %", c, 10)
        s.line([(x0 + 40, 220), (x0 + 190, 220)], dim(c, 0.7))
        z.append(((x0 + 10, 82, x0 + 220, 192), (p,), lambda s, v, cx=cx, p=p: s.text(
            cx, 142, f"{v[p]}", 104, WH, B, glow=9)))
        z.append(((x0 + 10, 228, x0 + 220, 302), (t,), lambda s, v, x0=x0, cx=cx, t=t, c=c: (
            s.text(cx, 258, f"{v[t]}°C", 48, c, B, glow=6), s.bar(x0 + 28, 288, 174, 8, v[t], c, 30))))
    return z


def c7(s):
    z = [((8, 8, 160, 44), ("hour",), lambda s, v: s.text(14, 26, v["hour"], 30, GR, B, "l", 4)),
         ((220, 14, 474, 40), ("day", "date"), lambda s, v: s.label(466, 26, f"{v['day']} {v['date']}", GR, 11, "r"))]
    for y, n, p, t, h, c in ((50, "CPU", "cpu", "ct", "hcpu", CY), (172, "GPU", "gpu", "gt", "hgpu", MG)):
        s.frame(6, y, 474, y + 114, c, 14)
        s.label(20, y + 20, n, c, 14, "l")
        for k in range(5):
            s.line([(136, y + 14 + 86 * k / 4), (458, y + 14 + 86 * k / 4)], dim(c), 0.5)
        z.append(((14, y + 36, 126, y + 108), (p, t), lambda s, v, y=y, p=p, t=t, c=c: (
            s.text(20, y + 60, f"{v[p]}%", 34, WH, B, "l", 5), s.text(20, y + 94, f"{v[t]}°C", 22, c, B, "l", 3))))
        z.append(((132, y + 9, 464, y + 106), (h,), lambda s, v, y=y, h=h, c=c: s.graph(
            136, y + 14, 322, 86, c, v[h])))
    z.append(((10, 292, 470, 316), ("ram", "vram", "down", "up"), lambda s, v: s.text(
        240, 303, f"RAM {v['ram']}%   VRAM {v['vram']}%   REÇU {v['down']}   ENVOI {v['up']}", 10, WH, sp=0.5)))
    return z


def c8(s):
    s.frame(70, 8, 410, 150, VI, 28)
    for x in (8, 424):
        for k in range(8):
            s.line([(x, 20 + k * 16), (x + (48 if k % 3 == 0 else 30), 20 + k * 16)], dim(VI, 0.8), 1.5)
    z = [((84, 24, 396, 108), ("hour",), lambda s, v: s.text(240, 66, v["hour"], 80, CY, B, glow=8)),
         ((84, 112, 396, 138), ("day", "date"), lambda s, v: s.label(240, 124, f"{v['day']} {v['date']}", MG, 13))]
    for i, (n, p, sub, c) in enumerate((("CPU", "cpu", "ct", CY), ("GPU", "gpu", "gt", MG),
                                        ("RAM", "ram", "ramgo", BL), ("VRAM", "vram", "vramgo", VI))):
        cx = 60 + i * 120
        s.ticks(cx, 220, 52, dim(c, 0.7), 36, 3, 135, 270)
        s.label(cx, 280, n, c, 12)
        z.append(((cx - 52, 166, cx + 52, 267), (p,), lambda s, v, cx=cx, p=p, c=c: (
            s.ring(cx, 220, 48, v[p], c, 24, 8), s.text(cx, 220, f"{v[p]}%", 21, WH, B, glow=4))))
        z.append(((cx - 50, 290, cx + 50, 314), (sub,), lambda s, v, cx=cx, sub=sub, c=c: s.text(
            cx, 302, f"{v[sub]}°C" if sub in ("ct", "gt") else v[sub], 15, c, B, glow=2)))
    return z


def c9(s):
    z = []
    for cx, n, p, t, c in ((124, "CPU", "cpu", "ct", GO), (356, "GPU", "gpu", "gt", CY)):
        s.ticks(cx, 128, 104, dim(c, 0.8), 30, 4, 180, 180)
        s.arc(cx, 128, 74, 180, 360, dim(c, 0.6), 1.5)
        s.label(cx, 140, n, c, 14)
        s.frame(cx - 62, 156, cx + 62, 194, c, 10)
        z.append(((cx - 104, 22, cx + 104, 131), (p,), lambda s, v, cx=cx, p=p, c=c: (
            s.ring(cx, 128, 100, v[p], c, 30, 16, 180, 180, 0.2),
            s.text(cx, 104, f"{v[p]}%", 36, WH, B, glow=6))))
        z.append(((cx - 50, 161, cx + 50, 189), (t,), lambda s, v, cx=cx, t=t, c=c: s.text(
            cx, 175, f"{v[t]}°C", 24, c, B, glow=3)))
    s.frame(6, 206, 474, 262, WH, 14)
    z.append(((16, 212, 200, 256), ("hour",), lambda s, v: s.text(22, 234, v["hour"], 36, WH, B, "l", 4)))
    z.append(((280, 212, 464, 256), ("day", "date"), lambda s, v: (
        s.label(458, 223, v["day"], GO, 12, "r"), s.label(458, 246, v["date"], CY, 10, "r"))))
    for i, (n, k) in enumerate((("RAM", "ram"), ("VRAM", "vram"), ("SSD", "ssd"), ("Réseau", "down"),
                                ("Allumé", "uptime"))):
        x = 52 + i * 94
        s.label(x, 281, n, GO if i % 2 == 0 else CY, 9)
        z.append(((x - 46, 292, x + 46, 314), (k,), lambda s, v, x=x, k=k: s.text(
            x, 303, v[k] if k in ("down", "uptime") else f"{v[k]}%", 14, WH, B)))
    return z


# numero : (nom, dessin, couleurs du fond : ombres / milieu / lumieres)
SCREENS = {
    1: ("Double anneau", c1, ((2, 8, 22), (20, 70, 120), (170, 80, 200))),
    2: ("Réacteur Iron Man", c2, ((16, 2, 2), (110, 20, 14), (255, 180, 60))),
    3: ("Cyber HUD 4 cases", c3, ((10, 2, 28), (80, 20, 110), (40, 220, 255))),
    4: ("Barres HUD", c4, ((0, 10, 16), (8, 70, 90), (70, 230, 240))),
    5: ("Anneaux concentriques", c5, ((2, 5, 18), (30, 40, 110), (60, 220, 190))),
    6: ("Chiffres géants", c6, ((2, 2, 6), (45, 40, 60), (230, 140, 90))),
    7: ("Courbes", c7, ((0, 10, 12), (10, 80, 70), (120, 255, 190))),
    8: ("Grande horloge", c8, ((8, 4, 28), (60, 35, 130), (210, 80, 255))),
    9: ("Cockpit", c9, ((10, 6, 2), (90, 55, 15), (90, 220, 240))),
}


def _duotone(gray: Image.Image, colors) -> Image.Image:
    lo, mid, hi = colors
    lut = []
    for ch in range(3):
        lut.append([round(lo[ch] + (mid[ch] - lo[ch]) * i / 127) if i < 128 else
                    round(mid[ch] + (hi[ch] - mid[ch]) * (i - 128) / 127) for i in range(256)])
    return Image.merge("RGB", [gray.point(t) for t in lut])


def make_background(number: int) -> Image.Image:
    """Fond = nuages + logo STP, recolores aux couleurs de la configuration, puis decor fixe."""
    Image.MAX_IMAGE_PIXELS = None
    colors = SCREENS[number][2]
    clouds = Image.open(SOURCE / "STP fond vide.jpg").convert("L")
    cw = round(clouds.height * 1.5)
    x0 = (clouds.width - cw) // 2
    clouds = clouds.crop((x0, 0, x0 + cw, clouds.height)).resize((480, 320), Image.LANCZOS)
    bg = Image.blend(_duotone(clouds, colors), Image.new("RGB", (480, 320), colors[0]), 0.35).convert("RGBA")
    logo = Image.open(SOURCE / "Logo STP + ombre.png").convert("RGBA")
    logo = logo.crop(logo.getbbox())
    logo = logo.resize((336, round(logo.height * 336 / logo.width)), Image.LANCZOS)
    # logo recolore : sa luminosite est conservee (relevee) et teintee entre la couleur moyenne et la claire
    light = logo.convert("L").point(lambda v: min(255, 70 + v))
    tinted = _duotone(light, (colors[0], colors[1], colors[2])).convert("RGBA")
    tinted.putalpha(logo.getchannel("A").point(lambda v: int(v * 0.42)))
    bg.alpha_composite(tinted, ((480 - logo.width) // 2, (320 - logo.height) // 2))
    s = Screen(bg)
    SCREENS[number][1](s)
    return s.im.resize((480, 320), Image.LANCZOS).convert("RGB")


_zones = {}


def render(lcd, number: int, background: str, values: dict):
    """Redessine les zones dont les valeurs ont change."""
    if number not in _zones:
        _zones[number] = SCREENS[number][1](Screen(Image.new("RGB", (480, 320))))
    base = lcd.open_image(background)
    for box, keys, fn in _zones[number]:
        key = tuple(values[k] for k in keys)
        cache = lcd.__dict__.setdefault("stp_sent", {})  # vide au reveil de l'ecran
        if cache.get(("key", box)) == key:
            continue
        s = Screen(base, box)
        fn(s, values)
        if _send(lcd, s.im, box):
            lcd.__dict__["stp_sent"][("key", box)] = key


def format_date(now: datetime.datetime) -> dict:
    def fmt(pattern):
        return babel.dates.format_date(now, format=pattern, locale="fr_FR").upper()

    return {"day": fmt("EEEE"), "date": fmt("d MMM yyyy"), "short": fmt("d MMM"),
            "hh": f"{now:%H}", "mm": f"{now:%M}", "hour": f"{now:%H:%M}"}


def format_rate(bytes_per_s: float) -> str:
    if bytes_per_s >= 1e6:
        return f"{bytes_per_s / 1e6:.0f} Mo/s"
    return f"{bytes_per_s / 1e3:.0f} ko/s"


_history = {"hcpu": deque(maxlen=41), "hgpu": deque(maxlen=41)}
_net = None
_ticks = 0


class Missing(int):
    """Mesure indisponible sur cette machine : vaut 0 pour les jauges et s'affiche « N/D »."""

    def __format__(self, spec):
        return NA

    def __str__(self):
        return NA


NA = "N/D"


def clean(text: str) -> str:
    """Pas d'unite derriere une mesure illisible."""
    for unit in ("°C", "°", "%"):
        text = text.replace(NA + unit, NA)
    return text


def _int(value) -> int:
    return Missing() if value is None or math.isnan(value) else int(round(value))


def read_values(sensors) -> dict:
    global _net, _ticks
    cpu = _int(sensors.Cpu.percentage(interval=1))
    load, vram, vram_mb, _, gpu_temp = sensors.Gpu.stats()
    ram = psutil.virtual_memory()
    now = time.monotonic()
    net = psutil.net_io_counters()
    down = up = 0.0
    if _net:
        dt = max(now - _net[0], 1e-3)
        down, up = (net.bytes_recv - _net[1]) / dt, (net.bytes_sent - _net[2]) / dt
    _net = (now, net.bytes_recv, net.bytes_sent)
    # courbes : un point par seconde, redessinees toutes les 2 s (liaison USB lente)
    _history["hcpu"].append(cpu)
    _history["hgpu"].append(_int(load))
    _ticks += 1
    if _ticks % 2 == 0 or "shown" not in _history:
        _history["shown"] = (tuple(_history["hcpu"]), tuple(_history["hgpu"]))
    up_s = int(time.time() - psutil.boot_time())
    values = format_date(datetime.datetime.now())
    values.update(
        cpu=cpu, ct=_int(sensors.Cpu.temperature()), gpu=_int(load), gt=_int(gpu_temp),
        ram=_int(ram.percent), ramgo=f"{(ram.total - ram.available) / 2 ** 30:.1f} Go".replace(".", ","),
        vram=_int(vram), vramgo=NA if math.isnan(vram_mb) else f"{vram_mb / 1024:.1f} Go".replace(".", ","),
        ssd=_int(psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\").percent),
        down=format_rate(down), up=format_rate(up), uptime=f"{up_s // 3600} h {up_s % 3600 // 60:02d}",
        hcpu=_history["shown"][0], hgpu=_history["shown"][1])
    return values

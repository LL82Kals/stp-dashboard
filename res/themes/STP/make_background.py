# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Genere background.png (480x320) du theme STP, style HUD holographique (images originales lues seulement).
# Disposition "grandes colonnes" : CPU / GPU sur presque tout l'ecran, logo STP + orbe en transparence
# derriere, colonne date / heure au centre.
# Les parties qui bougent (compteurs, orbes de temperature, textes) sont dessinees par library/stp_widgets.py.
# Usage : .venv\Scripts\python.exe res\themes\STP\make_background.py
import math
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from library.stp_style import SS, CYAN, VIOLET, HOLO, HOLO_DIM, HOLO_TXT, F_LABEL, F_SMALL, font, gradient, \
    gauge_color, RED, REDLINE, paint, glow, new_mask, neon_text, downsample, brackets, ticks  # noqa: E402
import library.stp_layout as L  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
SRC = Path(r"D:\- Image -\STP")
OUT = Path(__file__).with_name("background.png")
W, H = 480, 320
S = (W * SS, H * SS)
EMPTY = Image.new("L", S, 0)


def s(*v):
    return tuple(round(x * SS) for x in v) if len(v) > 1 else round(v[0] * SS)


def line_layer(draw_fn, color, alpha=1.0, glow_r=2.5, glow_a=0.8):
    """Dessine un masque via draw_fn(d) puis l'ajoute en trait lumineux."""
    m, d = new_mask(S)
    draw_fn(d)
    if glow_a > 0:
        bg.alpha_composite(glow(m, color, s(glow_r), glow_a * alpha, passes=1))
    bg.alpha_composite(paint(m, color, alpha))


# ---------- Fond : recadrage 3:2, nettement assombri, teinte bleu nuit ----------
fond = Image.open(SRC / "STP fond vide.jpg").convert("RGB")
cw = round(fond.height * W / H)
x0 = (fond.width - cw) // 2
bg = fond.crop((x0, 0, x0 + cw, fond.height)).resize(S, Image.LANCZOS).convert("RGBA")
bg.alpha_composite(Image.new("RGBA", S, (3, 8, 20, 170)))
vm, vd = new_mask(S)
vd.ellipse(s(-40, -60, W + 40, H + 40), fill=255)
vig = Image.new("RGBA", S, (0, 3, 10, 170))
vig.putalpha(Image.eval(vm.filter(ImageFilter.GaussianBlur(s(40))), lambda v: 170 - v * 170 // 255))
bg.alpha_composite(vig)

# trame holographique : grille fine
gm, gd = new_mask(S)
for x in range(0, W + 1, 16):
    gd.line([s(x, 0), s(x, H)], fill=255, width=1)
for y in range(0, H + 1, 16):
    gd.line([s(0, y), s(W, y)], fill=255, width=1)
bg.alpha_composite(paint(gm, HOLO, 0.04))

# ---------- Logo STP, en transparence, sous les colonnes ----------
cx, cy = L.LOGO_CENTER
A = L.LOGO_ALPHA
logo = Image.open(SRC / "Logo STP + ombre.png").convert("RGBA")
logo = logo.crop(logo.getbbox())
lw = s(L.LOGO_W)
logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS)
lx, ly = s(cx) - lw // 2, s(cy) - logo.height // 2
halo_mask = Image.new("L", S, 0)
halo_mask.paste(logo.getchannel("A"), (lx, ly))
bg.alpha_composite(glow(halo_mask, gradient(S, (VIOLET, CYAN), (0.3, 1)), s(10), 0.5 * A, passes=2))
logo.putalpha(logo.getchannel("A").point(lambda v: int(v * A)))
bg.alpha_composite(logo, (lx, ly))


# ---------- Cadre HUD d'un composant (verre tres leger : le logo reste visible) ----------
def panel(box, label, code, mirror):
    x0, y0, x1, y1 = box
    m, d = new_mask(S)
    d.rectangle(s(*box), fill=255)
    bg.alpha_composite(paint(m, (2, 10, 24), 0.30))
    line_layer(lambda d: d.rectangle(s(*box), outline=255, width=s(0.6)), HOLO_DIM, 0.7, glow_a=0)
    line_layer(lambda d: brackets(d, s(*box), s(18), s(1.4)), HOLO, 1.0, glow_r=2.5, glow_a=0.9)
    # onglet de titre en haut, biseaute
    cxp = (x0 + x1) / 2
    tw = 62
    tab = [(cxp - tw / 2 - 9, y0), (cxp + tw / 2 + 9, y0), (cxp + tw / 2, L.TITLE_Y + 10),
           (cxp - tw / 2, L.TITLE_Y + 10)]
    tm, td = new_mask(S)
    td.polygon([s(*p) for p in tab], fill=255)
    bg.alpha_composite(paint(tm, (10, 40, 70), 0.8))
    line_layer(lambda d: d.line([s(*p) for p in tab[1:] + tab[:1]], fill=255, width=s(0.9)), HOLO, 0.9)
    neon_text(bg, s(cxp, L.TITLE_Y), label, font(F_LABEL, s(16)), fill=HOLO_TXT, glow_color=HOLO, glow_alpha=0.8)
    # code technique + tirets sur le cote exterieur
    side_x = x0 + 5 if not mirror else x1 - 5
    f = font(F_SMALL, s(7))
    for i, t in enumerate((code, "SYS", "ONLINE")):
        neon_text(bg, s(side_x, y0 + 8 + i * 8), t, f, fill=HOLO_DIM, glow_color=None,
                  anchor="la" if not mirror else "ra")
    line_layer(lambda d: [d.line(s(side_x, y, side_x + (6 if not mirror else -6), y), fill=255, width=s(0.7))
                          for y in range(int(y0) + 150, int(y0) + 185, 5)], HOLO_DIM, 0.8, glow_a=0)
    # separateur entre compteur et orbe
    sy = L.SEP_Y
    line_layer(lambda d: d.line([s(x0 + 22, sy), s(x1 - 22, sy)], fill=255, width=s(0.6)), HOLO_DIM, 0.7, glow_a=0)
    line_layer(lambda d: [d.rectangle(s(px - 1.3, sy - 1.3, px + 1.3, sy + 1.3), fill=255)
                          for px in (x0 + 22, x1 - 22)], HOLO, 0.9, glow_a=0.5)


# ---------- Cadran fixe facon compteur : piste, graduations, chiffres, zone rouge ----------
def gauge_track(c):
    cx, cy = c
    R = L.GAUGE_R
    k = R / 48
    a0, a1 = L.GAUGE_A0, L.GAUGE_A1
    ar = a0 + (a1 - a0) * REDLINE
    # disque sombre sous le cadran : les graduations se detachent du logo qui passe derriere
    dm, dd = new_mask(S)
    dd.ellipse(s(cx - R - 15, cy - R - 15, cx + R + 15, cy + R + 15), fill=255)
    bg.alpha_composite(paint(dm.filter(ImageFilter.GaussianBlur(s(3))), (2, 6, 16), 0.82))
    # piste sombre teintee du degrade bleu -> rose, puis zone rouge
    for i in range(80):
        f0, f1 = i / 80, (i + 1) / 80
        col = tuple(int(v * 0.32) for v in gauge_color(f0))
        line_layer(lambda d: d.arc(s(cx - R, cy - R, cx + R, cy + R), a0 + (a1 - a0) * f0,
                                   a0 + (a1 - a0) * f1 + 0.5, fill=255, width=s(4 * k)), col, 1, glow_a=0)
    # liseré rouge exterieur sur la zone rouge
    rr = R + 13 * k
    line_layer(lambda d: d.arc(s(cx - rr, cy - rr, cx + rr, cy + rr), ar, a1, fill=255, width=s(1.8)), RED, 0.85,
               glow_r=2, glow_a=0.6)
    # arc interieur fin
    ri = R - 7 * k
    line_layer(lambda d: d.arc(s(cx - ri, cy - ri, cx + ri, cy + ri), a0, a1, fill=255, width=s(0.6)),
               HOLO_DIM, 0.7, glow_a=0)
    # graduations : 40 fines, une grande tous les 10 %, en rouge dans la zone rouge
    for i in range(41):
        a = a0 + (a1 - a0) * i / 40
        big = i % 4 == 0
        col = RED if i / 40 >= REDLINE else (HOLO if big else HOLO_DIM)
        line_layer(lambda d: ticks(d, s(cx, cy), s(R + 4 * k), s(R + (12 if big else 8) * k), a, a, 1,
                                   s((1.3 if big else 0.8) * k)), col, 0.6 if not big else 0.85, glow_a=0)
    # chiffres 0 2 4 6 8 10 (x10 %) a l'interieur du cadran
    f = font(F_LABEL, s(round(9 * k)))
    for n in range(6):
        fr = n / 5
        a = math.radians(a0 + (a1 - a0) * fr)
        r = R - 14 * k
        neon_text(bg, s(cx + r * math.cos(a), cy + r * math.sin(a)), str(n * 2), f,
                  fill=RED if fr >= REDLINE else (150, 190, 215), glow_color=None)


# ---------- Colonne date / heure (centre) ----------
def time_strip(box):
    x0, y0, x1, y1 = box
    k = 8
    poly = [(x0 + k, y0), (x1 - k, y0), (x1, y0 + k), (x1, y1 - k), (x1 - k, y1), (x0 + k, y1), (x0, y1 - k),
            (x0, y0 + k)]
    m, d = new_mask(S)
    d.polygon([s(*p) for p in poly], fill=255)
    bg.alpha_composite(paint(m, (2, 10, 24), 0.45))
    line_layer(lambda d: d.line([s(*p) for p in poly + poly[:1]], fill=255, width=s(0.7), joint="curve"), HOLO_DIM,
               0.8, glow_a=0)
    line_layer(lambda d: [d.line([s(*poly[i]), s(*poly[(i + 1) % 8])], fill=255, width=s(1.4)) for i in (1, 3, 5, 7)],
               HOLO, 1.0, glow_a=0.9)
    # separation heure / date, fondue sur les bords
    sy = L.TIME_SPLIT_Y
    lm, ld = new_mask(S)
    ld.line([s(x0 + 8, sy), s(x1 - 8, sy)], fill=255, width=s(0.8))
    fm, fd = new_mask(S)
    fd.ellipse(s(x0 + 2, sy - 4, x1 - 2, sy + 4), fill=255)
    bg.alpha_composite(paint(Image.composite(lm, EMPTY, fm.filter(ImageFilter.GaussianBlur(s(3)))), HOLO, 0.9))


panel(L.CPU_PANEL, "CPU", "U-01", False)
panel(L.GPU_PANEL, "GPU", "U-02", True)
gauge_track(L.CPU_GAUGE)
gauge_track(L.GPU_GAUGE)
time_strip(L.TIME_STRIP)

downsample(bg, (W, H)).convert("RGB").save(OUT)
print("OK", OUT)

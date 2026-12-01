# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Style STP : outils de dessin neon (degrades, lueurs, formes) partages par le fond et les widgets dynamiques.
# Tout est dessine en sur-echantillonnage (SS) puis reduit, pour des bords propres sur l'ecran 480x320.
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 4
FONTS = Path(__file__).parents[1] / "res" / "fonts"

CYAN = (0, 236, 255)
VIOLET = (150, 90, 255)
PINK = (255, 46, 196)
NEON = (CYAN, VIOLET, PINK)
WHITE = (255, 255, 255)


@lru_cache(maxsize=64)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def lerp(c0, c1, t):
    return tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))


def color_at(stops, t):
    t = min(max(t, 0.0), 1.0) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    return lerp(stops[i], stops[i + 1], t - i)


def gradient(size, stops=NEON, direction=(1.0, 0.4)) -> Image.Image:
    """Degrade lineaire RGB le long de direction (dx, dy)."""
    w, h = size
    dx, dy = direction
    xs = np.linspace(0, 1, w)[None, :]
    ys = np.linspace(0, 1, h)[:, None]
    t = xs * dx + ys * dy
    t = (t - t.min()) / max(t.max() - t.min(), 1e-6)
    seg = t * (len(stops) - 1)
    idx = np.clip(seg.astype(int), 0, len(stops) - 2)
    f = (seg - idx)[..., None]
    st = np.array(stops, dtype=float)
    rgb = st[idx] * (1 - f) + st[idx + 1] * f
    return Image.fromarray(rgb.astype(np.uint8), "RGB")


def vgradient(size, top, bottom) -> Image.Image:
    """Degrade vertical RGBA (couleurs avec alpha)."""
    w, h = size
    t = np.linspace(0, 1, h)[:, None, None]
    arr = np.array(top, float) * (1 - t) + np.array(bottom, float) * t
    return Image.fromarray(np.repeat(arr, w, axis=1).astype(np.uint8), "RGBA")


def paint(mask: Image.Image, fill, alpha: float = 1.0) -> Image.Image:
    """Colore un masque L avec une couleur ou une image RGB."""
    if isinstance(fill, Image.Image):
        layer = fill.convert("RGB").resize(mask.size).convert("RGBA")
    else:
        layer = Image.new("RGBA", mask.size, tuple(fill[:3]) + (255,))
    a = mask if alpha >= 1 else mask.point(lambda v: int(v * alpha))
    layer.putalpha(a)
    return layer


def glow(mask: Image.Image, fill, radius: float, alpha: float = 1.0, passes: int = 2) -> Image.Image:
    """Lueur : masque floute puis colore. Plusieurs passes = halo plus dense."""
    out = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    for i in range(passes):
        blurred = mask.filter(ImageFilter.GaussianBlur(radius * (1 + i)))
        out.alpha_composite(paint(blurred, fill, alpha / (1 + i * 0.6)))
    return out


def new_mask(size) -> tuple:
    m = Image.new("L", size, 0)
    return m, ImageDraw.Draw(m)


def hud_polygon(box, big: float, small: float):
    """Cadre a coins coupes facon HUD (gros biseaux haut-gauche et bas-droite)."""
    x0, y0, x1, y1 = box
    return [(x0 + big, y0), (x1 - small, y0), (x1, y0 + small), (x1, y1 - big),
            (x1 - big, y1), (x0 + small, y1), (x0, y1 - small), (x0, y0 + big)]


def neon_text(canvas: Image.Image, xy, text, fnt, fill=WHITE, glow_color=CYAN, glow_radius=None,
              glow_alpha=0.85, anchor="mm"):
    """Texte net + halo colore (coordonnees deja en sur-echantillonnage)."""
    m, d = new_mask(canvas.size)
    d.text(xy, text, font=fnt, fill=255, anchor=anchor)
    r = glow_radius if glow_radius is not None else fnt.size * 0.18
    if glow_color is not None and glow_alpha > 0:
        canvas.alpha_composite(glow(m, glow_color, r, glow_alpha, passes=1))
    canvas.alpha_composite(paint(m, fill))


def downsample(img: Image.Image, size) -> Image.Image:
    return img.resize(size, Image.LANCZOS)


# ---------- Style HUD holographique ----------
HOLO = (110, 225, 255)        # trait principal (cyan glace)
HOLO_DIM = (50, 120, 170)     # traits secondaires
HOLO_TXT = (215, 245, 255)
F_LABEL = "roboto-mono/RobotoMono-Medium.ttf"
F_NUM = "jetbrains-mono/JetBrainsMono-Light.ttf"
F_NUM_THIN = "jetbrains-mono/JetBrainsMono-ExtraLight.ttf"
F_SMALL = "roboto-mono/RobotoMono-Regular.ttf"

# temperature : bleu (froid) -> violet -> rouge (chaud), sans passer par le gris
TEMP_STOPS = ((40, 120, 255), (170, 70, 240), (255, 40, 45))


def temp_color(value, lo=35, hi=90):
    return color_at(TEMP_STOPS, (value - lo) / max(hi - lo, 1e-6))


def brackets(draw, box, length, width):
    """Coins en equerre (coordonnees deja en sur-echantillonnage)."""
    x0, y0, x1, y1 = box
    for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        draw.line([(x + dx * length, y), (x, y), (x, y + dy * length)], fill=255, width=width, joint="curve")


def ticks(draw, c, r0, r1, a0, a1, n, width, every=1):
    """Graduations radiales de a0 a a1 (degres, 0 = droite, sens horaire)."""
    import math
    cx, cy = c
    for i in range(n + 1):
        if i % every:
            continue
        a = math.radians(a0 + (a1 - a0) * i / n)
        draw.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + r1 * math.cos(a), cy + r1 * math.sin(a))],
                  fill=255, width=width)

# jauge d'utilisation facon compteur : bleu -> rose jusqu'a REDLINE, zone rouge au-dela
GAUGE_STOPS = ((40, 120, 255), (150, 80, 240), (255, 46, 196))
RED = (255, 40, 45)
REDLINE = 0.75
MAUVE = (140, 90, 230)        # violet du haut du logo STP


def gauge_color(f):
    return RED if f >= REDLINE else color_at(GAUGE_STOPS, f / REDLINE)

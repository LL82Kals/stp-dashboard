# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Widgets dynamiques du style STP : valeur neon, barre a segments, rond de temperature (ancienne version),
# jauge en arc et orbe de temperature (version HUD holographique).
# Active dans theme.yaml par STYLE: STP_VALUE / STP_SEGMENTS / STP_RING / STP_ARC / STP_ORB.
# Chaque widget recadre le fond du theme sous sa zone, dessine en sur-echantillonnage puis envoie l'image.
import math
from contextlib import nullcontext

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from library.stp_style import SS, CYAN, PINK, WHITE, NEON, font, color_at, lerp, paint, glow, new_mask, neon_text


def _rgb(c, default):
    if c is None:
        return default
    if isinstance(c, str):
        return tuple(int(v) for v in c.split(","))
    return tuple(c)


def _canvas(lcd, background, box):
    x0, y0, x1, y1 = box
    base = lcd.open_image(background).convert("RGBA").crop(box)
    return base.resize(((x1 - x0) * SS, (y1 - y0) * SS), Image.LANCZOS)


# La liaison USB est lente : au-dela de ce nombre de paquets en attente, on saute l'image (elle sera redessinee a la
# prochaine mesure), sinon la file grossit sans fin et l'ecran affiche des valeurs perimees.
MAX_PENDING = 40


def _send(lcd, canvas, box):
    """N'envoie que la partie qui a change depuis le dernier envoi de cette zone."""
    x0, y0, x1, y1 = box
    img = canvas.resize((x1 - x0, y1 - y0), Image.LANCZOS).convert("RGB")
    # verrou de la file : la comparaison et l'envoi ne doivent pas etre coupes par une mise en veille / un reveil
    with getattr(lcd, "update_queue_mutex", None) or nullcontext():
        pending = getattr(lcd, "update_queue", None)
        if pending is not None and pending.qsize() > MAX_PENDING:
            return False
        sent = lcd.__dict__.setdefault("stp_sent", {})
        old = sent.get(box)
        dirty = ImageChops.difference(old, img).getbbox() if old is not None else (0, 0) + img.size
        if dirty is None:
            return True
        lcd.DisplayPILImage(img.crop(dirty), x0 + dirty[0], y0 + dirty[1])
        sent[box] = img
        return True


def _stacked(c, theme, lines, w, h):
    """Lignes empilees, centrees, texte droit. LINE_SIZES = taille de chaque ligne, LINE_GAP = interligne ;
    les separateurs (SEP_COLOR / SEPARATORS) gardent leur couleur."""
    sizes = theme.get("LINE_SIZES") or [theme.get("FONT_SIZE", 20)] * len(lines)
    gap = theme.get("LINE_GAP", 4)
    fill = _rgb(theme.get("FONT_COLOR"), WHITE)
    glow_c = _rgb(theme.get("GLOW_COLOR"), CYAN)
    sep_c = _rgb(theme.get("SEP_COLOR"), fill)
    seps = theme.get("SEPARATORS", ":")
    name = theme.get("FONT", "geforce/GeForce-Bold.ttf")
    heights = [sz * 0.74 for sz in sizes]          # hauteur visuelle des majuscules / chiffres
    y = (h - (sum(heights) + gap * (len(lines) - 1))) / 2
    for line, sz, hh in zip(lines, sizes, heights):
        f = font(name, round(sz * SS))
        is_sep = line.strip() != "" and all(ch in seps for ch in line.strip())
        col = sep_c if is_sep else fill
        neon_text(c, (w * SS / 2, (y + hh) * SS), line, f, fill=col, glow_color=sep_c if is_sep else glow_c,
                  anchor="ms", glow_alpha=theme.get("GLOW", 0.7))
        y += hh + gap


def value(lcd, background, theme, text, unit=""):
    """Texte principal + unite plus petite, centres ensemble, avec halo."""
    x, y, w, h = theme["X"], theme["Y"], theme["WIDTH"], theme["HEIGHT"]
    box = (x, y, x + w, y + h)
    if theme.get("UPPER"):
        text = text.upper()
    c = _canvas(lcd, background, box)
    rot = theme.get("ROTATE", 0)
    if rot:
        # on couche la zone pour ecrire a l'horizontale, puis on la redresse avant l'envoi
        c = c.rotate(-rot, expand=True)
        w, h = h, w
    if "\n" in text:
        _stacked(c, theme, text.split("\n"), w, h)
        _send(lcd, c, box)
        return
    f_main = font(theme.get("FONT", "geforce/GeForce-Bold.ttf"), theme.get("FONT_SIZE", 28) * SS)
    f_unit = font(theme.get("UNIT_FONT", theme.get("FONT", "geforce/GeForce-Bold.ttf")),
                  theme.get("UNIT_FONT_SIZE", 14) * SS)
    fill = _rgb(theme.get("FONT_COLOR"), WHITE)
    glow_c = _rgb(theme.get("GLOW_COLOR"), CYAN)
    wm, wu = f_main.getlength(text), (f_unit.getlength(unit) + 2 * SS if unit else 0)
    left = (w * SS - wm - wu) / 2
    base = h * SS / 2 + f_main.size * 0.36 + theme.get("BASELINE_OFFSET", 0) * SS
    sep_c = theme.get("SEP_COLOR")
    if sep_c:
        # dessin caractere par caractere : les separateurs (":") prennent SEP_COLOR
        sep_c = _rgb(sep_c, fill)
        xx = left
        for ch in text:
            is_sep = ch in theme.get("SEPARATORS", ":")
            neon_text(c, (xx, base), ch, f_main, fill=sep_c if is_sep else fill,
                      glow_color=sep_c if is_sep else glow_c, anchor="ls", glow_alpha=theme.get("GLOW", 0.7))
            xx += f_main.getlength(ch)
    else:
        neon_text(c, (left, base), text, f_main, fill=fill, glow_color=glow_c, anchor="ls",
                  glow_alpha=theme.get("GLOW", 0.7))
    if unit:
        neon_text(c, (left + wm + 2 * SS, base), unit, f_unit, fill=_rgb(theme.get("UNIT_COLOR"), (170, 220, 255)),
                  glow_color=glow_c, anchor="ls", glow_alpha=theme.get("GLOW", 0.7) * 0.6)
    if rot:
        c = c.rotate(rot, expand=True)
    _send(lcd, c, box)


def segments(lcd, background, theme, pct):
    """Barre a segments lumineux, degrade cyan -> violet -> rose sur la longueur."""
    x, y, w, h = theme["X"], theme["Y"], theme["WIDTH"], theme["HEIGHT"]
    pad = 4
    box = (x - pad, y - pad, x + w + pad, y + h + pad)
    c = _canvas(lcd, background, box)
    n = theme.get("SEGMENTS", 14)
    gap = theme.get("GAP", 2)
    sw = (w - gap * (n - 1)) / n
    lit = round(min(max(pct, 0), 100) / 100 * n)
    if pct > 0 and lit == 0:
        lit = 1
    off_m, off_d = new_mask(c.size)
    on_layer = Image.new("RGBA", c.size, (0, 0, 0, 0))
    on_m, on_d = new_mask(c.size)
    for i in range(n):
        sx = pad + i * (sw + gap)
        r = [round(v * SS) for v in (sx, pad, sx + sw, pad + h)]
        if i < lit:
            m, d = new_mask(c.size)
            d.rounded_rectangle(r, radius=SS, fill=255)
            on_layer.alpha_composite(paint(m, color_at(NEON, i / max(n - 1, 1))))
            on_d.rounded_rectangle(r, radius=SS, fill=255)
        else:
            off_d.rounded_rectangle(r, radius=SS, fill=255)
    c.alpha_composite(paint(off_m, (70, 60, 110), 0.55))
    if lit:
        halo = Image.new("RGBA", c.size, (0, 0, 0, 0))
        blurred = on_layer.filter(ImageFilter.GaussianBlur(2.2 * SS))
        halo.alpha_composite(blurred)
        c.alpha_composite(halo)
        c.alpha_composite(on_layer)
        # reflet clair sur le haut des segments allumes
        hl, hd = new_mask(c.size)
        hd.rectangle([0, pad * SS, c.size[0], round((pad + h * 0.35) * SS)], fill=255)
        c.alpha_composite(paint(Image.composite(hl, Image.new("L", c.size, 0), on_m), WHITE, 0.25))
    _send(lcd, c, box)


def ring(lcd, background, theme, temp, color):
    """Anneau neon : piste sombre + arc proportionnel a la temperature, couleur selon la chaleur."""
    cx, cy, R = theme["X"], theme["Y"], theme["RADIUS"]
    bw = theme.get("WIDTH", 5)
    pad = 6
    box = (cx - R - pad, cy - R - pad, cx + R + pad, cy + R + pad)
    c = _canvas(lcd, background, box)
    o = (R + pad) * SS
    rr = (R - bw / 2) * SS
    bbox = [o - rr, o - rr, o + rr, o + rr]
    lo, hi = theme.get("MIN_VALUE", 0), theme.get("MAX_VALUE", 100)
    pct = min(max((temp - lo) / (hi - lo), 0), 1)
    # piste
    tm, td = new_mask(c.size)
    td.arc(bbox, 0, 360, fill=255, width=round(bw * SS))
    c.alpha_composite(paint(tm, (60, 50, 100), 0.5))
    # arc + bouts arrondis + lueur
    if pct > 0:
        am, ad = new_mask(c.size)
        a0, a1 = -90, -90 + 360 * pct
        ad.arc(bbox, a0, a1, fill=255, width=round(bw * SS))
        for a in (a0, a1):
            px, py = o + rr * math.cos(math.radians(a)), o + rr * math.sin(math.radians(a))
            ad.ellipse([px - bw * SS / 2, py - bw * SS / 2, px + bw * SS / 2, py + bw * SS / 2], fill=255)
        c.alpha_composite(glow(am, color, 3 * SS, 0.9))
        c.alpha_composite(paint(am, color))
        # point lumineux en bout d'arc
        px, py = o + rr * math.cos(math.radians(a1)), o + rr * math.sin(math.radians(a1))
        dm, dd = new_mask(c.size)
        dd.ellipse([px - 1.6 * SS, py - 1.6 * SS, px + 1.6 * SS, py + 1.6 * SS], fill=255)
        c.alpha_composite(paint(dm, WHITE, 0.9))
    # texte : nombre + degre
    f_main = font(theme.get("FONT", "geforce/GeForce-Bold.ttf"), theme.get("FONT_SIZE", 17) * SS)
    f_unit = font(theme.get("FONT", "geforce/GeForce-Bold.ttf"), theme.get("UNIT_FONT_SIZE", 9) * SS)
    txt, unit = f"{int(round(temp))}", "°C"
    wm, wu = f_main.getlength(txt), f_unit.getlength(unit)
    left = o - (wm + wu + SS) / 2
    base = o + f_main.size * 0.36
    neon_text(c, (left, base), txt, f_main, fill=color, glow_color=color, anchor="ls", glow_alpha=0.6)
    neon_text(c, (left + wm + SS, base - f_main.size * 0.38), unit, f_unit, fill=(200, 215, 255),
              glow_color=color, anchor="ls", glow_alpha=0.35)
    _send(lcd, c, box)


# ================= Style HUD holographique =================
from library.stp_style import HOLO, HOLO_DIM, HOLO_TXT, F_LABEL, F_NUM, F_SMALL, temp_color, brackets, ticks, \
    gauge_color, RED, REDLINE  # noqa: E402

_blink = {}


def arc_gauge(lcd, background, theme, pct):
    """Jauge d'utilisation facon compteur : arc gradue qui s'allume en degrade bleu -> rose,
    rouge a partir de REDLINE (75 %), repere en bout d'arc et valeur au centre."""
    cx, cy, R = theme["X"], theme["Y"], theme["RADIUS"]
    a0, a1 = theme.get("ANGLE_START", 135), theme.get("ANGLE_END", 405)
    pad = theme.get("PAD", 14)
    box = (cx - R - pad, cy - R - pad, cx + R + pad, cy + R + pad)
    c = _canvas(lcd, background, box)
    o = (R + pad) * SS
    k = R / 48
    pct = min(max(pct, 0), 100)
    f_end = pct / 100
    ae = a0 + (a1 - a0) * f_end
    end_col = gauge_color(f_end)
    if pct > 0:
        # arc principal : petits segments colores selon leur position sur le cadran
        layer = Image.new("RGBA", c.size, (0, 0, 0, 0))
        steps = max(2, int((ae - a0) / 1.5))
        bb = [o - R * SS, o - R * SS, o + R * SS, o + R * SS]
        for i in range(steps):
            sa = a0 + (ae - a0) * i / steps
            sb = a0 + (ae - a0) * (i + 1) / steps + 0.6
            m, d = new_mask(c.size)
            d.arc(bb, sa, min(sb, ae), fill=255, width=round(4 * k * SS))
            layer.alpha_composite(paint(m, gauge_color((sa - a0) / (a1 - a0))))
        c.alpha_composite(layer.filter(ImageFilter.GaussianBlur(2.5 * SS)))
        c.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.2 * SS)))
        c.alpha_composite(layer)
        # graduations allumees jusqu'a la valeur, meme couleur que le cadran
        n = 40
        tl = Image.new("RGBA", c.size, (0, 0, 0, 0))
        for i in range(int(n * f_end) + 1):
            a = a0 + (a1 - a0) * i / n
            m, d = new_mask(c.size)
            big = i % 5 == 0
            ticks(d, (o, o), (R + 4 * k) * SS, (R + (12 if big else 8) * k) * SS, a, a, 1,
                  round((1.3 if big else 0.9) * k * SS))
            tl.alpha_composite(paint(m, gauge_color(i / n)))
        c.alpha_composite(tl.filter(ImageFilter.GaussianBlur(1.2 * SS)))
        c.alpha_composite(tl)
    # aiguille courte en bout d'arc
    ar = math.radians(ae)
    mm, md = new_mask(c.size)
    r_in, r_out = (R - 8 * k) * SS, (R + 12 * k) * SS
    md.line([(o + r_in * math.cos(ar), o + r_in * math.sin(ar)),
             (o + r_out * math.cos(ar), o + r_out * math.sin(ar))], fill=255, width=round(1.6 * k * SS))
    c.alpha_composite(glow(mm, end_col, 2 * SS, 0.9, passes=1))
    c.alpha_composite(paint(mm, WHITE, 0.95))
    # valeur
    # "100" prend moins de place pour ne pas toucher les chiffres du cadran
    f_main = font(theme.get("FONT", F_NUM), round(theme.get("FONT_SIZE", 22) * (0.78 if pct >= 99.5 else 1)) * SS)
    f_unit = font(theme.get("UNIT_FONT", F_NUM), theme.get("UNIT_FONT_SIZE", 10) * SS)
    txt = f"{int(round(pct))}"
    wm, wu = f_main.getlength(txt), f_unit.getlength("%") + SS
    left = o - (wm + wu) / 2
    base = o + f_main.size * 0.30
    txt_col = RED if f_end >= REDLINE else HOLO_TXT
    neon_text(c, (left, base), txt, f_main, fill=txt_col, glow_color=end_col, anchor="ls", glow_alpha=0.7)
    neon_text(c, (left + wm + SS, base), "%", f_unit, fill=end_col, glow_color=end_col, anchor="ls", glow_alpha=0.4)
    neon_text(c, (o, o + theme.get("LABEL_DY", 15) * SS), theme.get("LABEL", "LOAD"),
              font(F_LABEL, theme.get("LABEL_SIZE", 6) * SS), fill=(120, 165, 200),
              glow_color=None)
    _send(lcd, c, box)


def orb(lcd, background, theme, temp):
    """Orbe de temperature : couleur bleu (froid) -> rouge (chaud) sur l'orbe, ses anneaux et son cadre ;
    au-dela de BLINK_AT, l'eclat alterne a chaque mise a jour (leger clignotement)."""
    cx, cy, R = theme["X"], theme["Y"], theme["RADIUS"]
    pad = 20
    box = (cx - R - pad, cy - R - pad, cx + R + pad, cy + R + pad)
    c = _canvas(lcd, background, box)
    o = (R + pad) * SS
    missing = math.isnan(temp)  # mesure illisible : orbe froid, « N/D » sans unite
    if missing:
        temp = theme.get("MIN_VALUE", 35)
    col = temp_color(temp, theme.get("MIN_VALUE", 35), theme.get("MAX_VALUE", 90))
    hot = not missing and temp >= theme.get("BLINK_AT", 85)
    key = (cx, cy)
    _blink[key] = (not _blink.get(key, True)) if hot else False
    k = 0.45 if _blink[key] else 1.0          # phase "eteinte" du clignotement
    # halo + sphere (degrade radial : coeur clair -> bord sombre teinte)
    hm, hd = new_mask(c.size)
    hd.ellipse([o - R * SS, o - R * SS, o + R * SS, o + R * SS], fill=255)
    c.alpha_composite(glow(hm, col, 7 * SS, 0.55 * k, passes=2))
    yy, xx = np.mgrid[0:c.size[1], 0:c.size[0]]
    d = np.sqrt((xx - o + 0.25 * R * SS) ** 2 + (yy - o + 0.3 * R * SS) ** 2) / (R * SS * 1.25)
    d = np.clip(d, 0, 1)[..., None]
    core = np.array(lerp(col, WHITE, 0.35), float)
    edge = np.array([v * 0.18 for v in col], float)
    rgb = core * (1 - d) ** 1.6 + edge * (1 - (1 - d) ** 1.6)
    sphere = Image.fromarray(rgb.astype(np.uint8), "RGB").convert("RGBA")
    sphere.putalpha(hm.point(lambda v: int(v * (0.9 * k + 0.1))))
    c.alpha_composite(sphere)
    # anneau fin sur le bord de l'orbe + anneau segmente exterieur
    rm, rd = new_mask(c.size)
    rd.ellipse([o - R * SS, o - R * SS, o + R * SS, o + R * SS], outline=255, width=round(1.1 * SS))
    r2 = (R + 6) * SS
    for a in range(-80, 280, 90):
        rd.arc([o - r2, o - r2, o + r2, o + r2], a, a + 70, fill=255, width=round(1.4 * SS))
    ticks(rd, (o, o), (R + 10) * SS, (R + 12.5) * SS, 0, 360, 36, round(0.6 * SS))
    c.alpha_composite(glow(rm, col, 2 * SS, 0.8 * k, passes=1))
    c.alpha_composite(paint(rm, col, 0.5 + 0.5 * k))
    # cadre en equerre colore par la temperature
    bm, bd = new_mask(c.size)
    e = (R + 17) * SS
    brackets(bd, (o - e, o - e, o + e, o + e), 7 * SS, round(1.2 * SS))
    c.alpha_composite(glow(bm, col, 2 * SS, 0.8 * k, passes=1))
    c.alpha_composite(paint(bm, col, 0.55 + 0.45 * k))
    # valeur
    f_main = font(theme.get("FONT", F_NUM), theme.get("FONT_SIZE", 17) * SS)
    f_unit = font(theme.get("UNIT_FONT", F_NUM), theme.get("UNIT_FONT_SIZE", 8) * SS)
    txt, unit = ("N/D", "") if missing else (f"{int(round(temp))}", "°C")
    wm, wu = f_main.getlength(txt), f_unit.getlength(unit)
    left = o - (wm + wu + (SS if unit else 0)) / 2
    base = o + f_main.size * 0.34
    neon_text(c, (left, base), txt, f_main, fill=WHITE, glow_color=(0, 0, 0), anchor="ls", glow_alpha=0.7)
    neon_text(c, (left + wm + SS, base - f_main.size * 0.38), unit, f_unit, fill=WHITE, glow_color=(0, 0, 0),
              anchor="ls", glow_alpha=0.6)
    neon_text(c, (o, o + (R + 17) * SS), theme.get("LABEL", "TEMP"),
              font(F_LABEL, theme.get("LABEL_SIZE", 6) * SS), fill=col,
              glow_color=None)
    _send(lcd, c, box)

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Genere les themes res/themes/STP9_1 a STP9_9 (theme.yaml, background.png, preview.png) et les icones au choix.
# Usage : .venv\Scripts\python.exe tools\stp_build_screens.py
import datetime
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import library.stp_screens as screens  # noqa: E402

YAML = """---
author: "STP Dashboard"
# Configuration STP {n} : {name}. Fichier genere par tools/stp_build_screens.py (dessin : library/stp_screens.py)
STP_SCREEN: {n}
display:
  DISPLAY_SIZE: 3.5"
  DISPLAY_ORIENTATION: landscape
  DISPLAY_RGB_LED: 110, 225, 255
static_images:
  BACKGROUND:
    PATH: background.png
    X: 0
    Y: 0
    WIDTH: 480
    HEIGHT: 320
STATS:
  DATE:
    INTERVAL: 1
"""


class FakeLcd:
    def __init__(self, background):
        self.screen = Image.open(background).convert("RGB")
        self.bytes = 0

    def open_image(self, path):
        return Image.open(path)

    def DisplayPILImage(self, img, x, y):
        self.screen.paste(img, (x, y))
        self.bytes += img.width * img.height * 2


def sample_values():
    random.seed(4)
    v = screens.format_date(datetime.datetime.now())
    v.update(cpu=23, ct=54, gpu=41, gt=62, ram=48, ramgo="7,7 Go", vram=28, vramgo="2,2 Go", ssd=63,
             down="12 Mo/s", up="1 Mo/s", uptime="4 h 12")
    for key, last in (("hcpu", 23), ("hgpu", 41)):
        h = [last]
        for _ in range(40):
            h.insert(0, min(max(h[0] + random.randint(-11, 11), 4), 96))
        v[key] = tuple(h)
    return v


def build_icons():
    out = ROOT / "res" / "icons" / "stp-dashboard" / "choix"
    out.mkdir(parents=True, exist_ok=True)
    logo = Image.open(screens.SOURCE / "Logo STP + ombre.png").convert("RGBA")
    logo = logo.crop(logo.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox())
    logo.thumbnail((920, 920), Image.LANCZOS)
    variants = (("1 Original", (6, 12, 28), None), ("2 Cyan", (3, 16, 26), (0, 229, 255)),
                ("3 Rose", (26, 4, 22), (255, 46, 196)), ("4 Or", (22, 8, 2), (255, 190, 60)),
                ("5 Rouge", (14, 2, 2), (255, 55, 50)), ("6 Blanc sur violet", (62, 30, 130), (255, 255, 255)))
    for name, back, color in variants:
        icon = Image.new("RGBA", (1024, 1024))
        ImageDraw.Draw(icon).rounded_rectangle([0, 0, 1023, 1023], radius=200, fill=back + (255,))
        mark = logo
        if color:
            mark = Image.new("RGBA", logo.size, color + (255,))
            # l'ombre sombre du logo est ecartee pour que les lettres restent lisibles
            r, g, b, a = logo.split()
            value = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: max(0, min(255, (v - 60) * 4)))
            mark.putalpha(ImageChops.multiply(a, value))
        icon.alpha_composite(mark, ((1024 - logo.width) // 2, (1024 - logo.height) // 2))
        icon = icon.resize((256, 256), Image.LANCZOS)
        icon.save(out / f"{name}.png")
        icon.save(out / f"{name}.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])


if __name__ == "__main__":
    for n, (name, _, _) in screens.SCREENS.items():
        folder = ROOT / "res" / "themes" / f"STP9_{n}"
        folder.mkdir(exist_ok=True)
        (folder / "theme.yaml").write_text(YAML.format(n=n, name=name), encoding="utf-8")
        screens.make_background(n).save(folder / "background.png")
        lcd = FakeLcd(folder / "background.png")
        screens.render(lcd, n, str(folder / "background.png"), sample_values())
        lcd.screen.save(folder / "preview.png")
        print("OK", folder.name, name)
    build_icons()
    print("OK icones")

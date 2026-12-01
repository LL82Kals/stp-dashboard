# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Apercu hors ecran du theme STP : fond + widgets dynamiques avec des valeurs d'exemple.
# Usage : .venv\Scripts\python.exe tools\stp_preview.py [sortie.png] [cpu% gpu% cpuT gpuT]
import sys
from datetime import datetime
from pathlib import Path

import babel.dates
import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import library.stp_widgets as w  # noqa: E402

THEME = ROOT / "res" / "themes" / "STP"
out = Path(sys.argv[1]) if len(sys.argv) > 1 else THEME / "preview.png"
cpu, gpu, ct, gt = (float(v) for v in sys.argv[2:6]) if len(sys.argv) > 5 else (23, 71, 48, 78)


class FakeLcd:
    def __init__(self):
        self.screen = Image.open(THEME / "background.png").convert("RGB")

    def open_image(self, path):
        return Image.open(path)

    def DisplayPILImage(self, img, x, y):
        self.screen.paste(img, (x, y))


lcd = FakeLcd()
t = yaml.safe_load((THEME / "theme.yaml").read_text(encoding="utf-8"))["STATS"]
bg = str(THEME / "background.png")


blink = "--blink" in sys.argv
for key, pct, temp in (("CPU", cpu, ct), ("GPU", gpu, gt)):
    s = t[key]
    w.arc_gauge(lcd, bg, s["PERCENTAGE"]["GRAPH"], pct)
    w.orb(lcd, bg, s["TEMPERATURE"]["RADIAL"], temp)
    if blink:  # 2e mise a jour = phase attenuee du clignotement
        w.orb(lcd, bg, s["TEMPERATURE"]["RADIAL"], temp)

now = datetime.now()
w.value(lcd, bg, t["DATE"]["DAY"]["TEXT"], babel.dates.format_date(now, format=t["DATE"]["DAY"]["TEXT"].get("FORMAT", "full"), locale="fr_FR"))
w.value(lcd, bg, t["DATE"]["HOUR"]["TEXT"], babel.dates.format_time(now, format=t["DATE"]["HOUR"]["TEXT"].get("FORMAT", "HH:mm:ss"), locale="fr_FR"))
lcd.screen.save(out)
print("OK", out)

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Genere les themes dynamiques res/themes/STPD_1 a STPD_11 (theme.yaml, background.png, preview.png).
# Usage : .venv\Scripts\python.exe tools\stp_build_dynamic.py
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import library.stp_dynamic as dyn  # noqa: E402
from stp_build_screens import YAML, sample_values  # noqa: E402


def preview(number, background, seconds=4.0, step=0.2):
    random.seed(number)
    values = sample_values()
    values.update(cpu=38, gpu=71, ct=58, gt=74, date_short=f"{values['day'][:3]}. {values['short']}")
    state = dyn.State(values)
    for _ in range(int(seconds / step)):
        state.step(values, step)
        image = dyn.draw(number, background, state, step)
    return image


if __name__ == "__main__":
    for n, name in dyn.NAMES.items():
        folder = ROOT / "res" / "themes" / f"STPD_{n}"
        folder.mkdir(exist_ok=True)
        text = YAML.format(n=n, name=name).replace("STP_SCREEN:", "STP_DYNAMIC:")
        text = text.replace("# Configuration STP", "# Configuration STP dynamique").replace(
            "tools/stp_build_screens.py (dessin : library/stp_screens.py)",
            "tools/stp_build_dynamic.py (dessin : library/stp_dynamic.py)")
        (folder / "theme.yaml").write_text(text, encoding="utf-8")
        background = dyn.make_background(n)
        background.save(folder / "background.png")
        preview(n, background).save(folder / "preview.png")
        print("OK", folder.name, name)

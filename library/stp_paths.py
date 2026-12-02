# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# STP Dashboard (2026) : nom, version et emplacements. Les ressources sont a cote du programme (lecture seule),
# les reglages et le journal dans le profil de l'utilisateur quand le programme est installe.
import os
import shutil
import sys
from pathlib import Path

import yaml

APP = "STP Dashboard"
VERSION = "1.0.0-beta.2"
FROZEN = getattr(sys, "frozen", False)
RES = Path(__file__).resolve().parent.parent


def _data_dir() -> Path:
    if os.environ.get("STPDASH_DATA"):
        return Path(os.environ["STPDASH_DATA"])
    if FROZEN:
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP
    return RES  # depuis les sources : tout reste dans le dossier du projet


DATA = _data_dir()
CONFIG = DATA / "config.yaml"
LOG = DATA / "log.log"
DEFAULT_CONFIG = RES / "packaging" / "config.default.yaml"


def _valid(path: Path) -> bool:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        theme = str(data["config"]["THEME"])
        data["config"]["COM_PORT"], data["display"]["REVISION"], data["display"]["BRIGHTNESS"]
        return (RES / "res" / "themes" / theme / "theme.yaml").is_file()
    except Exception:
        return False


def ensure_data():
    """Cree le dossier de donnees ; remet les reglages par defaut s'ils sont absents ou abimes."""
    DATA.mkdir(parents=True, exist_ok=True)
    if not _valid(CONFIG) and DEFAULT_CONFIG.is_file():
        if CONFIG.exists():
            shutil.copyfile(CONFIG, CONFIG.with_suffix(".yaml.bak"))
        shutil.copyfile(DEFAULT_CONFIG, CONFIG)


ensure_data()

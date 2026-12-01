# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# STP Dashboard (2026) : etat de l'ecran, partage entre le programme d'affichage et la fenetre de reglages.
import os

from library.log import logger
from library.stp_paths import DATA

FILE = DATA / "status.txt"
MESSAGES = {
    "ok": "Écran connecté.",
    "absent": "Écran non détecté. Branchez son câble USB : il s'allumera tout seul.",
    "busy": "Écran occupé par un autre logiciel (par exemple Turing System Monitor). Fermez ce logiciel.",
}
listeners = []
_current = None


def set_status(state: str):
    global _current
    if state == _current:
        return
    previous, _current = _current, state
    logger.info("Screen status: %s" % state)
    try:
        temporary = FILE.with_suffix(".tmp")
        temporary.write_text(state, encoding="utf-8")
        os.replace(temporary, FILE)
    except OSError:
        pass
    for listener in listeners:
        try:
            listener(state, previous)
        except Exception as e:
            logger.error("Status listener failed: %s" % e)


def read_status() -> str:
    try:
        return FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""

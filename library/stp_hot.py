# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Rafraichissement des configurations STP (classique, fixes 1 a 9 et dynamiques) par un seul fil, avec rechargement a chaud :
# quand la ligne THEME de config.yaml change, le theme est remplace sans redemarrer le programme.
# Un seul fil dessine : le theme ne peut donc pas changer au milieu d'une image.
import sys
import threading
import time
import traceback

import library.config as config
import library.scheduler as scheduler
import library.stats as stats
import library.stp_dynamic as dynamic
import library.stp_screens as screens
from library.display import display
from library.log import logger

CONFIG_FILE = config.CONFIG_FILE
PERIOD = 1.0  # secondes entre deux mesures
POLL = 0.1  # secondes entre deux lectures de la date de config.yaml
ANIMATION_POLL = 0.03  # idem pendant une animation (limite aussi le nombre d'images par seconde)


def _read_config():
    """Date et contenu de config.yaml ; Windows refuse brievement la lecture pendant qu'un autre processus le remplace."""
    for attempt in range(20):
        try:
            return CONFIG_FILE.stat().st_mtime, config.load_yaml(CONFIG_FILE)
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def is_stp(theme: str) -> bool:
    return theme == "STP" or theme.startswith(("STP9_", "STPD_"))


def _refresh(gpu: bool):
    if config.THEME_DATA.get("STP_SCREEN"):
        stats.Date.stats()  # dessine tout l'ecran
        return
    stats.CPU.percentage()
    stats.CPU.temperature()
    if gpu:
        stats.Gpu.stats()
    stats.Date.stats()


def _wait_queue(timeout: float = 10):
    """Laisse partir les images deja en file : aucune donnee n'est retiree au milieu d'un envoi."""
    queue = display.lcd.update_queue
    end = time.monotonic() + timeout
    while queue is not None and not queue.empty() and time.monotonic() < end:
        time.sleep(0.05)
    return queue is None or queue.empty()


def _switch(theme: str):
    """Charge le nouveau theme et envoie son fond. Leve une exception (sans rien changer) s'il est illisible."""
    folder = config.MAIN_DIRECTORY / "res" / "themes" / theme
    config.load_yaml(folder / "theme.yaml")
    if not (folder / "background.png").exists():
        raise FileNotFoundError(folder / "background.png")
    if not _wait_queue():
        raise TimeoutError("screen is busy, theme will be applied later")
    # verrou de la file : pas de mise en veille / reveil au milieu du changement
    with display.lcd.update_queue_mutex:
        config.CONFIG_DATA["config"]["THEME"] = theme
        config.load_theme()
        display.lcd.image_cache.clear()
        display.lcd.__dict__.pop("stp_sent", None)
        display.display_static_images()


def _report(theme: str, changed_at: float):
    logger.info("Theme %s displayed %.2f s after config change" % (theme, time.time() - changed_at))


_stall = {"head": None, "since": 0.0}


def _watch_queue():
    """Ecrit dans le journal la position de chaque fil si la file d'envoi n'avance plus depuis 8 s."""
    queue = display.lcd.update_queue
    if queue is None:
        return
    with queue.mutex:
        head = queue.queue[0] if queue.queue else None
    if head is None or head is not _stall["head"]:
        _stall.update(head=head, since=time.monotonic())
    elif time.monotonic() - _stall["since"] > 8:
        names = {t.ident: t.name for t in threading.enumerate()}
        stacks = "".join(f"--- {names.get(i, i)}\n" + "".join(traceback.format_stack(f))
                         for i, f in sys._current_frames().items())
        logger.error("Display queue is stalled (%d requests)\n%s" % (queue.qsize(), stacks))
        _stall["since"] = time.monotonic() + 600  # une trace toutes les 10 minutes au plus


def _changed(seen) -> bool:
    try:
        return CONFIG_FILE.stat().st_mtime != seen
    except PermissionError:
        return True


def _run():
    gpu = stats.Gpu.is_available()
    seen = None
    next_refresh = 0.0
    player = None  # animation de la configuration dynamique affichee
    while not scheduler.STOPPING:
        if getattr(display.lcd, "stp_offline", False):
            time.sleep(0.5)  # ecran debranche : rien n'est ajoute a la file
            continue
        try:
            _watch_queue()
            changed_at = None
            mtime = seen
            if seen is None or _changed(seen):
                mtime, data = _read_config()
                theme = data["config"]["THEME"]
                if theme != config.CONFIG_DATA["config"]["THEME"] and is_stp(theme):
                    _switch(theme)
                    player = None
                    changed_at, next_refresh = mtime, 0.0
                seen = mtime
            if getattr(display.lcd, "stp_redraw", False):
                # l'ecran a decroche puis repondu de nouveau : tout renvoyer
                display.turn_on()
                _switch(config.CONFIG_DATA["config"]["THEME"])
                display.lcd.stp_redraw = False
                player = None
                next_refresh = 0.0
            number = config.THEME_DATA.get("STP_DYNAMIC")
            if number or time.monotonic() >= next_refresh:
                next_refresh = time.monotonic() + PERIOD
                if number:
                    if player is None:
                        player = dynamic.Player(display.lcd, number, stats.get_theme_file_path("background.png"),
                                                lambda: screens.read_values(stats.sensors))
                    rate = player.step()
                    if rate:
                        logger.info("Theme %s animation: %.1f frames/s" % (config.CONFIG_DATA["config"]["THEME"], rate))
                else:
                    _refresh(gpu)
                if changed_at:
                    # execute par la file d'envoi une fois le fond et les premieres valeurs transmis
                    report = [config.CONFIG_DATA["config"]["THEME"], changed_at]
                    if display.lcd.update_queue is None:
                        _report(*report)
                    else:
                        display.lcd.update_queue.put((_report, report))
        except Exception as e:
            logger.error("STP refresh failed: %s" % str(e))
            time.sleep(PERIOD)
        time.sleep(ANIMATION_POLL if config.THEME_DATA.get("STP_DYNAMIC") else POLL)


def start():
    threading.Thread(target=_run, name="STP_Refresh", daemon=True).start()

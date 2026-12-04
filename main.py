#!/usr/bin/env python
# SPDX-License-Identifier: GPL-3.0-or-later
#
# turing-smart-screen-python - a Python system monitor and library for USB-C displays like Turing Smart Screen or XuanFang
# https://github.com/mathoudebine/turing-smart-screen-python/
#
# Copyright (C) 2021 Matthieu Houdebine (mathoudebine)
# Copyright (C) 2022 Rollbacke
# Copyright (C) 2022 Ebag333
# Copyright (C) 2022 w1ld3r
# Copyright (C) 2022 Charles Ferguson (gerph)
# Copyright (C) 2022 Russ Nelson (RussNelson)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
# Modified in 2026 for STP Dashboard (see THIRD-PARTY.txt).

# STP Dashboard: display engine (modified in 2026 from turing-smart-screen-python's main program, Windows only)

import atexit
import ctypes
import locale
import os
import signal
import subprocess
import sys
import time

import threading

import pystray
import win32api
import win32con
import win32event
import win32gui
import winerror
from PIL import Image

from library import stp_paths
from library.log import logger
from library import stp_update
from library.stp_status import MESSAGES, listeners

MUTEX_NAME = "Local\\STPDashboardEngine" + os.environ.get("STPDASH_INSTANCE", "")
WINDOW_CLASS = "STPDashboardEngineWindow" + os.environ.get("STPDASH_INSTANCE", "")
display = None  # created once the tray icon is shown: it waits for the screen
tray_icon = None


def clean_stop(*_):
    """Turn the screen off (if connected) and exit"""
    try:
        if display is not None and not getattr(display.lcd, "stp_offline", False):
            display.sleep_off()
    except Exception as e:
        logger.error("Could not turn display off: %s" % e)
    import library.scheduler as scheduler
    scheduler.STOPPING = True
    if tray_icon:
        tray_icon.visible = False
    logger.info("Program exits")
    # We force the exit to avoid waiting for other scheduled tasks: they may have a long delay!
    os._exit(0)


def open_window(argument: str):
    """Settings or About window, in a separate process so that the display keeps running"""
    if stp_paths.FROZEN:
        command = [sys.executable, argument]
    else:
        command = [sys.executable, str(stp_paths.RES / "stp_launcher.py"), argument]
    subprocess.Popen(command, cwd=str(stp_paths.RES))


def on_status(state, previous):
    if tray_icon is None:
        return
    tray_icon.title = stp_paths.APP if state == "ok" else "%s : écran non disponible" % stp_paths.APP
    if state != "ok":
        tray_icon.notify(MESSAGES[state], stp_paths.APP)
    elif previous is not None:
        tray_icon.notify(MESSAGES[state], stp_paths.APP)


def on_window_message(hwnd, msg, wparam, lparam):
    if msg == win32con.WM_POWERBROADCAST:
        if wparam == win32con.PBT_APMSUSPEND:
            logger.info("Computer is going to sleep, display will turn off")
            display.sleep_off()
        elif wparam == win32con.PBT_APMRESUMEAUTOMATIC:
            logger.info("Computer is resuming from sleep, display will turn on")
            display.wake_up()
        return True
    if msg == win32con.WM_QUERYENDSESSION:
        return True  # accept the shutdown, the program stops on WM_ENDSESSION
    if msg == win32con.WM_ENDSESSION and not wparam:
        return 0  # shutdown cancelled
    clean_stop()


update_found = {}


def watch_updates():
    """Une minute apres le lancement puis une fois par jour : previent pres de l'horloge d'une nouvelle version."""
    time.sleep(60)
    while True:
        try:
            update = stp_update.check(stp_paths.VERSION) if stp_update.enabled() else None
            if update and update["version"] != update_found.get("version"):
                update_found.update(update)
                logger.info("Update available: %s" % update["version"])
                if tray_icon:
                    tray_icon.update_menu()
                    tray_icon.notify("Nouvelle version %s : clic droit sur l'icône pour l'installer." % update["version"],
                                     stp_paths.APP)
        except Exception as e:
            logger.info("Update check failed: %s" % e)
        time.sleep(24 * 3600)


def run():
    global display, tray_icon

    mutex = win32event.CreateMutex(None, False, MUTEX_NAME)  # kept until the process ends
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return

    os.chdir(stp_paths.RES)
    try:
        locale.setlocale(locale.LC_ALL, '')
    except locale.Error:
        pass
    logger.info("%s %s starting (Python %s)" % (stp_paths.APP, stp_paths.VERSION, sys.version.split()[0]))

    try:
        tray_icon = pystray.Icon(
            name=stp_paths.APP,
            title=stp_paths.APP,
            icon=Image.open(stp_paths.RES / "res" / "icons" / "stp-dashboard" / "64.png"),
            menu=pystray.Menu(
                pystray.MenuItem('Configuration', lambda *_: open_window("--settings"), default=True),
                pystray.MenuItem('À propos', lambda *_: open_window("--about")),
                pystray.MenuItem(lambda _: 'Installer la version %s' % update_found.get('version', ''),
                                 lambda *_: open_window("--settings"), visible=lambda _: bool(update_found)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem('Quitter', lambda *_: clean_stop())))
        tray_icon.run_detached(setup=lambda icon: setattr(icon, "visible", True))
        if stp_paths.FROZEN:
            threading.Thread(target=watch_updates, daemon=True).start()
        time.sleep(0.5)
        listeners.append(on_status)
    except Exception as e:
        tray_icon = None
        logger.warning("Tray icon is not available: %s" % e)

    signal.signal(signal.SIGINT, clean_stop)
    signal.signal(signal.SIGTERM, clean_stop)
    # Be notified of Windows shutdown before other processes
    ctypes.windll.kernel32.SetProcessShutdownParameters(0x3FF, 0)

    # Waits here until the screen is plugged in
    from library.display import display as screen
    import library.scheduler as scheduler
    display = screen
    atexit.register(clean_stop)

    display.initialize_display()
    scheduler.QueueHandler()
    display.display_static_images()
    display.display_static_text()
    waited = 0.0
    while not scheduler.is_queue_empty() and waited < 10:
        time.sleep(0.1)
        waited += 0.1

    logger.info("Starting system monitoring")
    from library import stp_hot
    stp_hot.start()

    # Hidden window receiving shutdown, logoff, sleep and "please quit" messages
    wndclass = win32gui.WNDCLASS()
    wndclass.hInstance = win32api.GetModuleHandle(None)
    wndclass.lpszClassName = WINDOW_CLASS
    wndclass.lpfnWndProc = {message: on_window_message for message in (
        win32con.WM_QUERYENDSESSION, win32con.WM_ENDSESSION, win32con.WM_QUIT, win32con.WM_DESTROY,
        win32con.WM_CLOSE, win32con.WM_POWERBROADCAST)}
    window_class = win32gui.RegisterClass(wndclass)
    win32gui.CreateWindowEx(win32con.WS_EX_LEFT, window_class, WINDOW_CLASS, 0, 0, 0, win32con.CW_USEDEFAULT,
                            win32con.CW_USEDEFAULT, 0, 0, wndclass.hInstance, None)
    while True:
        win32gui.PumpWaitingMessages()
        time.sleep(0.5)


if __name__ == "__main__":
    run()

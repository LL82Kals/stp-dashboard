# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Batterie de tests STP Dashboard, sans ecran ni capteurs reels (liaison serie et capteurs simules).
# Usage : .venv\Scripts\python tests\stp\test_beta.py [tours_de_changement]
import math
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="stpdash_test_"))
os.environ["STPDASH_DATA"] = str(TMP)
os.environ["STPDASH_INSTANCE"] = "test"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5

(TMP / "config.yaml").write_text("pas: [valide", encoding="utf-8")  # reglages abimes au depart

import psutil
import serial
import serial.tools.list_ports

from library import stp_paths

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("OK     " if ok else "ECHEC  ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def wait(condition, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


check("reglages abimes remplaces par les reglages par defaut",
      "THEME: STP9_2" in stp_paths.CONFIG.read_text(encoding="utf-8") and (TMP / "config.yaml.bak").exists())


class Port:
    def __init__(self, device, vid=0x1A86, pid=0x5722, sn="USB35INCHIPSV2"):
        self.device, self.vid, self.pid, self.serial_number = device, vid, pid, sn


class World:
    plugged = False
    busy = False
    port = "COM17"
    bytes = 0
    opened = []


class FakeSerial:
    def __init__(self, port, *args, **kwargs):
        if not World.plugged or port != World.port:
            raise serial.SerialException(f"could not open port {port}: FileNotFoundError")
        if World.busy:
            raise serial.SerialException(f"could not open port {port}: PermissionError(13, 'Access denied')")
        self.port, self.closed, self.write_timeout = port, False, 5
        World.opened.append(port)

    def _alive(self):
        if self.closed or not World.plugged or self.port != World.port:
            raise serial.SerialException("device disconnected")

    def write(self, data):
        self._alive()
        World.bytes += len(data)
        time.sleep(len(data) / 1_500_000)

    def read(self, size):
        self._alive()
        return bytes([1] * size)

    def reset_input_buffer(self):
        self._alive()

    def close(self):
        self.closed = True


serial.Serial = FakeSerial
serial.tools.list_ports.comports = lambda: ([Port("COM1", 0, 0, None)] + ([Port(World.port)] if World.plugged else []))
import library.lcd.lcd_comm_rev_a as rev_a

rev_a.comports = serial.tools.list_ports.comports
from library.log import logger
import logging

errors = []


class Catch(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.ERROR:
            errors.append(record.getMessage())


logger.addHandler(Catch())
from library.stp_status import read_status

# --- ecran absent au demarrage
holder = {}
starter = threading.Thread(target=lambda: holder.update(m=__import__("library.display").display), daemon=True)
starter.start()
check("ecran absent au demarrage : etat « absent », pas d'arret", wait(lambda: read_status() == "absent") and starter.is_alive())
World.plugged, World.busy = True, True
check("port occupe par un autre logiciel : etat « busy »", wait(lambda: read_status() == "busy"))
World.busy = False
starter.join(15)
check("branchement : port detecte automatiquement (COM17)", not starter.is_alive() and World.opened[-1:] == ["COM17"])
from library.display import display
import library.config as config
import library.scheduler as scheduler
import library.stats as stats
import library.stp_dynamic as dynamic
import library.stp_screens as screens

nan = math.nan


class Machine:
    """Capteurs simules ; chaque profil = une autre machine."""
    profile = "nvidia"
    PROFILES = {  # charge CPU, temp CPU, (charge GPU, vram %, vram Mo, total, temp GPU)
        "nvidia": (35, 62, (50, 40, 3200, 8192, 66)),
        "tres chaud": (100, 95, (100, 99, 8100, 8192, 90)),
        "amd": (20, 55, (70, 30, 4900, 16384, 70)),
        "intel integre sans temperature": (15, 50, (12, nan, 800, nan, nan)),
        "sans carte graphique": (40, 58, (nan, nan, nan, nan, nan)),
        "sans droits administrateur": (25, nan, (30, 20, 1600, 8192, 55)),
        "aucun capteur": (nan, nan, (nan, nan, nan, nan, nan)),
    }


class Sensors:
    class Cpu:
        percentage = staticmethod(lambda interval=None: Machine.PROFILES[Machine.profile][0])
        temperature = staticmethod(lambda: Machine.PROFILES[Machine.profile][1])

    class Gpu:
        stats = staticmethod(lambda: Machine.PROFILES[Machine.profile][2])
        fps = staticmethod(lambda: -1)
        fan_percent = staticmethod(lambda: nan)
        frequency = staticmethod(lambda: nan)
        is_available = staticmethod(lambda: not math.isnan(Machine.PROFILES[Machine.profile][2][0]))


stats.sensors = Sensors
themes = ["STP"] + [f"STP9_{n}" for n in screens.SCREENS] + [f"STPD_{n}" for n in dynamic.NAMES]
check("21 configurations presentes", len(themes) == 21 and all((ROOT / "res/themes" / t / "background.png").exists() for t in themes))

# --- rendu de toutes les configurations sur chaque type de machine
from PIL import Image

for profile in Machine.PROFILES:
    Machine.profile = profile
    failed = []
    for n in screens.SCREENS:
        try:
            v = screens.read_values(Sensors)
            base = Image.open(ROOT / f"res/themes/STP9_{n}/background.png").convert("RGB")
            for box, keys, fn in screens.SCREENS[n][1](screens.Screen(Image.new("RGB", (480, 320)))):
                fn(screens.Screen(base, box), v)
        except Exception as e:
            failed.append(f"STP9_{n}: {e!r}")
    for n in dynamic.NAMES:
        try:
            v = screens.read_values(Sensors)
            v["date_short"] = "LUN. 1 DEC"
            base = Image.open(ROOT / f"res/themes/STPD_{n}/background.png").convert("RGB")
            state = dynamic.State(v)
            for _ in range(4):
                state.step(v, 0.3)
                dynamic.draw(n, base, state, 0.3)
        except Exception as e:
            failed.append(f"STPD_{n}: {e!r}")
    check(f"20 rendus : {profile}", not failed, "; ".join(failed[:4]))
v = screens.read_values(Sensors)
check("mesure absente affichee « N/D »", screens.clean(f"{v['ct']}°C") == "N/D" and v["vramgo"] == "N/D")

# --- moteur complet : changements a chaud repetes
Machine.profile = "nvidia"
import stp_app

display.initialize_display()
scheduler.QueueHandler()
display.display_static_images()
from library import stp_hot

stp_hot.start()
process = psutil.Process()
peak = [0]


def monitor():
    while True:
        peak[0] = max(peak[0], display.lcd.update_queue.qsize())
        time.sleep(0.02)


threading.Thread(target=monitor, daemon=True).start()


def switch(theme):
    stp_app.write_theme(stp_paths.CONFIG, theme)
    return wait(lambda: config.CONFIG_DATA["config"]["THEME"] == theme, 25)


memory, slow, errors[:] = [], [], []
started = time.monotonic()
for round_ in range(ROUNDS):
    Machine.profile = list(Machine.PROFILES)[round_ % len(Machine.PROFILES)]
    for theme in themes:
        if not switch(theme):
            slow.append(theme)
        time.sleep(0.8)
    memory.append(process.memory_info().rss / 2 ** 20)
    print(f"  tour {round_ + 1}/{ROUNDS} : {memory[-1]:.0f} Mo, file max {peak[0]}", flush=True)
check(f"{ROUNDS * len(themes)} changements a chaud appliques", not slow, f"{time.monotonic() - started:.0f} s {slow[:5]}")
check("aucune erreur au journal pendant les changements", not errors, errors[:3])
check("file d'envoi bornee (moins de 1500 paquets)", peak[0] < 1500, f"max {peak[0]}")
if len(memory) >= 4:
    growth = memory[-1] - memory[len(memory) // 2]
    check("memoire stable (moins de 25 Mo de plus sur la 2e moitie)", growth < 25, f"{memory[0]:.0f} -> {memory[-1]:.0f} Mo")
for i in range(60):
    stp_app.write_theme(stp_paths.CONFIG, themes[i % len(themes)])
    time.sleep(0.05)
check("60 changements en rafale : le dernier choix s'affiche", switch("STPD_3") and not errors, errors[:3])


errors[:] = []
for profile in Machine.PROFILES:  # theme « STP » classique sur chaque machine
    Machine.profile = profile
    switch("STPD_1")
    switch("STP")
    time.sleep(2.5)
check("theme STP classique sur chaque type de machine", not errors, errors[:3])
Machine.profile = "nvidia"


# --- veille / reveil
def drawing():
    before = World.bytes
    return wait(lambda: World.bytes > before + 2000, 15)


ok = True
for _ in range(10):
    display.sleep_off()
    time.sleep(0.3)
    before = World.bytes
    time.sleep(0.5)
    ok &= World.bytes == before
    display.wake_up()
    ok &= drawing()
check("10 mises en veille / reveils : rien n'est envoye en veille, reprise ensuite", ok)
display.wake_up()
check("reveil sans veille prealable", drawing())

# --- debranchement
for cycle, port in enumerate(("COM17", "COM23", "COM17")):
    World.plugged = False
    ok = wait(lambda: read_status() == "absent")
    for theme in themes[:6]:  # changements demandes ecran debranche
        stp_app.write_theme(stp_paths.CONFIG, theme)
        time.sleep(0.2)
    size = display.lcd.update_queue.qsize()
    time.sleep(3)
    ok &= display.lcd.update_queue.qsize() <= size
    World.port, World.plugged = port, True
    ok &= wait(lambda: read_status() == "ok") and drawing() and wait(lambda: config.CONFIG_DATA["config"]["THEME"] == themes[5])
    check(f"debranchement puis rebranchement sur {port} : reprise, file stable", ok, f"file {size}")

# veille avec ecran debranche pendant la veille, rebranche apres le reveil
display.sleep_off()
World.plugged = False
display.wake_up()
ok = wait(lambda: read_status() == "absent")
World.plugged = True
check("ecran debranche pendant la veille : reprise", ok and wait(lambda: read_status() == "ok") and drawing())
check("le fil d'affichage et la file tournent toujours", {"STP_Refresh", "Queue_Handler"} <= {t.name for t in threading.enumerate()})

# --- tache planifiee
import xml.dom.minidom
import stp_launcher

xml_text = stp_launcher.task_xml(True, r"C:\Program Files\A & B\STPDashboard.exe")
xml.dom.minidom.parseString(xml_text.replace('encoding="UTF-16"', ""))
check("definition de la tache planifiee valide, sans utilisateur fige", "S-1-5-32-545" in xml_text and "UserId" not in xml_text)

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} tests reussis", flush=True)
os._exit(1 if failed else 0)

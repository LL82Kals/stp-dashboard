# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Temperature du processeur : memoire partagee de LibreHardwareService simulee (aucun service ni pilote installe).
# Usage : .venv\Scripts\python tests\stp\test_capteurs.py [planche.png]
import ctypes
import json
import math
import mmap
import os
import struct
import sys
import tempfile
import time
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="stpdash_capteurs_"))
os.environ["STPDASH_DATA"] = str(TMP / "profil")
os.environ["STPDASH_SENSOR_MAP"] = f"Local\\stpdash_test_{os.getpid()}"
os.environ["STPDASH_INSTANCE"] = "test"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from PIL import Image, ImageDraw

from library import stp_cpu_sensor as cpu
from library import stp_dynamic as dynamic
from library import stp_screens as screens
from library import stp_widgets
import stp_launcher

results = []
nan = math.nan


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("OK     " if ok else "ECHEC  ") + name + (f"  [{detail}]" if detail else ""), flush=True)


class Service:
    """Imite l'ecriture du service : en-tete de MemoryMappedSensors.cs puis objets JSON separes par un octet nul."""

    def __init__(self):
        self.memory = None

    def write(self, cpu_name, temperatures, age=0, raw=None):
        items = [{"hardwareType": "GpuNvidia", "hardwareName": "GPU", "sensorType": "Temperature", "name": "GPU Core", "value": 40}]
        if cpu_name:
            items.append({"hardwareType": "Cpu", "hardwareName": cpu_name, "sensorType": "Load", "name": "CPU Total", "value": 12})
        items += [{"hardwareType": "Cpu", "hardwareName": cpu_name, "sensorType": "Temperature", "name": n, "value": v}
                  for n, v in temperatures]
        data = raw if raw is not None else b"".join(json.dumps(i, separators=(",", ":")).encode() + b"\0" for i in items)
        index = b"x" * 37
        start = 16 + 24
        offset = start + len(index) + 4
        self.memory = self.memory or mmap.mmap(-1, 65536, tagname=cpu.map_name())
        self.memory[0:16] = struct.pack("<iiq", 12, 1000, int(time.time() - age))
        self.memory[16:36] = struct.pack("<iiiii", len(index), start, 2, len(data), offset)
        self.memory[start:start + len(index)] = index
        self.memory[offset:offset + len(data)] = data

    def stop(self):
        if self.memory:
            self.memory.close()
        self.memory = None


def sample(driver=True):
    cpu._cache[:] = 0.0, nan
    return cpu.probe(driver=driver), cpu.read_shared()


# --- detection automatique, quel que soit le processeur
CASES = {
    "AMD Ryzen": ([("Core (Tctl/Tdie)", 61.0), ("CCD1 (Tdie)", 58.0)], 61),
    "Intel": ([("Core #1 Distance to TjMax", 40.0), ("Core Max", 66.0), ("Core Average", 59.0), ("CPU Package", 67.0)], 59),
    "Intel ancien": ([("Core #1 Distance to TjMax", 40.0), ("Core #1", 52.0)], 52),
    "nom inconnu": ([("Temperature SoC", 47.0)], 47),
    "valeurs absurdes ecartees": ([("Core Average", 0.0), ("CPU Package", 255.0), ("CCD1 (Tdie)", 55.0)], 55),
}
for name, (sensors, expected) in CASES.items():
    got = cpu.pick_temperature(sensors)
    check(f"processeur {name}", got == expected, got)

# --- service present, absent, fige, abime
service = Service()
result, value = sample()
check("service absent : --", result["status"] == "service" and math.isnan(value), result["status"])
service.write("AMD Ryzen", CASES["AMD Ryzen"][0])
result, value = sample()
check("memoire partagee : temperature du processeur lue (pas celle du GPU)",
      result["status"] == "ok" and value == 61 and result["cpu"] == "AMD Ryzen", (result["status"], value))
service.write("Intel Core", CASES["Intel"][0])
check("memoire partagee : processeur Intel", sample()[1] == 59)
service.write("AMD Ryzen", CASES["AMD Ryzen"][0], age=60)
result, value = sample()
check("service fige depuis 60 s : --", result["status"] == "perime" and math.isnan(value), result["status"])
for name, arguments, driver, status in (
        ("sans PawnIO", ("AMD", [("Core (Tctl/Tdie)", 0.0)]), False, "pilote"),
        ("aucun capteur de temperature", ("CPU futur", []), True, "capteur"),
        ("aucun processeur", ("", []), True, "processeur")):
    service.write(*arguments)
    result, value = sample(driver)
    check(f"{name} : --, raison notee", result["status"] == status and math.isnan(value), result["status"])
service.write("AMD", [], raw=b'{"hardwareType":"Cpu" abime\0\xff\xfe\0')
result, value = sample()
check("donnees abimees : -- sans plantage", math.isnan(value), result["status"])
service.memory[0:4] = struct.pack("<i", -5)
result, value = sample()
check("en-tete inattendu : -- sans plantage", result["status"] == "erreur" and math.isnan(value), result["error"])
log = cpu.log_path().read_text(encoding="utf-8")
check("journal de diagnostic lisible", "absent" in log and "temperature lue" in log)

# --- integration reelle du module d'affichage (ce PC, sans droits administrateur)
from library.sensors import sensors_librehardwaremonitor as engine

service.write("AMD", [("Core (Tctl/Tdie)", 73.0)])
cpu._cache[:] = 0.0, nan
check("affichage reel : prend la valeur du service", engine.Cpu.temperature() == 73)
service.stop()
cpu._cache[:] = 0.0, nan
direct = engine.Cpu.temperature()
if not ctypes.windll.shell32.IsUserAnAdmin():
    check("affichage reel sans droits ni service : illisible, sans plantage", math.isnan(direct), direct)

# --- tache planifiee et installeur
exe = r"C:\Program Files\STP Dashboard\STPDashboard.exe"
display = stp_launcher.task_xml(True, exe)
xml.dom.minidom.parseString(display.replace('encoding="UTF-16"', ""))
check("affichage : droits ordinaires, tout utilisateur", "LeastPrivilege" in display and "S-1-5-32-545" in display)
iss = (ROOT / "packaging/stp_dashboard.iss").read_text(encoding="utf-8")
check("installeur : administrateur impose, dossier protege", "PrivilegesRequired=admin" in iss
      and "OverridesAllowed" not in iss and "DisableDirPage=yes" in iss)
check("installeur : pilote et service installes en silence, sans case a cocher",
      "-install -silent" in iss and "LibreHardwareService.msi" in iss and 'Name: "pawnio"' not in iss)
built = ROOT / "build/pyi/dist/STPDashboard"
if built.exists():
    for relative in ("PawnIO/PawnIO_setup.exe", "LibreHardwareService/LibreHardwareService.msi"):
        check(f"programme construit : {relative}", (built / "_internal/external" / relative).is_file())


# --- rendu des 21 configurations quand le processeur est illisible
class Sensors:
    class Cpu:
        percentage = staticmethod(lambda interval=None: 35)
        temperature = staticmethod(lambda: nan)

    class Gpu:
        stats = staticmethod(lambda: (50, 40, 3200, 8192, 66))


class Lcd:
    def __init__(self, image):
        self.image = image

    def open_image(self, path):
        return Image.open(path).convert("RGB")

    def DisplayPILImage(self, image, x=0, y=0, *args, **kwargs):
        self.image.paste(image, (x, y))


tiles, failed = [], []
values = screens.read_values(Sensors)
values["date_short"] = "LUN. 1 DEC"
check("mesure illisible : « -- » sans unite", screens.clean(f"{values['ct']}°C · {values['ct']}°") == "-- · --")
for n, (label, build, _) in screens.SCREENS.items():
    try:
        image = Image.open(ROOT / f"res/themes/STP9_{n}/background.png").convert("RGB")
        for box, keys, fn in build(screens.Screen(Image.new("RGB", (480, 320)))):
            part = screens.Screen(image, box)
            fn(part, values)
            done = part.im.convert("RGB")
            done = done.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
            image.paste(done, box[:2])
        tiles.append((f"{n}. {label}", image))
    except Exception as e:
        failed.append(f"STP9_{n}: {e!r}")
for n, label in dynamic.NAMES.items():
    try:
        base = Image.open(ROOT / f"res/themes/STPD_{n}/background.png").convert("RGB")
        state = dynamic.State(values)
        for _ in range(4):
            state.step(values, 0.3)
            image = dynamic.draw(n, base, state, 0.3)
        tiles.append((f"D{n}. {label}", image if isinstance(image, Image.Image) else image.im))
    except Exception as e:
        failed.append(f"STPD_{n}: {e!r}")
try:
    import yaml
    theme = yaml.safe_load((ROOT / "res/themes/STP/theme.yaml").read_text(encoding="utf-8"))
    radial = theme["STATS"]["CPU"]["TEMPERATURE"]["RADIAL"]
    image = Image.open(ROOT / "res/themes/STP/background.png").convert("RGB")
    stp_widgets.orb(Lcd(image), str(ROOT / "res/themes/STP" / radial["BACKGROUND_IMAGE"]), radial, nan)
    tiles.append(("STP (classique)", image))
except Exception as e:
    failed.append(f"STP: {e!r}")
check("21 configurations dessinees avec un processeur illisible", not failed and len(tiles) == 21, "; ".join(failed[:4]))

if len(sys.argv) > 1 and tiles:
    from library.stp_style import font, F_LABEL

    sheet = Image.new("RGB", (4 * 490 + 10, ((len(tiles) + 3) // 4) * 352 + 10), (28, 28, 34))
    draw = ImageDraw.Draw(sheet)
    for i, (label, image) in enumerate(tiles):
        x, y = 10 + (i % 4) * 490, 10 + (i // 4) * 352
        draw.text((x, y), label, font=font(F_LABEL, 18), fill=(255, 255, 255))
        sheet.paste(image.convert("RGB"), (x, y + 26))
    sheet.save(sys.argv[1])

print(f"\n{sum(results)}/{len(results)} tests reussis", flush=True)
os._exit(0 if all(results) else 1)

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Temperature du processeur : machines simulees (compte standard, sans PawnIO, processeur non pris en charge...).
# Aucune tache n'est creee, aucun pilote n'est installe, aucun ecran n'est utilise.
# Usage : .venv\Scripts\python tests\stp\test_capteurs.py [planche.png]
import json
import math
import os
import sys
import tempfile
import time
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="stpdash_capteurs_"))
os.environ["STPDASH_DATA"] = str(TMP / "profil")
os.environ["STPDASH_SENSOR_DIR"] = str(TMP / "releve")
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


class Probe:
    def __init__(self, name, sensors=(), error=None):
        self.name, self.sensors, self.error, self.resets = name, list(sensors), error, 0

    def read(self):
        if self.error:
            raise self.error
        return self.name, self.sensors

    def reset(self):
        self.resets += 1


def sample(probe, admin=True, driver=True):
    cpu.run(once=True, probe=probe, admin=admin, driver=driver)
    return json.loads((cpu.shared_dir() / "cpu.json").read_text(encoding="utf-8")), cpu.read_shared()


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

# --- compte standard : le releve systeme fournit la valeur, l'affichage sans droits la lit
data, value = sample(Probe("AMD", CASES["AMD Ryzen"][0]))
check("compte standard : temperature lue dans le releve systeme", data["status"] == "ok" and value == 61, value)
(cpu.shared_dir() / "cpu.json").write_text(json.dumps({"time": time.time() - 60, "cpu_temp": 61}), encoding="utf-8")
check("releve arrete depuis 60 s : N/D", math.isnan(cpu.read_shared()))
(cpu.shared_dir() / "cpu.json").write_text("{abime", encoding="utf-8")
check("releve abime : N/D", math.isnan(cpu.read_shared()))
(cpu.shared_dir() / "cpu.json").unlink()
check("releve absent : N/D", math.isnan(cpu.read_shared()))

# --- pannes simulees
for name, probe, options, status in (
        ("sans PawnIO", Probe("AMD", [("Core (Tctl/Tdie)", None)]), {"driver": False}, "pilote"),
        ("releve sans droits", Probe("AMD", [("Core (Tctl/Tdie)", 0.0)]), {"admin": False}, "droits"),
        ("processeur non pris en charge", Probe("CPU futur"), {}, "capteur"),
        ("processeur non reconnu", Probe(""), {}, "processeur"),
        ("composant bloque", Probe("", error=OSError("DLL bloquee")), {}, "erreur")):
    data, value = sample(probe, **options)
    check(f"{name} : N/D, raison notee", data["status"] == status and data["cpu_temp"] is None and math.isnan(value),
          data["status"])
log = (cpu.shared_dir() / "capteurs.log").read_text(encoding="utf-8")
check("journal de diagnostic lisible", "PawnIO" in log and "DLL bloquee" in log)
probe, retry = Probe("CPU futur"), cpu.RETRY
cpu.RETRY = 0.02
cpu.run(probe=probe, admin=True, driver=True, period=0.03, cycles=4)
cpu.RETRY = retry
check("sans temperature : materiel redetecte periodiquement", probe.resets >= 1, probe.resets)

# --- integration reelle du module d'affichage (ce PC, sans droits administrateur)
from library.sensors import sensors_librehardwaremonitor as engine

sample(Probe("AMD", [("Core (Tctl/Tdie)", 73.0)]))
check("affichage reel : prend la valeur du releve", engine.Cpu.temperature() == 73)
(cpu.shared_dir() / "cpu.json").unlink()
direct = engine.Cpu.temperature()
if not cpu.is_admin():
    check("affichage reel sans droits ni releve : illisible, sans plantage", math.isnan(direct), direct)

# --- taches planifiees (definitions seulement)
exe = r"C:\Program Files\STP Dashboard\STPDashboard.exe"
display = stp_launcher.task_xml(True, exe)
sensors = stp_launcher.task_xml(False, exe, stp_launcher.SENSOR_XML)
for text in (display, sensors):
    xml.dom.minidom.parseString(text.replace('encoding="UTF-16"', ""))
check("affichage : droits ordinaires, tout utilisateur", "LeastPrivilege" in display and "S-1-5-32-545" in display)
check("capteurs : compte systeme au demarrage", "S-1-5-18" in sensors and "<BootTrigger/>" in sensors
      and "--sensors" in sensors)
iss = (ROOT / "packaging/stp_dashboard.iss").read_text(encoding="utf-8")
check("installeur : administrateur impose, dossier protege", "PrivilegesRequired=admin" in iss
      and "OverridesAllowed" not in iss and "DisableDirPage=yes" in iss)
check("installeur : pilote installe en silence, sans case a cocher",
      "-install -silent" in iss and 'Name: "pawnio"' not in iss)
built = ROOT / "build/pyi/dist/STPDashboard"
if built.exists():
    check("installeur : chemin du pilote present dans le programme construit",
          r"{app}\_internal\external\PawnIO\PawnIO_setup.exe" in iss
          and (built / "_internal/external/PawnIO/PawnIO_setup.exe").is_file())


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
check("mesure illisible : « N/D » sans unite", screens.clean(f"{values['ct']}°C · {values['ct']}°") == "N/D · N/D")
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

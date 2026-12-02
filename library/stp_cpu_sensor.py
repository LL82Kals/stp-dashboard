# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Temperature du processeur sans droits administrateur pour l'utilisateur :
#   - run() : releve execute par la tache planifiee « STP Dashboard Capteurs » (compte systeme, creee par l'installeur) ;
#   - read_shared() : lecture du releve par l'affichage, lance avec les droits ordinaires.
# Ce module n'importe ni les reglages ni le journal de l'utilisateur : il tourne aussi sous le compte systeme.
import ctypes
import json
import math
import os
import sys
import time
from pathlib import Path

RES = Path(__file__).resolve().parent.parent
PERIOD = 2.0       # secondes entre deux releves
STALE = 15.0       # releve plus ancien : ignore
RETRY = 60.0       # sans temperature : le materiel est redetecte (pilote demarre apres coup, reveil...)
LOG_LIMIT = 200_000

MESSAGES = {
    "ok": "temperature lue",
    "droits": "releve lance sans droits suffisants",
    "pilote": "pilote PawnIO absent",
    "processeur": "processeur non reconnu",
    "capteur": "aucune temperature lisible (processeur non pris en charge ou pilote bloque)",
    "erreur": "composant de lecture des capteurs impossible a charger",
}


def shared_dir() -> Path:
    """Dossier du releve : a cote du programme installe, ou seul un administrateur peut ecrire."""
    if os.environ.get("STPDASH_SENSOR_DIR"):
        return Path(os.environ["STPDASH_SENSOR_DIR"])
    return (Path(sys.executable).parent if getattr(sys, "frozen", False) else RES) / "data"


def _valid(value) -> bool:
    return isinstance(value, (int, float)) and 1 <= value <= 125  # ecarte aussi NaN, 0 et 255


def pick_temperature(sensors) -> float:
    """Choisit la temperature du processeur parmi [(nom, valeur)], quel que soit le modele ; NaN si aucune."""
    usable = [(str(n), float(v)) for n, v in sensors
              if _valid(v) and not any(w in str(n) for w in ("Distance", "TjMax", "Limit"))]
    for prefix in ("Core Average", "Core Max", "CPU Package", "Core", "CCD", ""):
        for name, value in usable:
            if name.startswith(prefix):
                return value
    return math.nan


def diagnose(admin: bool, driver: bool, cpu: str, temperature: float) -> str:
    if not math.isnan(temperature):
        return "ok"
    if not admin:
        return "droits"
    if not driver:
        return "pilote"
    return "capteur" if cpu else "processeur"


def read_shared() -> float:
    try:
        data = json.loads((shared_dir() / "cpu.json").read_text(encoding="utf-8"))
        if abs(time.time() - data["time"]) <= STALE and _valid(data["cpu_temp"]):
            return float(data["cpu_temp"])
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return math.nan


def is_admin() -> bool:
    return ctypes.windll.shell32.IsUserAnAdmin() != 0


def driver_installed() -> bool:
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\PawnIO"))
        return True
    except OSError:
        return False


class HardwareProbe:
    """Lecture reelle par LibreHardwareMonitor (processeur seul)."""

    def __init__(self):
        self.computer = None

    def read(self):
        """Renvoie (nom du processeur, [(nom du capteur, valeur)])."""
        if self.computer is None:
            import clr
            folder = RES / "external" / "LibreHardwareMonitor"
            clr.AddReference(str(folder / "LibreHardwareMonitorLib.dll"))
            clr.AddReference(str(folder / "HidSharp.dll"))
            from LibreHardwareMonitor import Hardware
            self.kind = Hardware.SensorType.Temperature
            self.cpu_kind = Hardware.HardwareType.Cpu
            computer = Hardware.Computer()
            computer.IsCpuEnabled = True
            computer.Open()
            self.computer = computer
        name, sensors = "", []
        for hardware in self.computer.Hardware:
            if hardware.HardwareType == self.cpu_kind:
                hardware.Update()
                name = name or str(hardware.Name)
                sensors += [(str(s.Name), None if s.Value is None else float(s.Value))
                            for s in hardware.Sensors if s.SensorType == self.kind]
        return name, sensors

    def reset(self):
        if self.computer is not None:
            try:
                self.computer.Close()
            except Exception:
                pass
            self.computer = None


def _log(folder: Path, line: str):
    path = folder / "capteurs.log"
    try:
        mode = "w" if path.exists() and path.stat().st_size > LOG_LIMIT else "a"
        with open(path, mode, encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
    except OSError:
        pass


def _publish(folder: Path, data: dict):
    temporary = folder / "cpu.tmp"
    temporary.write_text(json.dumps(data), encoding="utf-8")
    try:
        os.replace(temporary, folder / "cpu.json")
    except PermissionError:  # lecture en cours : le releve suivant remplacera le fichier
        pass


def run(folder=None, once=False, probe=None, admin=None, driver=None, period=PERIOD, cycles=None) -> int:
    """Boucle de releve. probe, admin et driver permettent de simuler une machine dans les tests."""
    folder = Path(folder) if folder else shared_dir()
    folder.mkdir(parents=True, exist_ok=True)
    probe = probe or HardwareProbe()
    previous, lost, count = None, None, 0
    while True:
        error = ""
        try:
            cpu, sensors = probe.read()
            temperature = pick_temperature(sensors)
            status = diagnose(is_admin() if admin is None else admin,
                              driver_installed() if driver is None else driver, cpu, temperature)
        except Exception as e:
            cpu, sensors, temperature, status, error = "", [], math.nan, "erreur", f"{type(e).__name__} : {e}"
        if status != previous:
            _log(folder, f"{MESSAGES[status]} ; processeur : {cpu or 'inconnu'} ; capteurs : {sensors} {error}".rstrip())
            previous = status
        _publish(folder, {"time": time.time(), "status": status, "cpu": cpu,
                          "cpu_temp": None if math.isnan(temperature) else round(temperature, 1)})
        count += 1
        if once or (cycles and count >= cycles):
            return 0
        if status == "ok":
            lost = None
        else:
            lost = lost or time.monotonic()
            if time.monotonic() - lost >= RETRY:
                probe.reset()
                lost = None
        time.sleep(period)

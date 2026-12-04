# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Temperature du processeur sans droits administrateur : le service Windows LibreHardwareService (installe par
# l'installeur, MPL-2.0, https://github.com/epinter/LibreHardwareService) ecrit les capteurs de LibreHardwareMonitor
# dans une memoire partagee lisible par tous. Ce module la lit, sans pilote ni droits particuliers.
import ctypes
import json
import math
import os
import struct
import time
from ctypes import wintypes

MAP_NAME = r"Global\LibreHardwareService/json/sensors/data"
STALE = 15.0        # releve plus ancien : ignore
CACHE = 1.0         # secondes entre deux lectures de la memoire partagee
LOG_LIMIT = 200_000
FILE_MAP_READ = 0x0004
MUTEX_ACCESS = 0x00100000 | 0x0001      # SYNCHRONIZE | MUTEX_MODIFY_STATE

MESSAGES = {
    "ok": "temperature lue",
    "service": "service LibreHardwareService absent ou arrete",
    "perime": "service LibreHardwareService fige (releve ancien)",
    "pilote": "pilote PawnIO absent",
    "processeur": "aucun processeur dans le releve",
    "capteur": "aucune temperature lisible (processeur non pris en charge ou pilote bloque)",
    "erreur": "releve du service illisible",
}

_cache = [0.0, math.nan]
_previous = None


def map_name() -> str:
    return os.environ.get("STPDASH_SENSOR_MAP") or MAP_NAME


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenFileMappingW.restype = k.OpenMutexW.restype = wintypes.HANDLE
    k.OpenFileMappingW.argtypes = k.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k.MapViewOfFile.restype = ctypes.c_void_p
    k.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
    k.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.ReleaseMutex.argtypes = k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.VirtualQuery.restype = ctypes.c_size_t
    k.VirtualQuery.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
    return k


class _Region(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", wintypes.DWORD), ("PartitionId", wintypes.WORD),
                ("RegionSize", ctypes.c_size_t), ("State", wintypes.DWORD), ("Protect", wintypes.DWORD),
                ("Type", wintypes.DWORD)]


def read_block(name: str):
    """Renvoie (date du releve, octets des capteurs), ou None si la memoire partagee n'existe pas."""
    k = _kernel32()
    mapping = k.OpenFileMappingW(FILE_MAP_READ, False, name)
    if not mapping:
        return None
    view, mutex, owned = None, None, False
    try:
        view = k.MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 0)
        if not view:
            return None
        region = _Region()
        k.VirtualQuery(view, ctypes.byref(region), ctypes.sizeof(region))
        size = region.RegionSize
        mutex = k.OpenMutexW(MUTEX_ACCESS, False, name + "/MUTEX")
        if mutex:
            owned = k.WaitForSingleObject(mutex, 200) in (0, 0x80)
        # en-tete : taille des metadonnees, periode, date ; puis index (longueur, position, format) et donnees
        metadata = struct.unpack("<i", ctypes.string_at(view, 4))[0]
        if not 12 <= metadata <= 256:
            raise ValueError(f"en-tete inattendu ({metadata})")
        updated = struct.unpack("<q", ctypes.string_at(view + 8, 8))[0]
        length, offset = struct.unpack("<ii", ctypes.string_at(view + 4 + metadata + 12, 8))
        if not (0 < offset < size and 0 <= length <= size - offset):
            raise ValueError(f"donnees hors de la memoire ({offset}, {length})")
        return updated, ctypes.string_at(view + offset, length)
    finally:
        if owned:
            k.ReleaseMutex(mutex)
        if mutex:
            k.CloseHandle(mutex)
        if view:
            k.UnmapViewOfFile(view)
        k.CloseHandle(mapping)


def cpu_sensors(data: bytes):
    """Extrait des donnees (objets JSON separes par un octet nul) le nom du processeur et ses temperatures."""
    name, sensors = "", []
    for chunk in data.split(b"\0"):
        if b'"Cpu"' not in chunk:
            continue
        try:
            item = json.loads(chunk.decode("utf-8", "replace"))
            if item.get("hardwareType") != "Cpu":
                continue
            name = name or str(item.get("hardwareName", ""))
            if item.get("sensorType") == "Temperature":
                sensors.append((str(item.get("name", "")), item.get("value")))
        except (ValueError, AttributeError):
            continue
    return name, sensors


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


def driver_installed() -> bool:
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\PawnIO"))
        return True
    except OSError:
        return False


def probe(driver=None) -> dict:
    """Un releve complet : {status, cpu, temperature, sensors, error}. Ne leve jamais d'exception."""
    result = {"status": "service", "cpu": "", "temperature": math.nan, "sensors": [], "error": ""}
    try:
        block = read_block(map_name())
        if block is None:
            return result
        updated, data = block
        if abs(time.time() - updated) > STALE:
            result["status"] = "perime"
            return result
        result["cpu"], result["sensors"] = cpu_sensors(data)
        result["temperature"] = pick_temperature(result["sensors"])
        if not math.isnan(result["temperature"]):
            result["status"] = "ok"
        elif not (driver_installed() if driver is None else driver):
            result["status"] = "pilote"
        else:
            result["status"] = "capteur" if result["cpu"] else "processeur"
    except Exception as e:
        result["status"], result["error"] = "erreur", f"{type(e).__name__} : {e}"
    return result


def log_path():
    from library import stp_paths
    return stp_paths.DATA / "capteurs.log"


def _log(result: dict):
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if path.exists() and path.stat().st_size > LOG_LIMIT else "a"
        with open(path, mode, encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {MESSAGES[result['status']]} ; processeur : "
                    f"{result['cpu'] or 'inconnu'} ; capteurs : {result['sensors']} {result['error']}".rstrip() + "\n")
    except OSError:
        pass


def read_shared() -> float:
    """Temperature du processeur en degres, ou NaN. Note chaque changement d'etat dans capteurs.log."""
    global _previous
    now = time.monotonic()
    if _cache[0] and now - _cache[0] < CACHE:
        return _cache[1]
    result = probe()
    if result["status"] != _previous:
        _log(result)
        _previous = result["status"]
    _cache[:] = now, result["temperature"]
    return result["temperature"]

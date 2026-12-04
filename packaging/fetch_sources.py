# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Telecharge le code source des composants tiers embarques (versions exactes) dans build/third_party_sources.
import hashlib
import importlib.metadata as metadata
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "third_party_sources"
OUT.mkdir(parents=True, exist_ok=True)
NAMES = ["babel", "certifi", "cffi", "charset-normalizer", "clr_loader", "GPUtil", "idna", "numpy", "pillow", "ping3",
         "psutil", "pyadl", "pycparser", "pyserial", "pystray", "pythonnet", "PyYAML", "requests", "six", "urllib3",
         "uptime", "pyinstaller", "setuptools", "packaging"]
EXTRA = {  # pas de paquet source sur PyPI, ou composant non Python
    "pywin32-312.tar.gz": "https://github.com/mhammond/pywin32/archive/refs/tags/b312.tar.gz",
    "LibreHardwareMonitor-30395c4.tar.gz": "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/archive/30395c48a7f912894a7c392db8c11e1b97859658.tar.gz",
    "LibreHardwareService-0.3.4.tar.gz": "https://github.com/epinter/LibreHardwareService/archive/refs/tags/v0.3.4.tar.gz",
    "PawnIO-2.0.0.tar.gz": "https://github.com/namazso/PawnIO/archive/refs/tags/2.0.0.tar.gz",
    "PawnIO.Setup-2.0.1.tar.gz": "https://github.com/namazso/PawnIO.Setup/archive/refs/tags/2.0.1.tar.gz",
    "Python-3.14.10.tgz": "https://www.python.org/ftp/python/3.14.10/Python-3.14.10.tgz",
}


def fetch(url, target):
    request = urllib.request.Request(url, headers={"User-Agent": "stp-dashboard-build"})
    with urllib.request.urlopen(request, timeout=120) as r, open(target, "wb") as f:
        f.write(r.read())


missing = []
for name in NAMES:
    version = metadata.version(name)
    try:
        info = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60))
        sdist = next((u for u in info["urls"] if u["packagetype"] == "sdist"), None) or info["urls"][0]  # roue Python pure = code source
        target = OUT / sdist["filename"]
        if not target.exists():
            fetch(sdist["url"], target)
        print("ok", target.name)
    except Exception as e:
        missing.append(f"{name} {version}: {e}")
for filename, url in EXTRA.items():
    try:
        if not (OUT / filename).exists():
            fetch(url, OUT / filename)
        print("ok", filename)
    except Exception as e:
        missing.append(f"{filename}: {e}")
(OUT / "SOURCES.txt").write_text("\n".join(f"{p.name}  sha256={hashlib.sha256(p.read_bytes()).hexdigest()}"
                                           for p in sorted(OUT.glob("*.t*gz")) + sorted(OUT.glob("*.zip"))) + "\n")
print("MANQUANTS:", missing)
sys.exit(1 if missing else 0)

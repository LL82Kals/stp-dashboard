# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Genere THIRD-PARTY.txt et le dossier licenses/ (textes des licences des composants embarques).
import importlib.metadata as metadata
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "licenses"
# paquets Python reellement embarques : (nom, licence, adresse)
PYTHON = {
    "babel": "PYPI", "certifi": "https://github.com/certifi/python-certifi",
    "cffi": "PYPI", "charset-normalizer": "https://github.com/jawah/charset_normalizer",
    "clr_loader": "PYPI", "GPUtil": "https://github.com/anderskm/gputil",
    "idna": "PYPI", "numpy": "https://github.com/numpy/numpy",
    "pillow": "PYPI", "ping3": "https://github.com/kyan001/ping3",
    "psutil": "PYPI", "pyadl": "https://github.com/nicolargo/pyadl",
    "pycparser": "PYPI", "pyserial": "https://github.com/pyserial/pyserial",
    "pystray": "PYPI", "pythonnet": "https://github.com/pythonnet/pythonnet",
    "pywin32": "PYPI", "PyYAML": "https://github.com/yaml/pyyaml",
    "requests": "PYPI", "six": "https://github.com/benjaminp/six",
    "urllib3": "PYPI", "uptime": "https://github.com/Cairnarvon/uptime",
    "pyinstaller": "PYPI",
    "setuptools": "PYPI", "packaging": "https://github.com/pypa/packaging",
}
LICENSE_FILE = re.compile(r"(licen[cs]e|copying|notice|authors)", re.I)
lines = []
for name, url in PYTHON.items():
    try:
        dist = metadata.distribution(name)
    except metadata.PackageNotFoundError:
        continue
    md = dist.metadata
    licence = md.get("License-Expression") or md.get("License") or next(
        (c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if "License" in c), "voir le texte")
    licence = " ".join(licence.split())[:80]
    url = url.replace("PYPI", f"https://pypi.org/project/{md['Name']}/")
    licence = {"clr_loader": "MIT"}.get(name, licence)
    lines.append(f"{md['Name']} {md['Version']} - {licence} - {url}")
    target = OUT / md["Name"]
    for f in dist.files or []:
        if LICENSE_FILE.search(f.name) and f.name.lower() not in ("record",) and "dist-info" in str(f):
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f.locate(), target / f.name)
(ROOT / "licenses" / "python-packages.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))

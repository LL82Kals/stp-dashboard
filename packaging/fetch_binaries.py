# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Telecharge les composants tiers non enregistres dans le depot (versions et empreintes fixees).
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARIES = {  # chemin : (adresse, sha256)
    "external/LibreHardwareService/LibreHardwareService.msi": (
        "https://github.com/epinter/LibreHardwareService/releases/download/v0.3.4/LibreHardwareService.msi",
        "30e7c877e4b7979b174f93ac5a3a2cf13e5209c3d64a34ed5040a013f68f4020"),
}


def main():
    for relative, (url, digest) in BINARIES.items():
        target = ROOT / relative
        if not (target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest):
            target.parent.mkdir(parents=True, exist_ok=True)
            request = urllib.request.Request(url, headers={"User-Agent": "stp-dashboard-build"})
            with urllib.request.urlopen(request, timeout=300) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != digest:
                sys.exit(f"Empreinte incorrecte : {url}")
            target.write_bytes(data)
        print("ok", relative)


if __name__ == "__main__":
    main()

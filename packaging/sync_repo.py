# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Copie le code du dossier de travail vers le depot de publication : fichiers deja publies + nouveaux fichiers
# des dossiers de code. README.md et .gitignore appartiennent au depot. Journaux et sauvegardes : jamais.
# Usage : python packaging\sync_repo.py <dossier du depot>
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWN = {"README.md", ".gitignore", "README.upstream.md"}
NEW = ("library", "packaging", "tests/stp", "tools", "external/LibreHardwareService", ".github/workflows/stp-build.yml", "CODE_SIGNING.md", "PRIVACY.txt")
SKIP = {".pyc", ".msi", ".log", ".bak"}


def main(repo: Path):
    tracked = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off", "ls-files", "-z"],
                             capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    names = {n for n in tracked if n}
    for entry in NEW:
        path = ROOT / entry
        files = [path] if path.is_file() else path.rglob("*")
        names |= {f.relative_to(ROOT).as_posix() for f in files if f.is_file()}
    for name in sorted(names - OWN):
        source = ROOT / name
        if source.is_file() and source.suffix not in SKIP and "__pycache__" not in source.parts:
            target = repo / name
            if not target.exists() or target.read_bytes().replace(b"\r\n", b"\n") != source.read_bytes().replace(b"\r\n", b"\n"):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())

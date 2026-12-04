# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Construit la version distribuable : programme autonome (PyInstaller), archive du code source, installeur (Inno Setup).
# Usage : .venv\Scripts\python packaging\build_release.py [--program | --installer]
#   --program : programme seul ; --installer : installeur seul (permet de signer le programme entre les deux)
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
VERSION = "1.0.0-beta.3"
ISCC = Path(os.environ.get("ISCC") or Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe")


def run(*command):
    subprocess.run([str(c) for c in command], cwd=ROOT, check=True)


def source_zip():
    """Code source complet de STP Dashboard (sans sauvegardes, journaux, historique personnel ni dossiers generes)."""
    skip_dirs = {".git", ".venv", "sauvegardes", "build", "dist", "__pycache__", ".github", "docs"}
    skip_names = {"log.log", "run.log", "out.log", "err.log", "tmp", "screencap.png", "config.yaml", "status.txt", "AVANCEMENT.md"}
    target = BUILD / "Source" / f"STP-Dashboard-{VERSION}-source.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(ROOT.rglob("*")):
            relative = path.relative_to(ROOT)
            if path.is_dir() or skip_dirs & set(relative.parts) or path.name in skip_names:
                continue
            if relative.parts[0] == "res" and relative.parts[1:2] in (("themes",), ("fonts",), ("docs",)):
                if relative.parts[1] == "docs" or (relative.parts[1] == "themes" and not relative.parts[2:3][0].startswith(
                        ("STP", "default", "README"))):
                    continue
                if relative.parts[1] == "fonts" and relative.parts[2:3][0] not in ("jetbrains-mono", "roboto", "roboto-mono"):
                    continue
            if relative.parts[0] == "tests" and "stp" not in relative.parts[:2]:
                continue
            if path.suffix in (".pyc", ".bak", ".msi") or path.parent.name == "stp_source":
                continue
            z.write(path, f"STP-Dashboard-{VERSION}/{relative.as_posix()}")
    return target


def build_program():
    for folder in (BUILD / "pyi", BUILD / "Source", DIST):
        shutil.rmtree(folder, ignore_errors=True)
    stp_ico = ROOT / "res/icons/stp-dashboard/stp.ico"
    run(sys.executable, "packaging/fetch_binaries.py")
    run(sys.executable, "packaging/fetch_sources.py")
    run(sys.executable, "packaging/gather_licenses.py")
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", BUILD / "pyi" / "dist",
        "--workpath", BUILD / "pyi" / "work", "packaging/stp_dashboard.spec")
    program = BUILD / "pyi" / "dist" / "STPDashboard"
    internal = program / "_internal"
    shutil.copyfile(internal / "res/icons/stp-dashboard/8 Maximum.ico", internal / "res/icons/stp-dashboard/stp.ico")
    (internal / "res/icons/stp-dashboard/8 Maximum.ico").unlink()
    for name in ("LICENSE", "THIRD-PARTY.txt", "README-STP.txt", "PRIVACY.txt"):  # a cote de l'exe, lisibles par l'utilisateur
        shutil.copyfile(ROOT / name, program / name)
    shutil.copytree(ROOT / "licenses", program / "licenses", dirs_exist_ok=True)
    source_zip()
    sources = BUILD / "Source"
    third = BUILD / "third_party_sources"
    if third.exists():
        shutil.copytree(third, sources / "third_party", dirs_exist_ok=True)
    shutil.copyfile(ROOT / "README-STP.txt", sources / "LISEZMOI.txt")


def build_installer():
    DIST.mkdir(exist_ok=True)
    run(ISCC, f"/DAppVersion={VERSION}", f"/O{DIST}", "packaging/stp_dashboard.iss")
    print("Termine :", *DIST.glob("*.exe"))


def main():
    if "--installer" not in sys.argv:
        build_program()
    if "--program" not in sys.argv:
        build_installer()


if __name__ == "__main__":
    main()

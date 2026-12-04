# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Mise a jour : lit les versions publiees sur GitHub Releases, telecharge l'installeur, verifie son empreinte
# SHA-256 puis le lance (Windows demande l'accord). Aucune donnee personnelle n'est envoyee.
import ctypes
import hashlib
import json
import os
import re
import tempfile
import urllib.request
from pathlib import Path

REPOSITORY = "LL82Kals/stp-dashboard"
API = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=20"
DOWNLOADS = f"https://github.com/{REPOSITORY}/releases/download/"
INSTALL_ARGUMENTS = "/SILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE"
ASSET = re.compile(r"^STP-Dashboard-[0-9A-Za-z.\-]+-Setup[0-9A-Za-z.\-]*\.exe$")
MAX_SIZE = 600 * 1024 * 1024


def parse_version(text: str):
    """« v1.2.3 » ou « 1.2.3-beta.4 » en valeur comparable ; None si illisible. La version finale suit les betas."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.?(\d+))?", str(text).strip())
    if not match:
        return None
    major, minor, patch, stage, number = match.groups()
    return int(major), int(minor), int(patch), {"alpha": 0, "beta": 1, "rc": 2, None: 3}[stage], int(number or 0)


def _open(url: str, timeout: float):
    request = urllib.request.Request(url, headers={"User-Agent": "STP-Dashboard", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(request, timeout=timeout)


def fetch_releases():
    with _open(API, 15) as response:
        return json.load(response)


def newest(releases, current: str):
    """La version publiee la plus recente, plus recente que « current » et installable ; sinon None.
    Les pre-versions ne sont proposees qu'a une pre-version."""
    mine = parse_version(current)
    best = None
    for release in releases if isinstance(releases, list) else []:
        try:
            version = parse_version(release["tag_name"])
            if release.get("draft") or version is None or mine is None or version <= mine:
                continue
            if (release.get("prerelease") or version[3] < 3) and mine[3] == 3:
                continue
            for asset in release["assets"]:
                digest = str(asset.get("digest") or "")
                if (ASSET.match(asset["name"]) and asset["browser_download_url"].startswith(DOWNLOADS)
                        and re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and 0 < asset["size"] <= MAX_SIZE
                        and (best is None or version > best["key"])):
                    best = {"key": version, "version": release["tag_name"].lstrip("v"), "name": asset["name"],
                            "url": asset["browser_download_url"], "sha256": digest[7:], "size": asset["size"]}
        except (KeyError, TypeError, AttributeError):
            continue
    return best


def _switch() -> Path:
    from library import stp_paths
    return stp_paths.DATA / "pas_de_recherche_maj"


def enabled() -> bool:
    return not _switch().exists()


def set_enabled(value: bool):
    if value:
        _switch().unlink(missing_ok=True)
    else:
        _switch().touch()


def check(current: str, fetch=fetch_releases):
    """Renvoie la mise a jour disponible ou None. Leve une exception si GitHub est injoignable."""
    return newest(fetch(), current)


def download(update: dict, folder=None, progress=None, opener=_open) -> Path:
    """Telecharge hors du dossier des reglages (efface par la desinstallation) et controle taille et empreinte."""
    folder = Path(folder or Path(tempfile.gettempdir()) / "STPDashboardUpdate")
    folder.mkdir(parents=True, exist_ok=True)
    target, partial = folder / update["name"], folder / (update["name"] + ".part")
    digest, done = hashlib.sha256(), 0
    try:
        with opener(update["url"], 60) as response, open(partial, "wb") as f:
            while chunk := response.read(1 << 18):
                done += len(chunk)
                if done > update["size"]:
                    raise ValueError("fichier plus gros qu'annonce")
                digest.update(chunk)
                f.write(chunk)
                if progress:
                    progress(done / update["size"])
        if done != update["size"] or digest.hexdigest() != update["sha256"]:
            raise ValueError("fichier telecharge incomplet ou modifie (empreinte incorrecte)")
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def install(installer: Path) -> bool:
    """Lance l'installeur avec demande d'accord Windows ; False si refuse. Il ferme puis relance STP Dashboard."""
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", str(installer), INSTALL_ARGUMENTS, None, 1) > 32

# SPDX-License-Identifier: GPL-3.0-or-later
# Mise a jour : choix de la version et controle du telechargement, sans reseau ni installation.
import hashlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from library import stp_update as u

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("OK     " if ok else "ECHEC  ") + name + (f"  [{detail}]" if detail else ""))


BODY = b"installeur" * 1000


def release(tag, pre=True, draft=False, url=None, digest=None, name=None):
    name = name or f"STP-Dashboard-{tag.lstrip('v')}-Setup.exe"
    return {"tag_name": tag, "prerelease": pre, "draft": draft, "assets": [{
        "name": name, "size": len(BODY), "browser_download_url": url or f"{u.DOWNLOADS}{tag}/{name}",
        "digest": "sha256:" + hashlib.sha256(BODY).hexdigest() if digest is None else digest}]}


def found(current, *releases):
    update = u.newest(list(releases), current)
    return update and update["version"]


check("ordre des versions", u.parse_version("1.0.0-beta.2") < u.parse_version("v1.0.0-beta.10")
      < u.parse_version("1.0.0") < u.parse_version("1.0.1-beta.1"))
check("aucune version publiee", found("1.0.0-beta.3") is None)
check("version plus recente proposee", found("1.0.0-beta.3", release("v1.0.0-beta.4"), release("v1.0.0-beta.5")) == "1.0.0-beta.5")
check("meme version ou plus ancienne ignoree", found("1.0.0-beta.3", release("v1.0.0-beta.3"), release("v1.0.0-beta.2")) is None)
check("brouillon ignore", found("1.0.0-beta.3", release("v1.0.0-beta.4", draft=True)) is None)
check("version finale : pas de beta proposee", found("1.0.0", release("v1.1.0-beta.1")) is None)
check("beta : version finale proposee", found("1.0.0-beta.3", release("v1.0.0", pre=False)) == "1.0.0")
check("sans empreinte : refuse", found("1.0.0-beta.3", release("v1.0.0-beta.4", digest="")) is None)
check("adresse etrangere : refusee", found("1.0.0-beta.3", release("v1.0.0-beta.4", url="https://exemple.invalid/x.exe")) is None)
check("nom de fichier inattendu : refuse", found("1.0.0-beta.3", release("v1.0.0-beta.4", name="..\\autre.exe")) is None)
check("reponse inattendue : rien", u.newest({"message": "rate limit"}, "1.0.0") is None and found("1.0.0-beta.3", {"x": 1}) is None)

folder = Path(tempfile.mkdtemp(prefix="stpdash_maj_"))
update = u.newest([release("v1.0.0-beta.4")], "1.0.0-beta.3")
shares = []
path = u.download(update, folder, shares.append, opener=lambda url, timeout: io.BytesIO(BODY))
check("telechargement verifie", path.read_bytes() == BODY and shares[-1] == 1.0)
path.unlink()
for name, body in (("modifie", BODY[:-1] + b"X"), ("coupe", BODY[:100]), ("trop gros", BODY + b"x")):
    try:
        u.download(update, folder, opener=lambda url, timeout: io.BytesIO(body))
        check(f"fichier {name} : refuse", False)
    except ValueError:
        check(f"fichier {name} : refuse, rien laisse", not list(folder.iterdir()))

import os
os.environ["STPDASH_DATA"] = str(folder / "profil")
from library import stp_paths  # noqa: E402,F401
check("recherche active par defaut", u.enabled())
u.set_enabled(False)
check("recherche desactivable", not u.enabled())
u.set_enabled(True)
check("recherche reactivable", u.enabled())

print(f"\n{sum(results)}/{len(results)} tests reussis")
sys.exit(0 if all(results) else 1)

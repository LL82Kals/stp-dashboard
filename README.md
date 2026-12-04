# STP Dashboard

Affichage de l'état d'un PC Windows (processeur, carte graphique, températures, heure) sur un écran USB
**Turing Smart Screen 3,5" (révision A)** : 21 configurations (10 fixes, 11 animées), changement à chaud,
détection automatique de l'écran, reconnexion après débranchement ou veille.

Version : **1.0.0-beta.3** · Windows 10 (1809) / 11, 64 bits · Interface en français.

## Température du processeur

Rien à faire pour l'utilisateur : l'installeur (une seule autorisation administrateur) installe le pilote PawnIO
s'il manque et le service Windows [LibreHardwareService](https://github.com/epinter/LibreHardwareService).
L'affichage tourne ensuite avec les droits ordinaires. Une mesure illisible affiche « -- » ; diagnostic dans
`%LOCALAPPDATA%\STP Dashboard\capteurs.log`. Notice d'installation : [packaging/LISEZMOI.txt](packaging/LISEZMOI.txt).

## Mises à jour, désinstallation, confidentialité

Le logiciel prévient quand une nouvelle version est publiée et l'installe en un clic. Un nouvel installeur remplace
l'ancienne version en gardant les réglages. Désinstallation : Paramètres Windows > Applications installées.
Confidentialité (et ce que l'installeur ajoute à Windows) : [PRIVACY.txt](PRIVACY.txt).

## Code signing policy

Voir [CODE_SIGNING.md](CODE_SIGNING.md).

## Licence

Logiciel libre sous **GNU GPL version 3 ou ultérieure** (voir [LICENSE](LICENSE)), **sans aucune garantie**.
STP Dashboard est une version modifiée de
[turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) 3.9.7
(Copyright © 2021 Matthieu Houdebine et contributeurs, GPL-3.0-or-later) ; les mentions de copyright d'origine
sont conservées dans l'en-tête des fichiers (voir aussi [AUTHORS](AUTHORS), [COPYRIGHT](COPYRIGHT) et
[README.upstream.md](README.upstream.md), le README d'origine). Les fichiers modifiés ou ajoutés le signalent en en-tête.
Composants tiers et leurs licences : [THIRD-PARTY.txt](THIRD-PARTY.txt) et dossier [licenses](licenses).

## Utiliser

L'installeur est distribué séparément (zip de la bêta) ; il se reconstruit aussi depuis ces sources (voir plus bas). Branchez l'écran en USB, installez, lancez « STP Dashboard ».
Sans signature numérique, Windows peut afficher « Windows a protégé votre PC » : « Informations complémentaires »
puis « Exécuter quand même ».

## Lancer depuis les sources

```
py -3.14 -m venv .venv
.venv\Scripts\pip install pyserial PyYAML psutil pystray babel Pillow numpy ping3 uptime requests GPUtil pyadl pythonnet pywin32
.venv\Scripts\python stp_launcher.py          # fenêtre de réglages (lance aussi l'affichage)
.venv\Scripts\python tests\stp\test_beta.py   # batterie de tests (écran et capteurs simulés)
.venv\Scripts\python tests\stp\test_capteurs.py   # température du processeur : machines simulées
```

Construire l'installeur : `.venv\Scripts\pip install pyinstaller`, installer Inno Setup 6, puis
`.venv\Scripts\python packaging\build_release.py`. Les fonds sont générés par `tools\stp_build_*.py` à partir
d'images d'origine non publiées (dossier `res\stp_source`, ou variable `STP_SOURCE_DIR`) ; les fonds générés sont fournis.

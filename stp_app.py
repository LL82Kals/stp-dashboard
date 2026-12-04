# Modified in 2026 for STP Dashboard (see THIRD-PARTY.txt).
# STP Dashboard : fenetre de choix de la configuration d'ecran et de l'icone de l'application.
# Rien n'est modifie tant qu'on ne clique pas sur un bouton "Appliquer" / sur une icone.
import ctypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter
from pathlib import Path
from tkinter import filedialog, messagebox

import pythoncom
import pywintypes
import win32con
import win32event
import winerror
from PIL import Image, ImageTk
from win32com.client import Dispatch
from win32com.propsys import propsys, pscon
from win32com.shell import shell, shellcon

from library import stp_paths, stp_update
from library.stp_status import MESSAGES, read_status

ROOT = stp_paths.RES
CONFIG = stp_paths.CONFIG
ICONS = ROOT / "res" / "icons" / "stp-dashboard"
APP_ID = "STP.Dashboard"  # raccourci qui lance l'ecran
SETTINGS_ID = "STP.Dashboard.Reglages"  # fenetre de reglages
SETTINGS = "STP Dashboard - Réglages"
TASK = "STP Dashboard"
MUTEX_NAME = "Local\\STPDashboardEngine" + os.environ.get("STPDASH_INSTANCE", "")
NAMES = {"STP": "Actuelle (STP)"}
BG, FG, ACCENT = "#14141c", "#e8f4ff", "#00e5ff"
THEME_LINE = re.compile(rb"^(  THEME:[ \t]*)([^\r\n#]*)", re.M)


def read_theme(config: Path) -> str:
    return THEME_LINE.search(config.read_bytes()).group(2).decode().strip()


def write_theme(config: Path, theme: str):
    """Ne change que la ligne THEME, le reste du fichier est conserve octet pour octet."""
    data, count = THEME_LINE.subn(lambda m: m.group(1) + theme.encode(), config.read_bytes(), count=1)
    assert count == 1, "ligne THEME introuvable"
    temporary = config.with_suffix(".tmp")
    temporary.write_bytes(data)
    for attempt in range(20):
        try:
            os.replace(temporary, config)  # le programme d'affichage ne lit jamais un fichier a moitie ecrit
            return
        except PermissionError:  # fichier lu au meme instant
            if attempt == 19:
                raise
            time.sleep(0.05)


def themes():
    import library.stp_screens as screens
    found = [("STP", NAMES["STP"])]
    found += [(f"STP9_{n}", f"{n}. {name}") for n, (name, _, _) in screens.SCREENS.items()]
    import library.stp_dynamic as dynamic
    found += [(f"STPD_{n}", f"D{n}. {name}") for n, name in dynamic.NAMES.items()]
    return [(t, label) for t, label in found if (ROOT / "res" / "themes" / t / "preview.png").exists()]


def engine_running() -> bool:
    try:
        win32event.OpenMutex(win32con.SYNCHRONIZE, False, MUTEX_NAME).Close()
        return True
    except pywintypes.error as e:
        return e.winerror == winerror.ERROR_ACCESS_DENIED  # lance avec des droits plus eleves : il existe


def ensure_screen_running() -> bool:
    """Lance l'affichage s'il est arrete : par la tache planifiee (droits administrateur sans fenetre UAC),
    sinon directement avec les droits actuels."""
    if engine_running():
        return True
    if not os.environ.get("STPDASH_INSTANCE") and subprocess.run(
            ["schtasks", "/run", "/tn", TASK], capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0:
        return True
    command = [sys.executable] if stp_paths.FROZEN else [sys.executable, str(ROOT / "stp_launcher.py")]
    try:
        subprocess.Popen(command + ["--engine"], cwd=str(ROOT),
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    except OSError:
        return False
    return True


def shortcut_paths():
    shell_ = Dispatch("WScript.Shell")
    pinned = Path.home() / "AppData/Roaming/Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"
    paths = [Path(shell_.SpecialFolders("Desktop")) / f"{TASK}.lnk",
             Path(shell_.SpecialFolders("Programs")) / f"{TASK}.lnk"]
    paths += [pinned / f"{n}.lnk" for n in (TASK, SETTINGS) if (pinned / f"{n}.lnk").exists()]
    return paths + [Path(shell_.SpecialFolders("Programs")) / f"{SETTINGS}.lnk"]


def write_shortcut(path: Path, icon: Path):
    """Raccourci "STP Dashboard" : lance la tache planifiee (droits administrateur sans fenetre UAC).
    Raccourci "Reglages" : ouvre cette fenetre."""
    settings = path.stem == SETTINGS
    link = Dispatch("WScript.Shell").CreateShortcut(str(path))
    if settings:
        link.TargetPath = str(ROOT / ".venv" / "Scripts" / "pythonw.exe")
        link.Arguments = f'"{ROOT / "stp_app.py"}"'
    else:
        link.TargetPath = os.path.expandvars(r"%SystemRoot%\System32\schtasks.exe")
        link.Arguments = f'/run /tn "{TASK}"'
    link.WorkingDirectory = str(ROOT)
    link.IconLocation = f"{icon},0"
    link.WindowStyle = 1 if settings else 7  # 7 : console reduite
    link.Description = path.stem
    link.Save()
    store = propsys.SHGetPropertyStoreFromParsingName(str(path), None, 2, propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(SETTINGS_ID if settings else APP_ID, pythoncom.VT_LPWSTR))
    store.Commit()


def current_icon() -> Path:
    try:
        icon = ICONS / (ICONS / "choix.txt").read_text(encoding="utf-8").strip()
        if icon.exists():
            return icon
    except OSError:
        pass
    return ICONS / "stp.ico"


def apply_icon(icon: Path):
    (ICONS / "choix.txt").write_text(str(icon.relative_to(ICONS)), encoding="utf-8")
    image = Image.open(icon.with_suffix(".png")).convert("RGBA")
    image.resize((64, 64), Image.LANCZOS).save(ICONS / "64.png")  # icone pres de l'horloge (au prochain demarrage)
    for path in shortcut_paths():
        write_shortcut(path, icon)
    shell.SHChangeNotify(shellcon.SHCNE_ASSOCCHANGED, shellcon.SHCNF_IDLIST, None, None)


class App:
    def __init__(self):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(SETTINGS_ID)
        self.window = tkinter.Tk()
        self.window.title(TASK)
        self.window.configure(bg=BG)
        self.window.resizable(False, False)
        self.window.iconbitmap(default=str(ICONS / "stp.ico" if stp_paths.FROZEN else current_icon()))
        self.images = []
        self.choice = tkinter.StringVar(value=read_theme(CONFIG))

        self.title("Configuration de l'écran")
        # deux categories : un onglet par categorie, celle de la configuration active est ouverte
        tabs = tkinter.Frame(self.window, bg=BG)
        tabs.pack(pady=(0, 6))
        pages = tkinter.Frame(self.window, bg=BG)
        pages.pack(padx=12)
        current = "dynamic" if self.choice.get().startswith("STPD_") else "fixed"
        category = tkinter.StringVar(value=current)
        grids = {}
        for key, text, columns in (("fixed", "Sélection fixe", 5), ("dynamic", "Dynamique", 6)):
            grid = grids[key] = tkinter.Frame(pages, bg=BG)
            grid.grid(row=0, column=0, sticky="n")  # superposees : la fenetre garde la meme taille
            tkinter.Radiobutton(tabs, text=text, value=key, variable=category, indicatoron=False, bg=BG, fg=FG,
                                selectcolor="#06586a", activebackground="#243040", activeforeground=FG, bd=3,
                                font=("Segoe UI", 11, "bold"), width=18,
                                command=lambda: grids[category.get()].tkraise()).pack(side="left", padx=4)
            found = [(t, label) for t, label in themes() if t.startswith("STPD_") == (key == "dynamic")]
            for i, (theme, label) in enumerate(found):
                image = self.photo(ROOT / "res" / "themes" / theme / "preview.png", (192, 128))
                tkinter.Radiobutton(grid, text=label, image=image, compound="top", value=theme, variable=self.choice,
                                    indicatoron=False, bg=BG, fg=FG, selectcolor="#06586a",
                                    activebackground="#243040", activeforeground=FG, bd=3,
                                    font=("Segoe UI", 10)).grid(row=i // columns, column=i % columns, padx=4, pady=4)
        for grid in grids.values():
            grid.configure(width=1)
            grid.grid_configure(sticky="nsew")  # chaque page couvre entierement l'autre
            grid.grid_anchor("n")
        grids[current].tkraise()
        tkinter.Button(self.window, text="Appliquer à l'écran", command=self.apply, bg=ACCENT, fg="#001018",
                       font=("Segoe UI", 11, "bold"), padx=18).pack(pady=8)

        if not stp_paths.FROZEN:  # choix de l'icone : version de travail seulement
            self.icon_section()
        self.status = tkinter.Label(self.window, text="", bg=BG, fg=ACCENT, font=("Segoe UI", 10))
        self.status.pack()
        bottom = tkinter.Frame(self.window, bg=BG)
        bottom.pack(fill="x", padx=12, pady=(4, 10))
        self.screen = tkinter.Label(bottom, text="", bg=BG, fg=FG, font=("Segoe UI", 10))
        self.screen.pack(side="left")
        tkinter.Button(bottom, text="À propos", command=lambda: about(self.window), bg=BG, fg=FG).pack(side="right")
        ensure_screen_running()
        self.window.after(1500, self.watch_screen)
        if stp_paths.FROZEN:  # depuis les sources, la mise a jour passe par git
            wanted = tkinter.BooleanVar(value=stp_update.enabled())
            tkinter.Checkbutton(self.window, text="Rechercher les nouvelles versions (sur GitHub)", variable=wanted,
                                command=lambda: stp_update.set_enabled(wanted.get()), bg=BG, fg=FG, selectcolor=BG,
                                activebackground=BG, activeforeground=FG).pack(before=bottom)
            if wanted.get():
                self.look_for_update()

    def background(self, work, done):
        """Execute work hors de la fenetre, puis done(resultat, erreur) dans la fenetre."""
        outcome = []

        def run():
            try:
                outcome.append((work(), None))
            except Exception as e:
                outcome.append((None, e))

        def wait():
            if outcome:
                done(*outcome[0])
            else:
                self.window.after(200, wait)

        threading.Thread(target=run, daemon=True).start()
        wait()

    def look_for_update(self):
        self.background(lambda: stp_update.check(stp_paths.VERSION), self.offer_update)

    def offer_update(self, update, error):
        if not update:  # a jour, ou GitHub injoignable : on ne derange pas
            return
        bar = tkinter.Frame(self.window, bg="#3a2a55")
        bar.pack(fill="x", side="top", before=self.window.pack_slaves()[0])
        text = tkinter.Label(bar, text=f"Nouvelle version {update['version']} disponible.", bg="#3a2a55", fg=FG,
                             font=("Segoe UI", 11, "bold"))
        text.pack(side="left", padx=12, pady=6)
        button = tkinter.Button(bar, text="Installer", bg=ACCENT, fg="#001018", font=("Segoe UI", 10, "bold"), padx=14)
        button.pack(side="right", padx=12, pady=6)
        share = [0.0]

        def follow():
            if str(button["state"]) == "disabled" and share[0] < 1:
                text.config(text=f"Téléchargement de la version {update['version']} : {int(share[0] * 100)} %")
                self.window.after(300, follow)

        def finished(installer, error):
            button.config(state="normal")
            if error:
                text.config(text="Téléchargement impossible. Réessayez plus tard.")
                messagebox.showerror(TASK, f"Mise à jour non téléchargée : {error}")
            elif stp_update.install(installer):
                text.config(text="Installation en cours : STP Dashboard va se relancer.")
                button.config(state="disabled")
            else:
                text.config(text="Installation annulée.")

        def start():
            button.config(state="disabled")
            follow()
            self.background(lambda: stp_update.download(update, progress=lambda s: share.__setitem__(0, s)), finished)

        button.config(command=start)

    def watch_screen(self):
        if engine_running():
            self.screen.config(text=MESSAGES.get(read_status(), "Recherche de l'écran…"))
        else:
            self.screen.config(text="Affichage arrêté : cliquez sur « Appliquer à l'écran » pour le relancer.")
        self.window.after(1000, self.watch_screen)

    def icon_section(self):
        self.title("Icône de l'application")
        row = tkinter.Frame(self.window, bg=BG)
        row.pack(padx=12, pady=(0, 6))
        for icon in sorted((ICONS / "choix").glob("*.ico")):
            tkinter.Button(row, image=self.photo(icon.with_suffix(".png"), (64, 64)), text=icon.stem, compound="top",
                           bg=BG, fg=FG, command=lambda p=icon: self.set_icon(p)).pack(side="left", padx=4)
        tkinter.Button(row, text="Importer\nune image…", command=self.import_icon, height=4).pack(side="left", padx=8)

    def title(self, text):
        tkinter.Label(self.window, text=text, bg=BG, fg=FG, font=("Segoe UI", 13, "bold")).pack(pady=8)

    def photo(self, path, size):
        image = ImageTk.PhotoImage(Image.open(path).convert("RGBA").resize(size, Image.LANCZOS))
        self.images.append(image)
        return image

    def apply(self):
        write_theme(CONFIG, self.choice.get())  # recharge a chaud par le programme d'affichage
        if ensure_screen_running():
            self.status.config(text="Configuration appliquée (environ 3 s sur l'écran).")
        else:
            self.status.config(text="Configuration enregistrée, mais l'écran n'a pas pu être lancé.")

    def set_icon(self, icon: Path):
        try:
            apply_icon(icon)
            self.window.iconbitmap(default=str(icon))
            self.status.config(text=f"Icône « {icon.stem} » appliquée.")
        except Exception as e:
            messagebox.showerror(TASK, f"Icône non appliquée : {e}")

    def import_icon(self):
        source = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.ico *.webp")])
        if not source:
            return
        image = Image.open(source).convert("RGBA")
        side = max(image.size)
        square = Image.new("RGBA", (side, side))
        square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
        square = square.resize((256, 256), Image.LANCZOS)
        target = ICONS / "choix" / f"{Path(source).stem}.ico"
        if target.exists():
            shutil.copy(target, target.with_suffix(".ico.bak"))
        square.save(target.with_suffix(".png"))
        square.save(target, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
        self.set_icon(target)


ABOUT = f"""{stp_paths.APP}
Version {stp_paths.VERSION}

Copyright © 2026 les auteurs de STP Dashboard
Copyright © 2021-2026 Matthieu Houdebine (mathoudebine) et les contributeurs
de turing-smart-screen-python, dont ce logiciel est une version modifiée.

Logiciel libre sous licence GNU GPL version 3 ou ultérieure : vous pouvez
l'utiliser, l'étudier, le modifier et le redistribuer selon ses termes.
Il est fourni SANS AUCUNE GARANTIE.
Le code source complet est fourni avec cette copie
et publié sur https://github.com/LL82Kals/stp-dashboard"""


def about(parent=None):
    window = tkinter.Toplevel(parent) if parent else tkinter.Tk()
    window.title(f"À propos de {stp_paths.APP}")
    window.configure(bg=BG)
    window.resizable(False, False)
    if not parent:
        window.iconbitmap(default=str(ICONS / "stp.ico"))
    tkinter.Label(window, text=ABOUT, bg=BG, fg=FG, font=("Segoe UI", 10), justify="center").pack(padx=24, pady=16)
    row = tkinter.Frame(window, bg=BG)
    row.pack(pady=(0, 14))
    for label, target in (("Licence GPL", ROOT / "LICENSE"), ("Composants tiers", ROOT / "THIRD-PARTY.txt"),
                          ("Code source", ROOT.parent / "Source" if stp_paths.FROZEN else ROOT)):
        tkinter.Button(row, text=label, command=lambda t=target: open_document(t), bg=BG, fg=FG,
                       padx=8).pack(side="left", padx=4)
    if not parent:
        window.mainloop()


def open_document(path: Path):
    try:
        if path.is_dir():
            os.startfile(path)
        else:
            subprocess.Popen(["notepad.exe", str(path)])
    except OSError as e:
        messagebox.showerror(TASK, f"Impossible d'ouvrir {path} : {e}")


def main():
    App().window.mainloop()


if __name__ == "__main__":
    main()

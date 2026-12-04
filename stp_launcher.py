# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# STP Dashboard (2026) : point d'entree unique du programme.
#   (sans option) / --settings : fenetre de reglages (lance aussi l'affichage)
#   --engine : affichage sur l'ecran        --about : a propos
#   --stop : arrete proprement l'affichage
#   --check-update : 0 si GitHub Releases repond (essais), resultat dans update.txt du dossier des reglages
#   --check-sensors : releve des capteurs ecrit dans sensors.txt du dossier des reglages (diagnostic, essais)
#   --register-task [--logon] / --unregister-task : taches planifiees (droits administrateur), utilisees par l'installeur
import ctypes
import os
import subprocess
import sys
import tempfile
import time

TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>{trigger}</Triggers>
  <Principals><Principal id="Author">
    <GroupId>S-1-5-32-545</GroupId><RunLevel>LeastPrivilege</RunLevel>
  </Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec>
    <Command>{command}</Command><Arguments>--engine</Arguments><WorkingDirectory>{folder}</WorkingDirectory>
  </Exec></Actions>
</Task>
"""
LOGON = "<LogonTrigger><Delay>PT15S</Delay></LogonTrigger>"
TASK = "STP Dashboard"
SENSOR_TASK = "STP Dashboard Capteurs"  # tache de la beta 2, remplacee par un service : seulement supprimee


def schtasks(*arguments) -> int:
    return subprocess.run(["schtasks", *arguments], capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW).returncode


def task_xml(logon: bool, command: str) -> str:
    from xml.sax.saxutils import escape
    return TASK_XML.format(trigger=LOGON if logon else "", command=escape(command),
                           folder=escape(os.path.dirname(command)))


def create_task(name: str, xml: str) -> int:
    handle, path = tempfile.mkstemp(suffix=".xml")
    os.close(handle)
    try:
        with open(path, "w", encoding="utf-16") as f:
            f.write(xml)
        return schtasks("/create", "/tn", name, "/xml", path, "/f")
    finally:
        os.remove(path)


def remove_old_sensor_task():
    schtasks("/end", "/tn", SENSOR_TASK)
    schtasks("/delete", "/tn", SENSOR_TASK, "/f")


def register_task(logon: bool) -> int:
    remove_old_sensor_task()
    return create_task(TASK, task_xml(logon, sys.executable))


def unregister_task() -> int:
    remove_old_sensor_task()
    return schtasks("/delete", "/tn", TASK, "/f")


def stop_engine():
    import win32con
    import win32gui
    from main import WINDOW_CLASS
    window = win32gui.FindWindow(WINDOW_CLASS, None)
    if window:
        try:
            win32gui.PostMessage(window, win32con.WM_CLOSE, 0, 0)
            time.sleep(5)
        except win32gui.error:
            pass
    if getattr(sys, "frozen", False):  # fenetres ouvertes ou affichage en attente de l'ecran
        subprocess.run(["taskkill", "/f", "/im", os.path.basename(sys.executable), "/fi", f"PID ne {os.getpid()}"],
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def check_update() -> int:
    from library import stp_paths, stp_update
    try:
        update = stp_update.check(stp_paths.VERSION)
        text, code = f"ok {update['version'] if update else 'a jour'}", 0
    except Exception as e:
        text, code = f"erreur {type(e).__name__} : {e}", 1
    (stp_paths.DATA / "update.txt").write_text(text, encoding="utf-8")
    return code


def check_sensors() -> int:
    from library import stp_cpu_sensor, stp_paths
    result = stp_cpu_sensor.probe()
    values = {"status": result["status"], "admin": int(ctypes.windll.shell32.IsUserAnAdmin() != 0),
              "cpu": result["cpu"], "temperature": result["temperature"], "error": result["error"]}
    text = "".join(f"{key}={value}\n" for key, value in values.items())
    (stp_paths.DATA / "sensors.txt").write_text(text, encoding="utf-8")
    return 0


def dispatch(arguments) -> int:
    action = arguments[0] if arguments else "--settings"
    if action == "--engine":
        import main
        main.run()
    elif action == "--about":
        import stp_app
        stp_app.about()
    elif action == "--stop":
        stop_engine()
    elif action == "--check-update":
        return check_update()
    elif action == "--check-sensors":
        return check_sensors()
    elif action == "--register-task":
        return register_task("--logon" in arguments)
    elif action == "--unregister-task":
        return unregister_task()
    else:
        import stp_app
        stp_app.main()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(dispatch(sys.argv[1:]))
    except SystemExit:
        raise
    except BaseException as error:
        try:
            from library.log import logger
            logger.exception("Fatal error")
        except Exception:
            pass
        ctypes.windll.user32.MessageBoxW(
            None, f"STP Dashboard a rencontré une erreur et doit se fermer.\n\n{type(error).__name__} : {error}\n\n"
                  "Le détail est dans le journal : %LOCALAPPDATA%\\STP Dashboard\\log.log", "STP Dashboard", 0x10)
        sys.exit(1)

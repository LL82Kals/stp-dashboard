# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# STP Dashboard (2026) : point d'entree unique du programme.
#   (sans option) / --settings : fenetre de reglages (lance aussi l'affichage)
#   --engine : affichage sur l'ecran        --about : a propos
#   --stop : arrete proprement l'affichage
#   --register-task [--logon] / --unregister-task : taches planifiees (droits administrateur), utilisees par l'installeur
#   --sensors [--once] [--out dossier] : releve de la temperature du processeur (tache « STP Dashboard Capteurs »)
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
SENSOR_TASK = "STP Dashboard Capteurs"
# releve des capteurs : compte systeme, des le demarrage, quel que soit le compte de l'utilisateur
SENSOR_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers><BootTrigger/></Triggers>
  <Principals><Principal id="Author">
    <UserId>S-1-5-18</UserId><RunLevel>HighestAvailable</RunLevel>
  </Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec>
    <Command>{command}</Command><Arguments>--sensors</Arguments><WorkingDirectory>{folder}</WorkingDirectory>
  </Exec></Actions>
</Task>
"""


def schtasks(*arguments) -> int:
    return subprocess.run(["schtasks", *arguments], capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW).returncode


def task_xml(logon: bool, command: str, template: str = TASK_XML) -> str:
    from xml.sax.saxutils import escape
    return template.format(trigger=LOGON if logon else "", command=escape(command),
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


def register_task(logon: bool) -> int:
    sensors = create_task(SENSOR_TASK, task_xml(False, sys.executable, SENSOR_XML))
    if sensors == 0:
        sensors = schtasks("/run", "/tn", SENSOR_TASK)
    display = create_task(TASK, task_xml(logon, sys.executable))
    return display or sensors


def unregister_task() -> int:
    schtasks("/end", "/tn", SENSOR_TASK)
    sensors = schtasks("/delete", "/tn", SENSOR_TASK, "/f")
    return schtasks("/delete", "/tn", TASK, "/f") or sensors


def read_sensors(arguments) -> int:
    """Sans fenetre ni message : ce mode tourne sous le compte systeme."""
    try:
        from library import stp_cpu_sensor
        folder = arguments[arguments.index("--out") + 1] if "--out" in arguments else None
        return stp_cpu_sensor.run(folder, once="--once" in arguments)
    except Exception:
        return 1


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
    elif action == "--register-task":
        return register_task("--logon" in arguments)
    elif action == "--unregister-task":
        return unregister_task()
    elif action == "--sensors":
        return read_sensors(arguments)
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

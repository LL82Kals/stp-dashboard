# SPDX-License-Identifier: GPL-3.0-or-later
# PyInstaller : programme autonome (Python et bibliotheques inclus). Lance par packaging/build_release.py
from pathlib import Path

ROOT = Path(SPECPATH).parent
VERSION = "1.0.0.3"
datas = []


def add(source: Path, target: str):
    datas.append((str(source), target))


add(ROOT / "res/themes/default.yaml", "res/themes")
for folder in sorted((ROOT / "res/themes").iterdir()):
    if folder.name == "STP" or folder.name.startswith(("STP9_", "STPD_")):
        for name in ("theme.yaml", "background.png", "preview.png"):
            add(folder / name, f"res/themes/{folder.name}")
for font in ("jetbrains-mono", "roboto", "roboto-mono"):
    for f in (ROOT / "res/fonts" / font).iterdir():
        if f.suffix in (".ttf", ".txt"):
            add(f, f"res/fonts/{font}")
icons = ROOT / "res/icons/stp-dashboard"
add(icons / "choix/8 Maximum.ico", "res/icons/stp-dashboard")  # renomme stp.ico par build_release.py
add(icons / "64.png", "res/icons/stp-dashboard")
lhm = ROOT / "external/LibreHardwareMonitor"
for name in ("LibreHardwareMonitorLib", "HidSharp", "BlackSharp.Core", "DiskInfoToolkit", "RAMSPDToolkit-NDD",
             "System.Buffers", "System.Memory", "System.Numerics.Vectors", "System.Runtime.CompilerServices.Unsafe"):
    add(lhm / f"{name}.dll", "external/LibreHardwareMonitor")
add(lhm / "LICENSE", "external/LibreHardwareMonitor")
for name in ("LibreHardwareService.msi", "LICENSE.txt"):
    add(ROOT / "external/LibreHardwareService" / name, "external/LibreHardwareService")
add(ROOT / "external/PawnIO/PawnIO_setup.exe", "external/PawnIO")
add(ROOT / "external/PawnIO/LICENSE", "external/PawnIO")
add(ROOT / "packaging/config.default.yaml", "packaging")
for name in ("LICENSE", "THIRD-PARTY.txt", "README-STP.txt", "PRIVACY.txt"):
    add(ROOT / name, ".")
add(ROOT / "licenses", "licenses")

a = Analysis([str(ROOT / "stp_launcher.py")], pathex=[str(ROOT)], datas=datas,
             hiddenimports=["main", "stp_app", "clr", "pythonnet", "win32com.shell.shell", "win32com.propsys.propsys",
                            "pystray._win32", "babel.numbers", "serial.tools.list_ports_windows", "pyadl", "GPUtil",
                            "library.stp_cpu_sensor", "library.stp_update", "library.sensors.sensors_python", "library.sensors.sensors_librehardwaremonitor"],
             excludes=["matplotlib", "scipy", "pandas", "pytest", "IPython", "ruamel", "sv_ttk", "tktooltip"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="STPDashboard", console=False,
          icon=str(icons / "choix/8 Maximum.ico"), version=str(ROOT / "packaging/version_info.txt"),
          disable_windowed_traceback=True, uac_admin=False)
coll = COLLECT(exe, a.binaries, a.datas, name="STPDashboard")

# PyInstaller recipe for Mod Tutor. Run from the repository root:
#     pyinstaller --noconfirm packaging/modtutor.spec
# Makes dist/ModTutor/ (a folder app). The release workflow turns it into the
# Linux AppImage or the Windows installer.
import os
import sys

ROOT = os.path.abspath(".")
WINDOWS = sys.platform.startswith("win")

datas = [(os.path.join(ROOT, "modtutor", sub), os.path.join("modtutor", sub))
         for sub in ("stock", "fonts", "art")]

a = Analysis(
    [os.path.join(ROOT, "packaging", "launcher.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=[],
    excludes=["tkinter", "pytest", "PySide6.QtWebEngineCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtMultimedia"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ModTutor",
    console=False,                       # no black terminal window on Windows
    icon=os.path.join(ROOT, "packaging", "windows", "modtutor.ico") if WINDOWS else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ModTutor")

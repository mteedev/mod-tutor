"""
desktop.py - put the AppImage in the Linux app menu, with its icon in the dock.

A Linux desktop shows an app's icon in the dock by matching the running window to an
installed .desktop file with the same name ("mod-tutor"). An AppImage that's simply
double-clicked isn't installed, so the dock shows a generic icon and the app isn't in
the menu. This writes the two small files that fix that:

    ~/.local/share/applications/mod-tutor.desktop
    ~/.local/share/icons/hicolor/256x256/apps/mod-tutor.png

Nothing here runs on Windows (the installer makes the shortcuts there) or when Mod
Tutor runs from its source folder.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Optional

ICON_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "art", "icon.png")


def appimage() -> str:
    """The AppImage file we're running from, or "" when we're not in one."""
    path = os.environ.get("APPIMAGE", "")
    return path if path and os.path.isfile(path) and sys.platform.startswith("linux") else ""


def _data_home(home: Optional[str] = None) -> str:
    if home:
        return home
    return os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local",
                                                           "share")


def entry_path(home: Optional[str] = None) -> str:
    return os.path.join(_data_home(home), "applications", "mod-tutor.desktop")


def icon_path(home: Optional[str] = None) -> str:
    return os.path.join(_data_home(home), "icons", "hicolor", "256x256", "apps",
                        "mod-tutor.png")


def entry_text(exec_path: str) -> str:
    quoted = '"' + exec_path.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Name=Mod Tutor",
        "GenericName=Truck sim paint job builder",
        "Comment=Build ATS and ETS2 paint job mods, and learn how they're made by hand",
        f"Exec={quoted}",
        "Icon=mod-tutor",
        "Categories=Graphics;Development;",
        "Keywords=ATS;ETS2;American Truck Simulator;Euro Truck Simulator;mod;skin;paint job;",
        "StartupWMClass=mod-tutor",
        "Terminal=false",
        "X-ModTutor-AppImage=true",
        "",
    ])


def installed_exec(home: Optional[str] = None) -> str:
    """The AppImage the menu entry points at, or "" if there's no entry."""
    try:
        with open(entry_path(home), encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("Exec="):
                    value = line[5:].strip()
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
                    return value
    except OSError:
        pass
    return ""


def install(exec_path: str, home: Optional[str] = None) -> str:
    """Write (or rewrite) the menu entry and icon. Returns the entry's path."""
    entry = entry_path(home)
    os.makedirs(os.path.dirname(entry), exist_ok=True)
    os.makedirs(os.path.dirname(icon_path(home)), exist_ok=True)
    shutil.copyfile(ICON_SRC, icon_path(home))
    tmp = entry + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(entry_text(exec_path))
    os.chmod(tmp, 0o755)
    os.replace(tmp, entry)
    if shutil.which("update-desktop-database"):          # nudge menus that need it
        subprocess.run(["update-desktop-database", os.path.dirname(entry)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return entry


def keep_in_step(home: Optional[str] = None) -> bool:
    """If there's a menu entry but it points at an older or moved AppImage, point it at
    this one. Returns True when it changed something."""
    current = appimage()
    old = installed_exec(home)
    if current and old and old != current:
        install(current, home)
        return True
    return False

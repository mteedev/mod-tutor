"""
library.py - where Mod Tutor keeps truck profiles, and how they're shown to people.

Profiles live in the user's own data folder, never in the repo:

    Linux:   ~/.local/share/Mod Tutor/profiles/<game>/<truck>.json
    Windows: %APPDATA%\\Mod Tutor\\profiles\\<game>\\<truck>.json

Also: turning SCS's internal names into something readable when no locale
file is at hand ("@@cabin_hi_rise_sleeper@@" -> "Hi rise sleeper").
"""
from __future__ import annotations

import json
import os
import sys
from typing import Optional

# Truck makes as SCS spells them in tokens -> how people write them
MAKES = {"intnational": "International", "westernstar": "Western Star",
         "freightliner": "Freightliner", "kenworth": "Kenworth", "peterbilt": "Peterbilt",
         "mack": "Mack", "volvo": "Volvo", "scania": "Scania", "daf": "DAF", "man": "MAN",
         "iveco": "Iveco", "renault": "Renault", "mercedes": "Mercedes-Benz"}
_PREFIXES = ("cabin_", "pj_", "chassis_")


def data_dir() -> str:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Mod Tutor")


def profiles_dir(game: str, root: Optional[str] = None) -> str:
    return os.path.join(root or os.path.join(data_dir(), "profiles"), game)


def stock_profiles(game: str, root: Optional[str] = None) -> list:
    """All saved profiles for a game, sorted by make then model. Unreadable files are skipped."""
    folder = profiles_dir(game, root)
    found = []
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    prof = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(prof, dict) and prof.get("truck") and prof.get("cabins") is not None:
                found.append(prof)
    return sorted(found, key=lambda p: (make_of(p["truck"]), truck_label(p["truck"])))


def make_of(token: str) -> str:
    first = token.split(".", 1)[0]
    return MAKES.get(first, first.replace("_", " ").title())


def truck_label(token: str) -> str:
    """'peterbilt.579' -> 'Peterbilt 579'; 'intnational.lonestar' -> 'International Lonestar'."""
    parts = token.split(".", 1)
    model = parts[1].replace("_", " ") if len(parts) > 1 else ""
    model = model if any(ch.isdigit() for ch in model) else model.title()
    return f"{make_of(token)} {model}".strip()


def readable(name: Optional[str], fallback: str = "") -> str:
    """A locale key made readable when there's no locale file; plain names pass through."""
    if not name:
        return fallback
    if name.startswith("@@") and name.endswith("@@"):
        key = name[2:-2]
        for prefix in _PREFIXES:
            if key.startswith(prefix):
                key = key[len(prefix):]
                break
        text = key.replace("_", " ").strip()
        return text[:1].upper() + text[1:] if text else fallback
    return name


def cabin_label(cabin: dict) -> str:
    """'Hi rise sleeper (exclusive)': readable name plus the short token modders know."""
    token = cabin["unit"].split(".", 1)[0]
    name = cabin.get("display_name") or readable(cabin.get("name"), token)
    return name if name == token else f"{name} ({token})"

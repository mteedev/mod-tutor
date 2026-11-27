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


BUNDLED_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stock")

# What a shipped stock profile keeps: enough to skin, nothing from SCS's content
STOCK_TOP_KEYS = ("truck", "game", "profile_version", "scanned", "info", "brand_name",
                  "series_name", "cabins", "accessories", "stock")
STOCK_CABIN_KEYS = ("unit", "name", "display_name")
STOCK_ACCESSORY_KEYS = ("unit", "name", "display_name", "type", "paint")


def _read_folder(folder: str) -> list:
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
            if isinstance(prof, dict) and prof.get("truck") and prof.get("cabins"):
                found.append(prof)
    return found


def _sorted(profiles: list) -> list:
    return sorted(profiles, key=lambda p: (brand_of(p).lower(), profile_label(p).lower()))


def stock_profiles(game: str, root: Optional[str] = None,
                   bundled_root: Optional[str] = BUNDLED_ROOT) -> list:
    """Stock trucks for a game: the ones shipped with Mod Tutor, plus any you scanned
    yourself (yours win, so a fresh scan after a game update takes over)."""
    by_truck = {}
    if bundled_root:
        for prof in _read_folder(os.path.join(bundled_root, game)):
            by_truck[prof["truck"]] = dict(prof, origin="shipped")
    for prof in _read_folder(profiles_dir(game, root)):
        by_truck[prof["truck"]] = dict(prof, origin="yours")
    return _sorted(list(by_truck.values()))


def trim_for_stock(profile: dict) -> dict:
    """A scanned profile cut down to what a skinner needs, for shipping with Mod Tutor."""
    out = {k: profile.get(k) for k in STOCK_TOP_KEYS if k in profile}
    out["stock"] = True
    out["cabins"] = [{k: c.get(k) for k in STOCK_CABIN_KEYS} for c in profile.get("cabins", [])]
    out["accessories"] = [{k: a.get(k) for k in STOCK_ACCESSORY_KEYS}
                          for a in profile.get("accessories", [])
                          if a.get("paint") in ("likely", "check")]
    return out


def is_trimmed_stock(profile) -> bool:
    """True only for a profile shaped exactly like trim_for_stock's output."""
    if not isinstance(profile, dict) or profile.get("stock") is not True:
        return False
    if set(profile) - set(STOCK_TOP_KEYS):
        return False
    if any(set(c) - set(STOCK_CABIN_KEYS) for c in profile.get("cabins", [])):
        return False
    return not any(set(a) - set(STOCK_ACCESSORY_KEYS) for a in profile.get("accessories", []))


# ---- remembered mods (your data folder only, never shipped) -----------------

def mods_dir(game: str, root: Optional[str] = None) -> str:
    return os.path.join(profiles_dir(game, root), "mods")


def _slug(text: str) -> str:
    keep = "".join(ch.lower() if ch.isalnum() else "_" for ch in text)
    return "_".join(part for part in keep.split("_") if part) or "mod"


def remember_mod(profiles: list, mod_path: str, game: str, root: Optional[str] = None) -> list:
    """Save scanned mod trucks so the Mod list shows them next time without rescanning."""
    folder = mods_dir(game, root)
    os.makedirs(folder, exist_ok=True)
    saved = []
    for prof in profiles:
        manifest = (prof.get("sources") or [{}])[0] if prof.get("sources") else {}
        mod_name = manifest.get("display_name") or os.path.splitext(os.path.basename(mod_path))[0]
        version = manifest.get("version")
        record = dict(prof, mod_name=mod_name, mod_version=version, mod_path=mod_path)
        name = f"{_slug(os.path.basename(mod_path))}__{prof['truck']}.json"
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, ensure_ascii=False)
        saved.append(record)
    return saved


def remembered_mods(game: str, root: Optional[str] = None) -> list:
    return sorted(_read_folder(mods_dir(game, root)),
                  key=lambda p: (mod_label(p).lower()))


def mod_label(profile: dict) -> str:
    """'Peterbilt 389 (389 Legacy v1.49b)', or just 'Peterbilt 389 Legacy v1.49b' when the
    mod's own name already says which truck it is."""
    name = profile.get("mod_name") or "mod"
    version = profile.get("mod_version")
    tail = f"{name} {version}" if version and str(version) not in name else name
    truck = profile_label(profile)
    if truck.lower() in name.lower():
        return tail
    return f"{truck} ({tail})"


def brand_of(profile: dict) -> str:
    """SCS's brand name when the profile has it, else a guess from the token."""
    return profile.get("brand_name") or make_of(profile["truck"])


def profile_label(profile: dict) -> str:
    """'Peterbilt 579' from SCS's own brand and series names, else a guess from the token."""
    if profile.get("brand_name") and profile.get("series_name"):
        return f"{profile['brand_name']} {profile['series_name']}"
    return truck_label(profile["truck"])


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


# --------------------------------------------------------------------------
# Sticker shelf: the user's own stickers, kept in the data folder for reuse
# --------------------------------------------------------------------------
STICKER_TYPES = (".png", ".jpg", ".jpeg")


def stickers_dir(root: Optional[str] = None) -> str:
    return root or os.path.join(data_dir(), "stickers")


def shelf_stickers(root: Optional[str] = None) -> list:
    """The stickers on the shelf, newest first."""
    folder = stickers_dir(root)
    if not os.path.isdir(folder):
        return []
    paths = [os.path.join(folder, f) for f in os.listdir(folder)
             if f.lower().endswith(STICKER_TYPES)]
    return sorted(paths, key=lambda p: (-os.path.getmtime(p), p))


def add_to_shelf(path: str, root: Optional[str] = None) -> str:
    """Copy a picture onto the shelf and return the copy's path. A picture that's
    already there (same content) isn't copied twice; it just moves to the front."""
    import hashlib
    import shutil
    folder = stickers_dir(root)
    if os.path.dirname(os.path.abspath(path)) == os.path.abspath(folder):
        os.utime(path)
        return path
    with open(path, "rb") as fh:
        digest = hashlib.sha1(fh.read()).hexdigest()
    os.makedirs(folder, exist_ok=True)
    for existing in shelf_stickers(root):
        with open(existing, "rb") as fh:
            if hashlib.sha1(fh.read()).hexdigest() == digest:
                os.utime(existing)
                return existing
    stem, ext = os.path.splitext(os.path.basename(path))
    dest = os.path.join(folder, stem + ext.lower())
    n = 2
    while os.path.exists(dest):
        dest = os.path.join(folder, f"{stem}-{n}{ext.lower()}")
        n += 1
    shutil.copyfile(path, dest)
    return dest


def remove_from_shelf(path: str, root: Optional[str] = None) -> None:
    """Take a sticker off the shelf (only files inside the shelf folder)."""
    if os.path.dirname(os.path.abspath(path)) == os.path.abspath(stickers_dir(root)):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass

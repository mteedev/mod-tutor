"""
preflight.py - every check a paint job must pass before it's built, one at a time.

The Build stage runs these in order and lights each one up. Nothing here needs
Qt, so the same checks work from the command line or in tests.

    for check in CHECKS:
        status, message = check.run(ctx)      # "go", "caution" or "fail"

A "fail" stops the build; "caution" is shown but doesn't stop it (for example,
an older copy of the mod that will be replaced). Every check says which stage
fixes it, and has a short lesson for the teaching moment.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Callable, Optional

from .paintjob import BuildError, check_id, load_skin

GO, CAUTION, FAIL = "go", "caution", "fail"
GAME_FOLDERS = {"ats": "American Truck Simulator", "ets2": "Euro Truck Simulator 2"}


def game_mod_folders(game: str, documents: Optional[str] = None) -> list:
    """Where the game looks for mods on this computer, most likely first.
    Linux keeps them in ~/.local/share/<game>/mod (or inside Steam's Flatpak);
    Windows in Documents\\<game>\\mod."""
    name = GAME_FOLDERS.get(game)
    if not name:
        return []
    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        docs = documents or os.path.join(os.environ.get("USERPROFILE", home), "Documents")
        candidates = [os.path.join(docs, name, "mod")]
    else:
        data = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
        candidates = [os.path.join(data, name, "mod"),
                      os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local",
                                   "share", name, "mod")]
    found = [c for c in candidates if os.path.isdir(os.path.dirname(c))]
    return found or candidates[:1]


@dataclass
class Context:
    """Everything the checks look at."""
    spec: object
    game: str = ""
    profile: Optional[dict] = None
    finish: str = ""
    folder: str = ""                  # where the .scs goes
    file_name: str = ""               # e.g. widewhite.scs
    notes: list = field(default_factory=list)


@dataclass
class Check:
    title: str                        # shown on the dashboard, e.g. "Skin picture"
    stage: int                        # which stage fixes it (0 = Truck)
    lesson: str                       # the teaching moment, if it fails
    run: Callable                     # (Context) -> (status, message)


def _truck(ctx):
    if not ctx.game:
        return FAIL, "No game picked."
    if not ctx.spec.truck:
        return FAIL, "No truck picked."
    return GO, ctx.spec.truck


def _cabs(ctx):
    spec = ctx.spec
    if not spec.cabins:
        return FAIL, "No cab ticked."
    wrong = [c for c in spec.cabins if not c.endswith(f".{spec.truck}.cabin")]
    if ctx.profile is not None:
        known = {c["unit"] for c in ctx.profile.get("cabins", [])}
        wrong += [c for c in spec.cabins if c not in known and c not in wrong]
    if wrong:
        return FAIL, f"Not a cab of {spec.truck}: {', '.join(wrong)}."
    return GO, f"{len(spec.cabins)} cab{'s' if len(spec.cabins) > 1 else ''}"


def _skin(ctx):
    if not ctx.spec.skin_png:
        return FAIL, "No skin chosen."
    if not os.path.isfile(ctx.spec.skin_png):
        return FAIL, f"Can't find {os.path.basename(ctx.spec.skin_png)} any more."
    notes = []
    try:
        img = load_skin(ctx.spec.skin_png, notes, ctx.spec.mode)
    except BuildError as exc:
        return FAIL, str(exc)
    if notes:
        return CAUTION, " ".join(notes)
    return GO, f"{img.size[0]} x {img.size[1]}"


def _names(ctx):
    spec = ctx.spec
    try:
        check_id(spec.id)
    except BuildError as exc:
        return FAIL, str(exc).split(" ID:")[0]
    if not spec.name.strip():
        return FAIL, "The paint job has no name."
    for label, value in (("name", spec.name), ("author", spec.author)):
        if '"' in value:
            return FAIL, f'The {label} has a double quote (") in it.'
    return GO, f'"{spec.name}" ({spec.id})'


def _shop(ctx):
    spec = ctx.spec
    if spec.price < 0 or spec.unlock < 0:
        return FAIL, "Price and unlock level can't be negative."
    return GO, f"${spec.price:,}, level {spec.unlock}"


def _finish(ctx):
    if not ctx.finish:
        return FAIL, "No finish picked."
    if ctx.spec.mode == "colormask" and ctx.spec.metallic:
        return FAIL, "Metallic flakes can't go on a color mask."
    return GO, {"plain": "Plain (airbrush)", "metallic": "Metallic",
                "colormask": "Color mask"}.get(ctx.finish, ctx.finish)


def _pictures(ctx):
    from PIL import Image
    spec = ctx.spec
    for label, path in (("shop icon", spec.icon_png), ("Mod Manager picture", spec.mod_icon)):
        if path:
            try:
                with Image.open(path):
                    pass
            except (OSError, ValueError):
                return FAIL, f"Can't open your {label} ({os.path.basename(path)})."
    from .pictures import font_missing
    for layer in spec.layers:
        if layer.kind == "sticker" and not os.path.isfile(layer.path):
            return FAIL, f"Can't find the sticker {os.path.basename(layer.path)}."
        if layer.kind == "text" and font_missing(layer.font):
            return CAUTION, f"Font {os.path.basename(layer.font)} missing; Barlow Bold is used."
    own = sum(1 for p in (spec.icon_png, spec.mod_icon) if p)
    return GO, ("your own" if own == 2 else "made from your skin" if own == 0
                else "one yours, one made from your skin")


def _manifest(ctx):
    spec = ctx.spec
    for label, value in (("mod title", spec.mod_name), ("version", spec.version)):
        if '"' in (value or ""):
            return FAIL, f'The {label} has a double quote (") in it.'
    if not (spec.version or "").strip():
        return FAIL, "The version is empty."
    return GO, f'"{spec.mod_name or spec.name}" v{spec.version}'


def _destination(ctx):
    if not ctx.folder:
        return FAIL, "No folder chosen."
    if not ctx.file_name.lower().endswith(".scs") or os.sep in ctx.file_name or \
            "/" in ctx.file_name:
        return FAIL, "The file name must end in .scs and can't contain folders."
    probe = ctx.folder
    while probe and not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    if not probe or not os.access(probe, os.W_OK):
        return FAIL, f"Can't write to {ctx.folder}."
    target = os.path.join(ctx.folder, ctx.file_name)
    if os.path.exists(target):
        return CAUTION, f"{ctx.file_name} is already there and will be replaced."
    if not os.path.isdir(ctx.folder):
        return CAUTION, f"{ctx.folder} doesn't exist yet; it will be made."
    return GO, target


CHECKS = [
    Check("Game and truck", 0, "Every paint job is made for one truck, in one game. The "
          "truck's code goes into the paint job's own name, like widewhite.peterbilt.389.",
          _truck),
    Check("Cabs", 0, "The paint job only shows up in the shop for the cabs it lists in "
          "suitable_for. No cabs means nobody can buy it.", _cabs),
    Check("Skin picture", 1, "The skin must be a square picture: 1024, 2048 or 4096 pixels. "
          "Games load textures in powers of two.", _skin),
    Check("Name and ID", 2, "The ID becomes part of file names and unit names, so it's "
          "strict: lowercase letters, numbers and _ only, 12 characters at most.", _names),
    Check("Shop price and unlock", 2, "Price is what players pay in the paint shop; unlock "
          "is the player level needed before it appears.", _shop),
    Check("Finish", 3, "Plain, Metallic or Color mask. The game won't put metallic flakes "
          "on a color mask, so those two never go together.", _finish),
    Check("Pictures", 4, "The shop icon and Mod Manager picture are packed into the mod. "
          "Every picture they use has to be there when you build.", _pictures),
    Check("Mod Manager details", 5, "The manifest is the mod's ID card. Its text sits "
          "inside double quotes, so it can't contain double quotes itself.", _manifest),
    Check("Destination", 5, "The .scs file goes in the game's mod folder, where the Mod "
          "Manager finds it. Mod Tutor needs permission to write there.", _destination),
]


def run_all(ctx: Context) -> list:
    """[(check, status, message)] for every check, without the animation."""
    out = []
    for check in CHECKS:
        try:
            status, message = check.run(ctx)
        except Exception as exc:          # a check must never crash the dashboard
            status, message = FAIL, f"Couldn't check this: {exc}"
        out.append((check, status, message))
    return out

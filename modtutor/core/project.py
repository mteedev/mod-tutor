"""
project.py - Mod Tutor project files (.mtproj).

A project file remembers every answer, so a paint job can be opened again later
and changed. It's plain JSON, readable in any text editor.

    save_project("wide_white.mtproj", {"game": "ats", "source": "stock", ...}, spec)
    data, spec, problems = load_project("wide_white.mtproj")

What it does NOT hold: the skin or pictures themselves. It points to them, both
by full path and relative to the project file, so a project folder can be moved
or copied to another computer together with its pictures.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, fields

from .paintjob import ColorMask, Metallic, PaintJobSpec
from .pictures import PictureView

FORMAT = "mod-tutor-project"
VERSION = 1
EXTENSION = ".mtproj"
FILE_FIELDS = ("skin_png", "icon_png", "mod_icon")     # spec fields holding file paths


class ProjectError(ValueError):
    """A project file that can't be opened, explained in plain English."""


def _tuples(d: dict) -> dict:
    """JSON turns tuples into lists; colors are tuples in Mod Tutor."""
    return {k: tuple(v) if isinstance(v, list) and k != "cabins" else v for k, v in d.items()}


def _known(cls, d: dict) -> dict:
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in (d or {}).items() if k in names}


def spec_to_dict(spec: PaintJobSpec) -> dict:
    out = asdict(spec)
    for key in ("mask", "metallic", "picture_view"):
        if getattr(spec, key) is None:
            out[key] = None
    return out


def spec_from_dict(d: dict) -> PaintJobSpec:
    d = _tuples(_known(PaintJobSpec, d))
    for key, cls in (("mask", ColorMask), ("metallic", Metallic), ("picture_view", PictureView)):
        if d.get(key) is not None:
            d[key] = cls(**_tuples(_known(cls, d[key])))
    d.setdefault("truck", "")
    d.setdefault("cabins", [])
    d.setdefault("skin_png", "")
    d.setdefault("id", "")
    d.setdefault("name", "")
    d["cabins"] = list(d["cabins"])
    return PaintJobSpec(**d)


def save_project(path: str, meta: dict, spec: PaintJobSpec) -> None:
    """Write the project. meta holds the answers that aren't part of the spec
    (game, stock or mod, the mod's path, the chosen finish)."""
    folder = os.path.dirname(os.path.abspath(path))
    spec_d = spec_to_dict(spec)
    files = {}
    for key in FILE_FIELDS:
        value = spec_d.get(key)
        if value:
            full = os.path.abspath(value)
            try:
                rel = os.path.relpath(full, folder)
            except ValueError:            # another drive on Windows
                rel = None
            files[key] = {"path": full, "relative": rel}
    data = {"format": FORMAT, "version": VERSION, **meta, "spec": spec_d, "files": files}
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)                 # never leave a half-written project behind


def load_project(path: str) -> tuple:
    """Returns (meta, spec, problems). problems lists files that couldn't be found."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ProjectError(f"Couldn't open {path}: {exc.strerror or exc}") from None
    except json.JSONDecodeError:
        raise ProjectError(f"{os.path.basename(path)} isn't a Mod Tutor project "
                           f"(it isn't readable JSON).") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProjectError(f"{os.path.basename(path)} isn't a Mod Tutor project.")
    if int(data.get("version", 0)) > VERSION:
        raise ProjectError("This project was saved by a newer Mod Tutor. Update Mod Tutor "
                           "to open it.")
    spec = spec_from_dict(data.get("spec", {}))
    folder = os.path.dirname(os.path.abspath(path))
    problems = []
    for key in FILE_FIELDS:
        entry = (data.get("files") or {}).get(key)
        if not entry:
            continue
        rel = entry.get("relative")
        candidates = ([os.path.normpath(os.path.join(folder, rel))] if rel else []) + \
                     [entry.get("path")]
        found = next((c for c in candidates if c and os.path.isfile(c)), None)
        if found:
            setattr(spec, key, found)
        else:
            setattr(spec, key, "" if key == "skin_png" else None)
            problems.append(f"Couldn't find {os.path.basename(entry.get('path') or rel)}; "
                            f"choose it again.")
    meta = {k: v for k, v in data.items() if k not in ("format", "version", "spec", "files")}
    return meta, spec, problems

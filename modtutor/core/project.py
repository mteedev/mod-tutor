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
from .pictures import PictureView, ShopTweak, font_missing, layer_from_dict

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
    for key in ("mask", "metallic", "picture_view", "shop_tweak"):
        if getattr(spec, key) is None:
            out[key] = None
    return out


def spec_from_dict(d: dict) -> PaintJobSpec:
    d = _tuples(_known(PaintJobSpec, d))
    for key, cls in (("mask", ColorMask), ("metallic", Metallic), ("picture_view", PictureView),
                     ("shop_tweak", ShopTweak)):
        if d.get(key) is not None:
            d[key] = cls(**_tuples(_known(cls, d[key])))
    d.setdefault("truck", "")
    d.setdefault("cabins", [])
    d.setdefault("skin_png", "")
    d.setdefault("id", "")
    d.setdefault("name", "")
    d["cabins"] = list(d["cabins"])
    d["layers"] = [layer_from_dict(x) for x in (d.get("layers") or ()) if isinstance(x, dict)]
    return PaintJobSpec(**d)


def _file_entry(value: str, folder: str) -> dict:
    full = os.path.abspath(value)
    try:
        rel = os.path.relpath(full, folder)
    except ValueError:                    # another drive on Windows
        rel = None
    return {"path": full, "relative": rel}


def _find(entry: dict, folder: str):
    rel = entry.get("relative")
    candidates = ([os.path.normpath(os.path.join(folder, rel))] if rel else []) + \
                 [entry.get("path")]
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def save_project(path: str, meta: dict, spec: PaintJobSpec) -> None:
    """Write the project. meta holds the answers that aren't part of the spec
    (game, stock or mod, the mod's path, the chosen finish)."""
    folder = os.path.dirname(os.path.abspath(path))
    spec_d = spec_to_dict(spec)
    files = {}
    for key in FILE_FIELDS:
        value = spec_d.get(key)
        if value:
            files[key] = _file_entry(value, folder)
    for layer in spec_d.get("layers", []):
        if layer.get("kind") == "sticker" and layer.get("path"):
            layer["file"] = _file_entry(layer["path"], folder)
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
    folder = os.path.dirname(os.path.abspath(path))
    raw_spec = data.get("spec", {}) or {}
    problems = []
    for layer in raw_spec.get("layers") or []:
        if isinstance(layer, dict) and isinstance(layer.get("file"), dict):
            found = _find(layer["file"], folder)
            if found:
                layer["path"] = found
            else:
                problems.append(f"Couldn't find the sticker "
                                f"{os.path.basename(layer['file'].get('path') or '')}; "
                                f"choose it again.")
        if isinstance(layer, dict) and font_missing(layer.get("font", "")):
            problems.append(f"The font {os.path.basename(layer['font'])} isn't on this "
                            f"computer; Barlow Bold is used instead.")
    spec = spec_from_dict(raw_spec)
    for key in FILE_FIELDS:
        entry = (data.get("files") or {}).get(key)
        if not entry:
            continue
        found = _find(entry, folder)
        if found:
            setattr(spec, key, found)
        else:
            setattr(spec, key, "" if key == "skin_png" else None)
            problems.append(f"Couldn't find {os.path.basename(entry.get('path') or rel)}; "
                            f"choose it again.")
    meta = {k: v for k, v in data.items() if k not in ("format", "version", "spec", "files")}
    return meta, spec, problems

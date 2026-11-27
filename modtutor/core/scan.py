"""
scan.py - the truck scanner.

Reads the trucks under /def/vehicle/truck/ through a LayeredFS and builds one
TruckProfile per truck token: cabins, chassis, accessories (with a
"paintable: likely" hint), and paint jobs with the cabins they suit.

Rules learned from real mods:
  * Always record unit names, never file names (legacy_drp.sii defines
    legacy_d.peterbilt.389.cabin).
  * An include that isn't in the mod usually comes from the base game; that's
    a note, not an error.
  * Never guess: anything unreadable is reported as a problem.

    from modtutor.core.scan import scan_source
    profiles = scan_source("/path/to/mod.scs", game="ats")
"""
from __future__ import annotations

import datetime
import json
import posixpath
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

from .sources import open_source
from .vfs import LayeredFS

PROFILE_VERSION = 1
TRUCK_ROOT = "/def/vehicle/truck"
GAMES = ("ats", "ets2")

_PAINT_RE = re.compile(r"(^|[_.\-])(pnt|paint)", re.IGNORECASE)


@dataclass
class Item:
    unit: str
    cls: str
    name: Optional[str]          # as written; may be a @@locale@@ key
    name_is_locale: bool
    file: str
    source: str                  # which layer it came from (mod or base game)
    notes: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    display_name: Optional[str] = None   # the name in the player's language, from locale.scs


@dataclass
class Accessory(Item):
    type: str = ""
    paint: str = "unknown"       # "likely" | "check" | "unknown" (name hints); material check comes later


@dataclass
class PaintJob(Item):
    suitable_for: list = field(default_factory=list)


@dataclass
class TruckProfile:
    truck: str
    game: Optional[str]
    profile_version: int = PROFILE_VERSION
    scanned: str = ""
    sources: list = field(default_factory=list)      # manifests of what was scanned
    cabins: list = field(default_factory=list)
    chassis: list = field(default_factory=list)
    accessories: list = field(default_factory=list)
    paint_jobs: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    info: list = field(default_factory=list)          # data.sii info[]: brand, series (often @@keys@@)
    brand_name: Optional[str] = None                  # e.g. "Peterbilt", from the locale
    series_name: Optional[str] = None                 # e.g. "579", from the locale

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def summary(self) -> str:
        likely = sum(1 for a in self.accessories if a.paint == "likely")
        check = sum(1 for a in self.accessories if a.paint == "check")
        lines = [f"{self.truck} ({self.game or 'game not set'}): "
                 + (f"{self.brand_name} {self.series_name}, " if self.brand_name and self.series_name else "")
                 + ""
                 f"{len(self.cabins)} cabins, {len(self.chassis)} chassis, "
                 f"{len(self.accessories)} accessories ({likely} likely paintable, {check} to check), "
                 f"{len(self.paint_jobs)} paint jobs"]
        for c in self.cabins:
            shown = f"{c.display_name!r} ({c.name})" if c.display_name else repr(c.name)
            lines.append(f"  cabin  {c.unit:40} {shown}  [{c.source}]")
        for p in self.paint_jobs:
            lines.append(f"  paint  {p.unit:40} {p.name!r} -> {', '.join(p.suitable_for) or 'any cabin'}")
        for prob in self.problems:
            lines.append(f"  problem: {prob}")
        return "\n".join(lines)


# --------------------------------------------------------------------------

_NAME_PAINT_RE = re.compile(r"(^|[^a-z])paint(ed)?([^a-z]|$)", re.IGNORECASE)
_NAME_CHROME_RE = re.compile(r"(^|[^a-z])chrom", re.IGNORECASE)


def paint_hint(unit: str, name: Optional[str], file: str) -> str:
    """Tier-1 paintability guess from names only (works on locked mods).

    likely  - unit/file says pnt/paint, or the display name says paint/painted
    check   - those paint signals AND "chrome" in the display name disagree
    unknown - no paint signal (beacons, lights, antennas, ...)
    """
    name = name or ""
    first = unit.split(".", 1)[0]
    stem = posixpath.splitext(posixpath.basename(file))[0]
    says_paint = bool(_PAINT_RE.search(first) or _PAINT_RE.search(stem) or _NAME_PAINT_RE.search(name))
    if not says_paint:
        return "unknown"
    if _NAME_CHROME_RE.search(name):
        return "check"
    return "likely"


def find_trucks(fs: LayeredFS) -> list:
    listing = fs.list_dir(TRUCK_ROOT)
    return sorted(listing[0]) if listing else []


def _sii_files(fs: LayeredFS, folder: str) -> list:
    """Every .sii under a folder, recursively (accessories can sit in subfolders like WIP/)."""
    out = []
    for dirpath, _subdirs, files in fs.walk(folder):
        for fn in files:
            if fn.lower().endswith(".sii"):
                out.append(dirpath.rstrip("/") + "/" + fn)
    return sorted(out)


def _split_problems(result) -> tuple:
    notes, problems = [], []
    for p in result.problems:
        if p.message.startswith("include not found"):
            notes.append(f"{p.message} - usually supplied by the base game")
        else:
            problems.append(str(p))
    return notes, problems


def _read_units(fs: LayeredFS, folder: str, classes: tuple, profile: TruckProfile):
    """Yield (unit, result, source, notes, problems) for units of the given classes."""
    for path in _sii_files(fs, folder):
        got = fs.read(path)
        if got is None:
            profile.problems.append(f"{path}: listed but not readable")
            continue
        result = fs.read_sii(path)
        notes, problems = _split_problems(result)
        matched = [u for u in result.units
                   if (u.cls in classes if isinstance(classes, tuple) else classes(u.cls))]
        if not result.units and problems:
            profile.problems.extend(problems)
        for u in matched:
            yield u, result, got[1], notes, problems


def _manifest(fs: LayeredFS) -> list:
    got = fs.read("/manifest.sii")
    if got is None:
        return []
    r = fs.read_sii("/manifest.sii")
    out = []
    for u in r.units:
        if u.cls == "mod_package":
            out.append({
                "display_name": u.get("display_name"),
                "author": u.get("author"),
                "version": u.get("package_version"),
                "category": u.get("category"),
                "source": got[1],
            })
    return out


def _base(u, source, notes, problems) -> dict:
    name = u.get("name")
    return dict(unit=u.name, cls=u.cls, name=name,
                name_is_locale=isinstance(name, str) and "@@" in name,
                file=u.file, source=source, notes=list(notes), problems=list(problems))


def scan_truck(fs: LayeredFS, token: str, game: Optional[str] = None) -> TruckProfile:
    base = f"{TRUCK_ROOT}/{token}"
    prof = TruckProfile(truck=token, game=game,
                        scanned=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
    prof.sources = _manifest(fs)
    data = fs.read_sii(f"{base}/data.sii") if fs.which(f"{base}/data.sii") else None
    if data is not None:
        unit = next((x for x in data.units if x.cls == "accessory_truck_data"), None)
        info = unit.get("info") if unit else None
        if isinstance(info, str):
            info = [info]
        prof.info = [i for i in (info or []) if isinstance(i, str)]
        pair = brand_series(prof.info)
        if pair:
            first, second = pair
            prof.brand_name = None if first.startswith("@@") else first
            prof.series_name = None if second.startswith("@@") else second

    for u, _r, src, notes, probs in _read_units(fs, f"{base}/cabin", ("accessory_cabin_data",), prof):
        prof.cabins.append(Item(**_base(u, src, notes, probs)))
    for u, _r, src, notes, probs in _read_units(fs, f"{base}/chassis", ("accessory_chassis_data",), prof):
        prof.chassis.append(Item(**_base(u, src, notes, probs)))
    for u, _r, src, notes, probs in _read_units(fs, f"{base}/paint_job", ("accessory_paint_job_data",), prof):
        suits = u.get("suitable_for") or []
        prof.paint_jobs.append(PaintJob(**_base(u, src, notes, probs),
                                        suitable_for=[s for s in suits if s]))
    # Any accessory_* class found in the accessory folders counts; SCS has many.
    def is_accessory(cls: str) -> bool:
        return cls.startswith("accessory_") and cls not in (
            "accessory_cabin_data", "accessory_chassis_data", "accessory_paint_job_data")
    for u, _r, src, notes, probs in _read_units(fs, f"{base}/accessory", is_accessory, prof):
        b = _base(u, src, notes, probs)
        prof.accessories.append(Accessory(**b, type=u.name.rsplit(".", 1)[-1],
                                          paint=paint_hint(u.name, b["name"], u.file)))

    for layer in fs.layers:
        for p in getattr(layer, "problems", []):
            prof.problems.append(f"{layer.name}: {p}")
    for lst in (prof.cabins, prof.chassis, prof.accessories, prof.paint_jobs):
        lst.sort(key=lambda i: i.unit)
    return prof


def merge_profiles(stock: TruckProfile, mod: TruckProfile) -> TruckProfile:
    """Layer a mod's truck onto the stock truck: mod items are added, and replace
    stock items with the same unit name (the game behaves the same way)."""
    if stock.truck != mod.truck:
        raise ValueError(f"can't merge {mod.truck} onto {stock.truck}")
    merged = TruckProfile(truck=stock.truck, game=mod.game or stock.game,
                          scanned=mod.scanned, sources=stock.sources + mod.sources,
                          problems=stock.problems + mod.problems)
    for key in ("cabins", "chassis", "accessories", "paint_jobs"):
        by_unit = {i.unit: i for i in getattr(stock, key)}
        by_unit.update({i.unit: i for i in getattr(mod, key)})
        setattr(merged, key, sorted(by_unit.values(), key=lambda i: i.unit))
    return merged


def brand_series(info: list):
    """The truck's own (brand, series) from data.sii's info[] lines.

    info[] can hold more than one group, separated by empty lines: a truck that
    @includes another's definition gets that truck's pair first and its own
    after (the Iveco Hi-Way lists the Stralis, then itself). So the last group
    that names a series wins; a group with a plain-text series ("NGD") counts
    when no group has a @@series_...@@ key.
    """
    groups, current = [], []
    for item in info:
        if item == "":
            if current:
                groups.append(current)
            current = []
        else:
            current.append(item)
    if current:
        groups.append(current)
    keyed = [g for g in groups if len(g) >= 2 and g[1].startswith("@@series_")]
    usable = keyed or [g for g in groups if len(g) >= 2]
    return (usable[-1][0], usable[-1][1]) if usable else None


def apply_locale(profile: "TruckProfile", locale) -> None:
    """Fill display_name on every item whose name is a @@locale@@ key the locale knows,
    and the truck's brand and series names from data.sii's info[] lines."""
    pair = brand_series(profile.info)
    if pair:
        profile.brand_name = locale.name(pair[0]) or profile.brand_name
        profile.series_name = locale.name(pair[1]) or profile.series_name
    for group in (profile.cabins, profile.chassis, profile.accessories, profile.paint_jobs):
        for item in group:
            item.display_name = locale.name(item.name) or item.display_name


def scan_source(path: str, game: Optional[str] = None, name: Optional[str] = None,
                under: tuple = (), locale=None) -> list:
    """Profile every truck in one mod or game archive (folder, ZIP or HashFS).

    `under` lists base-game archives (such as def.scs) laid underneath, so files the
    trucks @include from the base game resolve. Only trucks found in `path` itself
    are profiled. This is base-game support, never a mod load order.
    """
    if game is not None and game not in GAMES:
        raise ValueError(f"game must be one of {GAMES}")
    top = open_source(path, name)
    lower = [open_source(u) for u in under]
    trucks = find_trucks(LayeredFS([top]))
    fs = LayeredFS(lower + [top])
    try:
        profiles = [scan_truck(fs, t, game) for t in trucks]
    finally:
        fs.close()
    if locale is not None:
        for prof in profiles:
            apply_locale(prof, locale)
    return profiles

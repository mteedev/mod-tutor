#!/usr/bin/env python3
"""
probe_archive.py - read-only look inside a mod or game archive.

    python3 tools/probe_archive.py ARCHIVE_OR_FOLDER [PATH_INSIDE ...]

Shows what kind of archive it is, which folders are listed, which truck
tokens and cabin files are visible, and any problems. Never modifies the
file and never bypasses a lock.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from modtutor.core.sources import LockedArchive, UnsupportedSource, open_source  # noqa: E402
from modtutor.core.vfs import LayeredFS  # noqa: E402


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    target = argv[1]
    if os.path.isfile(target):
        print(f"File: {os.path.basename(target)} ({os.path.getsize(target) / 1e6:.1f} MB)")
        with open(target, "rb") as fh:
            print(f"First bytes: {fh.read(8)!r}")
    try:
        src = open_source(target)
    except (LockedArchive, UnsupportedSource) as exc:
        print(f"Stopped: {type(exc).__name__}: {exc}")
        return 2
    print(f"Opened as: {type(src).__name__}" + (f" v{src.version}" if hasattr(src, "version") else ""))
    fs = LayeredFS([src])

    for p in ["/", "/def", "/def/vehicle", "/def/vehicle/truck"]:
        print(f"List {p}: {fs.list_dir(p)}")
    trucks = fs.list_dir("/def/vehicle/truck")
    for token in (trucks[0] if trucks else []):
        cab = f"/def/vehicle/truck/{token}/cabin"
        listing = fs.list_dir(cab)
        print(f"\nTruck {token}: cabin folder -> {listing}")
        for fn in (listing[1] if listing else []):
            r = fs.read_sii(f"{cab}/{fn}")
            if r is None:
                print(f"  {fn}: not readable")
                continue
            for u in r.units:
                print(f"  {fn}: {u.cls} : {u.name} -> name {u.get('name')!r}")
            for prob in r.problems:
                print(f"  {fn}: problem: {prob.message}")
    for p in argv[2:]:
        got = fs.read(p)
        print(f"\nRead {p}: " + ("not available" if got is None else f"{len(got[0])} bytes, starts {got[0][:8]!r}"))
    for prob in getattr(src, "problems", []):
        print(f"Archive problem: {prob}")
    fs.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

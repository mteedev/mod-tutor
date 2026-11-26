"""
vfs.py - the layered file tree.

Stacks sources so the scanner sees what the game sees. Layers are given lowest
priority first (e.g. base game, then a mod). Reading a file checks from the top
down; the first layer that has it wins and is reported as the file's source.
Listing a folder merges every layer.

After the course correction there are two everyday shapes:
    LayeredFS([mod])            - "Add truck mod": one mod on its own
    LayeredFS([base, dlc, ...]) - generating SCS Standard profiles
"""
from __future__ import annotations

from typing import Optional

from .sii import SiiResult, read_sii
from .sources import Source, norm


class LayeredFS:
    def __init__(self, layers: list):
        self.layers = list(layers)          # lowest priority first

    def read(self, path: str) -> Optional[tuple]:
        """Return (bytes, source_name) from the highest layer that has the file."""
        p = norm(path)
        for layer in reversed(self.layers):
            data = layer.read(p)
            if data is not None:
                return data, layer.name
        return None

    def which(self, path: str) -> list:
        """Names of every layer that has this file, highest first (shows overrides)."""
        p = norm(path)
        return [l.name for l in reversed(self.layers) if l.read(p) is not None]

    def list_dir(self, path: str) -> Optional[tuple]:
        """Merged (subdirs, files) across layers, or None if no layer lists it."""
        p = norm(path)
        subdirs, files, found = set(), set(), False
        for layer in self.layers:
            res = layer.list_dir(p)
            if res is None:
                continue
            found = True
            subdirs.update(res[0])
            files.update(res[1])
        if not found:
            return None
        return sorted(subdirs), sorted(files)

    def walk(self, path: str = "/"):
        """Like os.walk over the merged tree: yields (dirpath, subdirs, files)."""
        p = norm(path)
        res = self.list_dir(p)
        if res is None:
            return
        subdirs, files = res
        yield p, subdirs, files
        for sd in subdirs:
            yield from self.walk(p.rstrip("/") + "/" + sd)

    def read_sii(self, path: str) -> Optional[SiiResult]:
        """Read a .sii through the tree, resolving @include across layers.
        Every value is tagged with the layer that served its file."""
        got = self.read(path)
        if got is None:
            return None
        data, source = got
        result = read_sii(data, norm(path), resolve=self.read)
        sources = {norm(path): source}
        sources.update({p: s for p, ok, s in result.includes if ok})
        for unit in result.units:
            for v in unit.attrs.values():
                for item in (v if isinstance(v, list) else [v]):
                    if item is not None:
                        item.source = sources.get(item.file, "")
        return result

    def close(self) -> None:
        for layer in self.layers:
            layer.close()

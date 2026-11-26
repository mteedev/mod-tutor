"""
Sources: one readable container of game or mod files.

Every source answers the same three questions, using absolute archive paths
like "/def/vehicle/truck":

    read(path)      -> bytes, or None if the file isn't there
    list_dir(path)  -> (subdirs, files), or None if the folder isn't listed
    exists(path)    -> bool

All sources are read-only. A folder a locked archive doesn't list comes back
as None ("not available"); nothing is ever guessed.
"""
from __future__ import annotations

import os
import posixpath
import zipfile
from typing import Optional


def norm(path: str) -> str:
    """Normalize to an absolute archive path: '/def/vehicle', '/' for the root."""
    p = posixpath.normpath("/" + path.replace("\\", "/").lstrip("/"))
    return "/" if p in ("/", "//", ".") else p


class Source:
    kind = "source"

    def __init__(self, name: str):
        self.name = name

    def read(self, path: str) -> Optional[bytes]:
        raise NotImplementedError

    def list_dir(self, path: str) -> Optional[tuple]:
        raise NotImplementedError

    def exists(self, path: str) -> bool:
        return self.read(path) is not None or self.list_dir(path) is not None

    def close(self) -> None:
        pass

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"


class FolderSource(Source):
    """An unpacked mod or extracted game folder on disk."""
    kind = "folder"

    def __init__(self, root: str, name: Optional[str] = None):
        super().__init__(name or os.path.basename(os.path.normpath(root)))
        self.root = os.path.abspath(root)

    def _real(self, path: str) -> str:
        rel = norm(path).lstrip("/")
        real = os.path.normpath(os.path.join(self.root, *rel.split("/"))) if rel else self.root
        # Never step outside the root (e.g. through "..")
        if os.path.commonpath([real, self.root]) != self.root:
            raise ValueError(f"path escapes source root: {path}")
        return real

    def read(self, path: str) -> Optional[bytes]:
        real = self._real(path)
        if not os.path.isfile(real):
            return None
        with open(real, "rb") as fh:
            return fh.read()

    def list_dir(self, path: str) -> Optional[tuple]:
        real = self._real(path)
        if not os.path.isdir(real):
            return None
        subdirs, files = [], []
        for entry in sorted(os.listdir(real)):
            (subdirs if os.path.isdir(os.path.join(real, entry)) else files).append(entry)
        return subdirs, files


class ZipSource(Source):
    """A ZIP-style .scs mod or a .zip download. Only the index is read up front."""
    kind = "zip"

    def __init__(self, path: str, name: Optional[str] = None):
        super().__init__(name or os.path.basename(path))
        self.zf = zipfile.ZipFile(path, "r")
        self.files = {}           # normalized path -> ZipInfo
        self.dirs = {"/": set()}  # normalized dir -> set of child names (dirs end with '/')
        for info in self.zf.infolist():
            p = norm(info.filename)
            if p == "/":
                continue
            if info.is_dir():
                self._add_dir(p)
            else:
                self.files[p] = info
                self._add_dir(posixpath.dirname(p))
                self.dirs.setdefault(posixpath.dirname(p), set()).add(posixpath.basename(p))

    def _add_dir(self, d: str) -> None:
        while d not in ("/", ""):
            parent = posixpath.dirname(d)
            self.dirs.setdefault(d, set())
            self.dirs.setdefault(parent, set()).add(posixpath.basename(d) + "/")
            d = parent

    def read(self, path: str) -> Optional[bytes]:
        info = self.files.get(norm(path))
        return self.zf.read(info) if info else None

    def list_dir(self, path: str) -> Optional[tuple]:
        children = self.dirs.get(norm(path))
        if children is None:
            return None
        subdirs = sorted(c[:-1] for c in children if c.endswith("/"))
        files = sorted(c for c in children if not c.endswith("/"))
        return subdirs, files

    def close(self) -> None:
        self.zf.close()


class UnsupportedSource(Exception):
    pass


class LockedArchive(Exception):
    """Opening would require bypassing a lock; Mod Tutor stops here by design."""


class HashFsSource(Source):
    """A HashFS .scs archive, version 1 (older mods) or 2 (base game, DLC).

    Texture entries are skipped by the v2 reader, which is fine: the scanner
    only needs definition files. Entries that are locked (encrypted, don't
    decompress) read as None and are recorded in self.problems.
    """
    kind = "hashfs"

    def __init__(self, path: str, version: int, name: Optional[str] = None):
        super().__init__(name or os.path.basename(path))
        self.version = version
        self.problems = []
        if version == 1:
            from .hashfs1 import HashFsLocked, HashFsV1
            try:
                self.hfs = HashFsV1(path)
            except HashFsLocked as exc:
                raise LockedArchive(f"{self.name}: {exc}") from None
            except ValueError as exc:
                raise UnsupportedSource(f"{self.name}: {exc}") from None
            if self.hfs.bad_entries:
                self.problems.append(f"{self.hfs.bad_entries} entries point outside the file")
            if self.hfs.encrypted_entries:
                self.problems.append(f"{self.hfs.encrypted_entries} entries are marked encrypted")
            self._locked_exc = HashFsLocked
        else:
            from .hashfs2 import HashFsV2
            self.hfs = HashFsV2(path)
            self._locked_exc = None

    def _guard(self, what: str, fn, path: str):
        """Turn unreadable-data errors into a recorded problem; real bugs still raise."""
        import struct
        import zlib
        expected = (zlib.error, struct.error, UnicodeDecodeError, EOFError)
        if self._locked_exc is not None:
            expected = expected + (self._locked_exc,)
        try:
            return fn(path)
        except expected as exc:
            self.problems.append(f"{what} {path}: not readable ({exc})")
            return None

    def read(self, path: str) -> Optional[bytes]:
        return self._guard("read", self.hfs.read_file, norm(path))

    def list_dir(self, path: str) -> Optional[tuple]:
        res = self._guard("list", self.hfs.list_dir, norm(path))
        if res is None:
            return None
        subdirs, files = res
        return sorted(subdirs), sorted(files)

    def close(self) -> None:
        self.hfs.f.close()


def open_source(path: str, name: Optional[str] = None) -> Source:
    """Open a folder, ZIP-style .scs/.zip, or HashFS v2 .scs by looking at it."""
    if os.path.isdir(path):
        return FolderSource(path, name)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    with open(path, "rb") as fh:
        magic = fh.read(6)
    if magic[:4] == b"PK\x03\x04" or magic[:4] == b"PK\x05\x06":
        return ZipSource(path, name)
    if magic[:4] == b"SCS#":
        version = int.from_bytes(magic[4:6], "little")
        if version in (1, 2):
            return HashFsSource(path, version, name)
        raise UnsupportedSource(f"{path}: HashFS version {version} is not supported yet")
    raise UnsupportedSource(f"{path}: not a folder, ZIP or HashFS archive")

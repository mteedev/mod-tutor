"""
hashfs1 - Reader for SCS HashFS version 1 (.scs) archives, including locked mods.

Part of Mod Tutor (GPL-2.0). Clean-room implementation written from
docs/clean-room/hashfs-spec.md (v1.0, 2026-11-26) without reference to any
other HashFS reader's source code.
"""

from __future__ import annotations

import os
import struct
import zlib
from typing import NamedTuple, Optional

try:
    from .cityhash import cityhash64
except ImportError:  # loaded as a top-level module rather than from the package
    from cityhash import cityhash64  # type: ignore[no-redef]

__all__ = [
    "MAGIC",
    "ENTRY_SIZE",
    "FLAG_DIRECTORY",
    "FLAG_COMPRESSED",
    "FLAG_VERIFY",
    "FLAG_ENCRYPTED",
    "HashFsLocked",
    "hash_path_v1",
    "HashFsV1",
]

MAGIC = b"SCS#"
ENTRY_SIZE = 32

FLAG_DIRECTORY = 1
FLAG_COMPRESSED = 2
FLAG_VERIFY = 4
FLAG_ENCRYPTED = 8

_VERSION = 1
_HASH_METHOD = b"CITY"

# magic, version, salt, hash method, entry count, entry-table offset
_HEADER = struct.Struct("<4sHH4sII")
# hash, data offset, flags, crc32, uncompressed size, stored size
_ENTRY = struct.Struct("<QQIIII")

assert _HEADER.size == 20
assert _ENTRY.size == ENTRY_SIZE


class HashFsLocked(Exception):
    """The content can only be read by working around the archive's lock.

    Mod Tutor reads only what an archive openly exposes, so it stops here.
    """


def _hash_text(path: str) -> str:
    """Turn a Mod Tutor path into the text that gets hashed (salt not added)."""
    while "//" in path:
        path = path.replace("//", "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    if path.startswith("/"):
        path = path[1:]
    return path


def hash_path_v1(path: str, salt: int) -> int:
    """Return the HashFS lookup hash for `path` in an archive with `salt`."""
    text = _hash_text(path)
    if salt:
        text = str(salt) + text
    return cityhash64(text.encode("utf-8"))


class _Entry(NamedTuple):
    hash: int
    offset: int
    flags: int
    crc32: int
    size: int
    stored_size: int

    @property
    def is_dir(self) -> bool:
        return bool(self.flags & FLAG_DIRECTORY)

    @property
    def is_compressed(self) -> bool:
        return bool(self.flags & FLAG_COMPRESSED)

    @property
    def is_encrypted(self) -> bool:
        return bool(self.flags & FLAG_ENCRYPTED)

    @property
    def bytes_on_disk(self) -> int:
        return self.stored_size if self.is_compressed else self.size


class HashFsV1:
    """An open HashFS v1 archive. Reads the header and entry table on creation."""

    def __init__(self, filepath: str):
        self.f = open(filepath, "rb")
        try:
            self._load()
        except BaseException:
            self.f.close()
            raise

    # -- loading -----------------------------------------------------------

    def _load(self) -> None:
        raw = self.f.read(_HEADER.size)
        if raw[:2] == b"PK":
            raise ValueError("this is a ZIP archive, not a HashFS archive")
        if len(raw) < _HEADER.size:
            raise ValueError("file is too short to be a HashFS archive")

        magic, version, salt, method, count, table_offset = _HEADER.unpack(raw)
        if magic != MAGIC:
            raise ValueError("not a HashFS archive (missing SCS# signature)")
        if version != _VERSION:
            raise ValueError(f"HashFS version {version} is not version 1")
        if method != _HASH_METHOD:
            name = method.decode("ascii", "replace")
            raise ValueError(f"unsupported hash method {name!r} (expected CITY)")

        self.salt: int = salt
        self.hash_method: str = method.decode("ascii")
        self.num_entries: int = count
        self.start_offset: int = table_offset
        self.bad_entries: int = 0
        self.encrypted_entries: int = 0

        file_size = os.fstat(self.f.fileno()).st_size
        table_end = table_offset + count * ENTRY_SIZE
        if table_offset < _HEADER.size or table_end > file_size:
            raise HashFsLocked(
                "the entry table position in the header doesn't fit inside the "
                "file; Mod Tutor won't search for it elsewhere"
            )

        self.f.seek(table_offset)
        table = self.f.read(count * ENTRY_SIZE)

        # First entry for each hash. For folders, every part with that hash.
        self._entries: dict[int, _Entry] = {}
        self._dir_parts: dict[int, list[_Entry]] = {}

        for fields in _ENTRY.iter_unpack(table):
            entry = _Entry(*fields)
            if entry.offset + entry.bytes_on_disk > file_size:
                self.bad_entries += 1
                continue
            if entry.is_encrypted:
                self.encrypted_entries += 1

            first = self._entries.get(entry.hash)
            if first is None:
                self._entries[entry.hash] = entry
                if entry.is_dir:
                    self._dir_parts[entry.hash] = [entry]
            elif first.is_dir and entry.is_dir:
                self._dir_parts[entry.hash].append(entry)
            # Otherwise a duplicate file, or a type clash: the first entry wins.

    # -- reading -----------------------------------------------------------

    def _read_entry(self, entry: _Entry) -> bytes:
        if entry.is_encrypted:
            raise HashFsLocked("entry is marked encrypted")
        self.f.seek(entry.offset)
        data = self.f.read(entry.bytes_on_disk)
        if entry.is_compressed:
            try:
                data = zlib.decompress(data)
            except zlib.error as exc:
                raise HashFsLocked(
                    "entry data won't decompress; Mod Tutor doesn't attempt repair"
                ) from exc
        return data

    def read_file(self, path: str) -> Optional[bytes]:
        """Return the file's bytes, or None if there's no such file."""
        entry = self._entries.get(hash_path_v1(path, self.salt))
        if entry is None or entry.is_dir:
            return None
        return self._read_entry(entry)

    def list_dir(self, path: str) -> Optional[tuple[list[str], list[str]]]:
        """Return (subfolder names, file names), or None if the folder isn't listed."""
        parts = self._dir_parts.get(hash_path_v1(path, self.salt))
        if parts is None:
            return None

        folders: list[str] = []
        files: list[str] = []
        seen_folders: set[str] = set()
        seen_files: set[str] = set()

        for part in parts:
            text = self._read_entry(part).decode("utf-8")
            # Only \n, \r\n and \r end a line (str.splitlines would also split
            # on form feeds and Unicode separators, which could be in names).
            for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
                if not line:
                    continue
                if line.startswith("*"):
                    name = line[1:]
                    if name and name not in seen_folders:
                        seen_folders.add(name)
                        folders.append(name)
                elif line not in seen_files:
                    seen_files.add(line)
                    files.append(line)
        return folders, files

    # -- lifetime ----------------------------------------------------------

    def close(self) -> None:
        self.f.close()

    def __enter__(self) -> "HashFsV1":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

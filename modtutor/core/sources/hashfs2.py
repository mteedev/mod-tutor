"""
hashfs2 - Reader for SCS HashFS version 2 (.scs) archives (base game, DLC, newer mods).

Part of Mod Tutor (GPL-2.0). Clean-room implementation written from
docs/clean-room/hashfs-spec.md (v1.0, 2026-11-26) without reference to any
other HashFS reader's source code.
"""

from __future__ import annotations

import struct
import zlib
from typing import Iterator, NamedTuple, Optional

try:
    from .cityhash import cityhash64
except ImportError:  # loaded as a top-level module rather than from the package
    from cityhash import cityhash64  # type: ignore[no-redef]

__all__ = ["cityhash64", "hash_path", "HashFsV2"]

_MAGIC = b"SCS#"
_VERSION = 2
_HASH_METHOD = b"CITY"

# magic, version, salt, hash method, entry count, entry-table stored length,
# metadata word count, metadata-table stored length, entry-table offset,
# metadata-table offset, security descriptor offset, platform
_HEADER = struct.Struct("<4sHH4sIIIIQQIB")
# hash, metadata index (words), metadata word count, flags
_ENTRY = struct.Struct("<QIHH")
_WORD = struct.Struct("<I")
# stored size + compression, uncompressed size + unused nibble, unused, offset / 16
_PAYLOAD = struct.Struct("<IIII")

assert _HEADER.size == 49
assert _ENTRY.size == 16
assert _PAYLOAD.size == 16

_CHUNK_FILE = 128
_CHUNK_FOLDER = 129

_SIZE_MASK = 0x0FFFFFFF  # 28-bit sizes
_COMPRESSION_NONE = 0
_COMPRESSION_ZLIB = 1


def _clean_path(path: str) -> str:
    """Fold '//' and drop a trailing '/' (except on the root)."""
    while "//" in path:
        path = path.replace("//", "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path


def _absolute(path: str) -> str:
    """Return the cleaned path with a leading '/', as Mod Tutor writes it."""
    path = _clean_path(path)
    return path if path.startswith("/") else "/" + path


def hash_path(path: str, salt: int = 0) -> int:
    """Return the HashFS lookup hash for `path` in an archive with `salt`."""
    text = _clean_path(path)
    if text.startswith("/"):
        text = text[1:]
    if salt:
        text = str(salt) + text
    return cityhash64(text.encode("utf-8"))


class _Location(NamedTuple):
    is_folder: bool
    stored_size: int
    size: int
    compression: int
    offset: int


class HashFsV2:
    """An open HashFS v2 archive. Reads the header and both tables on creation."""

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

        (
            magic,
            version,
            salt,
            method,
            count,
            entries_stored_len,
            _metadata_words,
            metadata_stored_len,
            entries_offset,
            metadata_offset,
            _security_offset,
            _platform,
        ) = _HEADER.unpack(raw)

        if magic != _MAGIC:
            raise ValueError("not a HashFS archive (missing SCS# signature)")
        if version != _VERSION:
            raise ValueError(f"HashFS version {version} is not version 2")
        if method != _HASH_METHOD:
            name = method.decode("ascii", "replace")
            raise ValueError(f"unsupported hash method {name!r} (expected CITY)")

        self.salt: int = salt
        self.hash_method: str = method.decode("ascii")
        self.num_entries: int = count

        self.f.seek(entries_offset)
        entry_table = zlib.decompress(self.f.read(entries_stored_len))
        if len(entry_table) < count * _ENTRY.size:
            raise ValueError("entry table shorter than header says")

        self.f.seek(metadata_offset)
        self._metadata = zlib.decompress(self.f.read(metadata_stored_len))

        # hash -> (metadata index, metadata word count). The chunk words are
        # decoded only when an entry is used, so one bad entry affects only
        # the read that touches it. The first entry with a given hash wins.
        self._entries: dict[int, tuple[int, int]] = {}
        for i in range(count):
            path_hash, meta_index, meta_count, _flags = _ENTRY.unpack_from(
                entry_table, i * _ENTRY.size
            )
            self._entries.setdefault(path_hash, (meta_index, meta_count))

    def _locate(self, path: str) -> Optional[_Location]:
        """Find a plain file or folder; None for anything else (or nothing)."""
        found = self._entries.get(hash_path(path, self.salt))
        if found is None:
            return None
        meta_index, meta_count = found
        if meta_count == 0:
            return None

        (word,) = _WORD.unpack_from(self._metadata, meta_index * 4)
        chunk_type = word >> 24
        if chunk_type not in (_CHUNK_FILE, _CHUNK_FOLDER):
            return None  # texture-related; Mod Tutor doesn't read these
        payload_pos = (word & 0xFFFFFF) * 4

        a, b, _unused, offset_units = _PAYLOAD.unpack_from(self._metadata, payload_pos)
        return _Location(
            is_folder=chunk_type == _CHUNK_FOLDER,
            stored_size=a & _SIZE_MASK,
            size=b & _SIZE_MASK,
            compression=a >> 28,
            offset=offset_units * 16,
        )

    # -- reading -----------------------------------------------------------

    def _read(self, loc: _Location) -> bytes:
        self.f.seek(loc.offset)
        if loc.compression == _COMPRESSION_ZLIB:
            return zlib.decompress(self.f.read(loc.stored_size))
        if loc.compression == _COMPRESSION_NONE:
            return self.f.read(loc.size)
        # Never observed. Raised as zlib.error so Mod Tutor treats it like any
        # other unreadable entry.
        raise zlib.error(f"unsupported compression type {loc.compression}")

    def read_file(self, path: str) -> Optional[bytes]:
        """Return the file's bytes, or None if there's no such plain file."""
        loc = self._locate(path)
        if loc is None or loc.is_folder:
            return None
        return self._read(loc)

    def list_dir(self, path: str) -> Optional[tuple[list[str], list[str]]]:
        """Return (subfolder names, file names), or None if the folder isn't listed."""
        loc = self._locate(path)
        if loc is None or not loc.is_folder:
            return None
        data = self._read(loc)

        (count,) = _WORD.unpack_from(data, 0)
        lengths = data[4 : 4 + count]
        if len(lengths) < count:
            raise struct.error("folder listing is truncated")

        folders: list[str] = []
        files: list[str] = []
        pos = 4 + count
        for length in lengths:
            raw = data[pos : pos + length]
            if len(raw) < length:
                raise struct.error("folder listing is truncated")
            pos += length
            name = raw.decode("utf-8")
            if name.startswith("/"):
                folders.append(name[1:])
            else:
                files.append(name)
        return folders, files

    def walk(self, path: str = "/") -> Iterator[tuple[str, list[str], list[str]]]:
        """Yield (folder_path, subfolders, files) for `path` and every folder below it.

        Top-down, like os.walk. Folder paths are absolute ("/def/vehicle").
        Subfolders that have no listing of their own are not descended into.
        """
        pending = [_absolute(path)]
        visited: set[int] = set()
        while pending:
            folder = pending.pop()
            key = hash_path(folder, self.salt)
            if key in visited:
                continue
            visited.add(key)

            listing = self.list_dir(folder)
            if listing is None:
                continue
            subfolders, files = listing
            yield folder, subfolders, files

            base = "" if folder == "/" else folder
            # Reversed so folders come out in listing order.
            pending.extend(f"{base}/{name}" for name in reversed(subfolders))

    # -- lifetime ----------------------------------------------------------

    def close(self) -> None:
        self.f.close()

    def __enter__(self) -> "HashFsV2":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

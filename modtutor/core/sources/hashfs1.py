"""
hashfs1.py - reader for SCS HashFS version 1 (.scs) archives.

Ported from sk-zk's TruckLib.HashFs (HashFsV1Reader, EntryV1, Header),
GPL-2.0. Mod Tutor is distributed under GPL-2.0; see LICENSE and NOTICE.

Read-only, and deliberately limited by Mod Tutor's locked-mod rule:
  * the header is used exactly as written (salt and entry-table offset);
    there is no option to look for the entry table elsewhere or to try a
    different salt;
  * entries flagged as encrypted are never read;
  * anything that doesn't parse or decompress is reported, not repaired.
"""
from __future__ import annotations

import struct
import zlib

from .hashfs2 import cityhash64

MAGIC = b"SCS#"
ENTRY_SIZE = 32

FLAG_DIRECTORY = 1 << 0
FLAG_COMPRESSED = 1 << 1
FLAG_VERIFY = 1 << 2
FLAG_ENCRYPTED = 1 << 3


class HashFsLocked(Exception):
    """The archive (or one entry) can't be read without bypassing its lock."""


def hash_path_v1(path: str, salt: int) -> int:
    """CityHash64 of the path without its leading slash; a non-zero salt is
    written as decimal text in front of the path first."""
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    if path.startswith("/"):
        path = path[1:]
    if salt:
        path = str(salt) + path
    return cityhash64(path.encode("utf-8"))


class Entry:
    __slots__ = ("hash", "offset", "flags", "crc", "size", "compressed_size")

    def __init__(self, ehash, offset, flags, crc, size, csize):
        self.hash, self.offset, self.flags = ehash, offset, flags
        self.crc, self.size, self.compressed_size = crc, size, csize

    @property
    def is_directory(self) -> bool:
        return bool(self.flags & FLAG_DIRECTORY)

    @property
    def is_compressed(self) -> bool:
        return bool(self.flags & FLAG_COMPRESSED)

    @property
    def is_encrypted(self) -> bool:
        return bool(self.flags & FLAG_ENCRYPTED)


class HashFsV1:
    def __init__(self, filepath: str):
        self.f = open(filepath, "rb")
        try:
            self._read_header()
            self._read_entry_table()
        except Exception:
            self.f.close()
            raise

    # -- header and table ---------------------------------------------------
    def _read_header(self) -> None:
        head = self.f.read(20)
        if len(head) < 20 or head[:4] != MAGIC:
            raise ValueError("not an SCS HashFS archive")
        version, self.salt = struct.unpack_from("<HH", head, 4)
        if version != 1:
            raise ValueError(f"expected HashFS v1, got v{version}")
        self.hash_method = head[8:12].decode("ascii", errors="replace")
        self.num_entries, self.start_offset = struct.unpack_from("<II", head, 12)
        if self.hash_method != "CITY":
            raise ValueError(f"unknown hash method {self.hash_method!r}")

    def _read_entry_table(self) -> None:
        self.f.seek(0, 2)
        file_size = self.f.tell()
        table_end = self.start_offset + self.num_entries * ENTRY_SIZE
        if self.start_offset < 20 or table_end > file_size:
            raise HashFsLocked(
                "the header's entry table position doesn't fit inside the file "
                f"(offset {self.start_offset}, {self.num_entries} entries, file {file_size} bytes); "
                "Mod Tutor won't search for it elsewhere")
        self.f.seek(self.start_offset)
        raw = self.f.read(self.num_entries * ENTRY_SIZE)
        self.entries = {}          # hash -> Entry (first one wins)
        self.extra_listings = {}   # hash -> [Entry] for folders split across entries
        self.bad_entries = 0       # entries pointing outside the file (reported, not fixed)
        self.encrypted_entries = 0
        for i in range(self.num_entries):
            e = Entry(*struct.unpack_from("<QQIIII", raw, i * ENTRY_SIZE))
            if e.offset + (e.compressed_size if e.is_compressed else e.size) > file_size:
                self.bad_entries += 1
                continue
            if e.is_encrypted:
                self.encrypted_entries += 1
            first = self.entries.get(e.hash)
            if first is None:
                self.entries[e.hash] = e
            elif first.is_directory and e.is_directory:
                self.extra_listings.setdefault(e.hash, []).append(e)

    # -- reading -------------------------------------------------------------
    def _content(self, e: Entry) -> bytes:
        if e.is_encrypted:
            raise HashFsLocked("entry is marked encrypted")
        self.f.seek(e.offset)
        if e.is_compressed:
            data = self.f.read(e.compressed_size)
            try:
                return zlib.decompress(data)
            except zlib.error as exc:
                raise HashFsLocked(f"entry doesn't decompress ({exc})") from None
        return self.f.read(e.size)

    def get_entry(self, path: str):
        return self.entries.get(hash_path_v1(path, self.salt))

    def read_file(self, path: str):
        """File bytes, or None if there's no such file. Raises HashFsLocked."""
        e = self.get_entry(path)
        if e is None or e.is_directory:
            return None
        return self._content(e)

    def list_dir(self, path: str):
        """(subdirs, files), or None if the folder isn't listed. Raises HashFsLocked."""
        e = self.get_entry(path)
        if e is None or not e.is_directory:
            return None
        subdirs, files = [], []
        for part in [e] + self.extra_listings.get(e.hash, []):
            text = self._content(part).decode("utf-8", errors="replace")
            for line in text.replace("\r", "\n").split("\n"):
                if not line:
                    continue
                if line.startswith("*"):
                    subdirs.append(line[1:])
                else:
                    files.append(line)
        return subdirs, files

    def close(self) -> None:
        self.f.close()

"""Tests for the HashFS v1 reader, using small v1 archives built here from the
synthetic fixtures. No real game or mod archives are involved."""
import os
import posixpath
import struct
import zlib

import pytest

from modtutor.core.sources import FolderSource, HashFsSource, LockedArchive, open_source
from modtutor.core.sources.hashfs1 import (FLAG_COMPRESSED, FLAG_DIRECTORY,
                                           FLAG_ENCRYPTED, hash_path_v1)
from modtutor.core.vfs import LayeredFS

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
SALT = 0xE4BA          # non-zero, like the locked 389's header


def collect(folder):
    files = {}
    for root, _d, names in os.walk(folder):
        for n in names:
            full = os.path.join(root, n)
            files["/" + os.path.relpath(full, folder).replace(os.sep, "/")] = open(full, "rb").read()
    return files


def build_v1(dest, files, salt=SALT, header_salt=None, encrypted=(), split_root=False,
             bad_table_offset=False, compress=True):
    """Write a HashFS v1 archive following the format spec in the notebook."""
    dirs = {"/": set()}
    for p in files:
        d = posixpath.dirname(p)
        child = posixpath.basename(p)
        while True:
            dirs.setdefault(d, set()).add(child)
            if d == "/":
                break
            child, d = "*" + posixpath.basename(d), posixpath.dirname(d)
    blobs = []                       # (path, data, flags)
    for d, kids in dirs.items():
        listing = sorted(kids)
        if split_root and d == "/" and len(listing) > 1:
            half = len(listing) // 2
            blobs.append((d, "\n".join(listing[:half]).encode(), FLAG_DIRECTORY))
            blobs.append((d, "\n".join(listing[half:]).encode(), FLAG_DIRECTORY))
        else:
            blobs.append((d, "\n".join(listing).encode(), FLAG_DIRECTORY))
    for p, data in files.items():
        blobs.append((p, data, FLAG_ENCRYPTED if p in encrypted else 0))

    body, entries, pos = b"", [], 20
    for path, data, flags in blobs:
        stored = zlib.compress(data) if compress else data
        if compress:
            flags |= FLAG_COMPRESSED
        entries.append(struct.pack("<QQIIII", hash_path_v1(path, salt), pos, flags,
                                   zlib.crc32(data), len(data), len(stored)))
        body += stored
        pos += len(stored)
    table_offset = 999_999_999 if bad_table_offset else pos
    hs = salt if header_salt is None else header_salt
    header = b"SCS#" + struct.pack("<HH", 1, hs) + b"CITY" + struct.pack("<II", len(entries), table_offset)
    with open(dest, "wb") as fh:
        fh.write(header + body + b"".join(entries))
    return dest


@pytest.fixture
def mod_files():
    return collect(MOD)


def test_v1_opens_and_matches_folder(tmp_path, mod_files):
    arc = build_v1(tmp_path / "mod_v1.scs", mod_files)
    src = open_source(str(arc), "v1")
    assert isinstance(src, HashFsSource) and src.version == 1
    folder = LayeredFS([FolderSource(MOD, "m")])
    packed = LayeredFS([src])
    assert list(folder.walk("/")) == list(packed.walk("/"))
    for p, data in mod_files.items():
        assert packed.read(p) == (data, "v1")
    cab = packed.read_sii("/def/vehicle/truck/example.hauler/cabin/tall.sii") \
                .unit("tall.example.hauler.cabin")
    assert cab.get("name") == "Tall Sleeper"
    assert not src.problems
    packed.close()


def test_uncompressed_entries(tmp_path, mod_files):
    src = open_source(str(build_v1(tmp_path / "plain.scs", mod_files, compress=False)))
    assert src.read("/manifest.sii") == mod_files["/manifest.sii"]


def test_folder_listing_split_across_entries_is_combined(tmp_path, mod_files):
    src = open_source(str(build_v1(tmp_path / "split.scs", mod_files, split_root=True)))
    assert src.list_dir("/") == (["def"], ["manifest.sii"])


def test_encrypted_entry_is_not_read(tmp_path, mod_files):
    target = "/def/vehicle/truck/example.hauler/cabin/tall.sii"
    src = open_source(str(build_v1(tmp_path / "enc.scs", mod_files, encrypted={target})))
    assert src.read(target) is None
    assert any("encrypted" in p for p in src.problems)
    assert src.read("/manifest.sii") is not None          # the rest stays readable


def test_bad_table_offset_is_locked_not_searched(tmp_path, mod_files):
    arc = build_v1(tmp_path / "moved.scs", mod_files, bad_table_offset=True)
    with pytest.raises(LockedArchive, match="won't search"):
        open_source(str(arc))


def test_wrong_header_salt_is_not_second_guessed(tmp_path, mod_files):
    # Paths hashed with one salt, header claims another: nothing is found,
    # and the reader does not try other salts.
    arc = build_v1(tmp_path / "salted.scs", mod_files, salt=7, header_salt=0)
    src = open_source(str(arc))
    assert src.list_dir("/") is None
    assert src.read("/manifest.sii") is None


def test_hash_path_ignores_slashes():
    assert hash_path_v1("/def/x.sii", 5) == hash_path_v1("def/x.sii", 5)
    assert hash_path_v1("/def/", 0) == hash_path_v1("/def", 0)

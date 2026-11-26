"""Tests for sources and the layered file tree, using synthetic fixtures only."""
import os
import shutil
import zipfile

import pytest

from modtutor.core.sources import (FolderSource, UnsupportedSource, ZipSource,
                                   norm, open_source)
from modtutor.core.vfs import LayeredFS

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
BASE = os.path.join(HERE, "fixtures", "example_base")
CABIN_DIR = "/def/vehicle/truck/example.hauler/cabin"


def zip_of(folder, dest):
    """Pack a fixture folder the way a ZIP-style .scs mod is packed."""
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(folder):
            for fn in files:
                full = os.path.join(root, fn)
                zf.write(full, os.path.relpath(full, folder))
    return dest


def test_norm():
    assert norm("def\\vehicle\\") == "/def/vehicle"
    assert norm("") == "/"
    assert norm("/def/../def/x.sii") == "/def/x.sii"


def test_folder_and_zip_give_identical_results(tmp_path):
    scs = zip_of(MOD, tmp_path / "example_mod.scs")
    folder = LayeredFS([FolderSource(MOD, "m")])
    packed = LayeredFS([open_source(str(scs), "m")])
    assert isinstance(packed.layers[0], ZipSource)
    walked_f = list(folder.walk("/"))
    walked_z = list(packed.walk("/"))
    assert walked_f == walked_z
    for dirpath, _sub, files in walked_f:
        for fn in files:
            p = dirpath.rstrip("/") + "/" + fn
            assert folder.read(p) == packed.read(p)
            if fn.endswith(".sii"):
                a, b = folder.read_sii(p), packed.read_sii(p)
                assert [(u.cls, u.name, sorted(u.attrs)) for u in a.units] == \
                       [(u.cls, u.name, sorted(u.attrs)) for u in b.units]
    packed.close()


def test_layers_merge_listings_and_top_layer_wins(tmp_path):
    # Make a mod copy that overrides the base layer's sound.sui
    mod_copy = tmp_path / "mod"
    shutil.copytree(MOD, mod_copy)
    (mod_copy / "def/vehicle/truck/example.hauler/cabin/sound.sui").write_text(
        '\tsound: "/def/vehicle/truck/example.hauler/sound/loud.sii"\n')
    fs = LayeredFS([FolderSource(BASE, "base"), FolderSource(str(mod_copy), "mod")])
    _sub, files = fs.list_dir(CABIN_DIR)
    assert files == ["sound.sui", "std.sii", "tall.sii", "tall_drp.sii"]   # merged from both layers
    data, src = fs.read(CABIN_DIR + "/sound.sui")
    assert src == "mod" and b"loud" in data                    # highest layer wins
    assert fs.which(CABIN_DIR + "/sound.sui") == ["mod", "base"]
    cab = fs.read_sii(CABIN_DIR + "/std.sii").unit("std.example.hauler.cabin")
    assert cab.attrs["sound"].source == "mod"                  # base file, mod's include


def test_missing_things_return_none():
    fs = LayeredFS([FolderSource(MOD, "m")])
    assert fs.read("/def/nope.sii") is None
    assert fs.list_dir("/def/nope") is None
    assert fs.read_sii("/def/nope.sii") is None


def test_folder_source_cannot_escape_root():
    src = FolderSource(MOD, "m")
    # ".." is normalized away at the root, so this stays inside the mod
    assert src.read("/../../etc/passwd") is None


def test_open_source_rejects_unknown_and_old_hashfs(tmp_path):
    junk = tmp_path / "junk.scs"
    junk.write_bytes(b"NOPE" + b"\x00" * 20)
    with pytest.raises(UnsupportedSource):
        open_source(str(junk))
    v3 = tmp_path / "future.scs"
    v3.write_bytes(b"SCS#" + (3).to_bytes(2, "little") + b"\x00" * 20)
    with pytest.raises(UnsupportedSource, match="version 3"):
        open_source(str(v3))
    garbage_v1 = tmp_path / "garbage.scs"
    garbage_v1.write_bytes(b"SCS#" + (1).to_bytes(2, "little") + b"\x00" * 20)
    with pytest.raises(UnsupportedSource, match="hash method"):
        open_source(str(garbage_v1))


def test_hash_path_matches_known_cityhash():
    # CityHash64("") is a published constant (k2); checks the port's base case.
    from modtutor.core.sources.hashfs2 import cityhash64
    assert cityhash64(b"") == 0x9ae16a3b2f90404f

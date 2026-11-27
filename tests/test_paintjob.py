"""Tests for the paint job builder. Skins are generated here; no real game, mod or
artwork files are used. Built mods are read back with Mod Tutor's own readers."""
import json
import os
import struct

import pytest
from PIL import Image

from modtutor.__main__ import main
from modtutor.core.paintjob import (BuildError, ColorMask, Metallic, PaintJobSpec,
                                    build_paintjob, check_id)
from modtutor.core.masktest import BANDS, mask_test_skin
from modtutor.core.scan import scan_source, scan_truck
from modtutor.core.sources import FolderSource
from modtutor.core.textures import dds_bytes, tobj_bytes
from modtutor.core.vfs import LayeredFS

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
TOKEN = "example.hauler"
CABIN = "tall.example.hauler.cabin"


@pytest.fixture
def profile():
    return scan_truck(LayeredFS([FolderSource(MOD, "m")]), TOKEN, "ats").to_dict()


@pytest.fixture
def skin(tmp_path):
    """64x64: top half a white stripe, bottom half fully transparent."""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for y in range(32):
        for x in range(64):
            img.putpixel((x, y), (255, 255, 255, 255))
    img.putpixel((1, 1), (10, 20, 30, 255))      # one known color to check byte order
    path = tmp_path / "skin.png"
    img.save(path)
    return str(path)


def spec(skin, **kw):
    base = dict(truck=TOKEN, cabins=[CABIN], skin_png=skin, id="widewhite",
                name="Wide White Stripe", author="Mod Tutor Tests")
    base.update(kw)
    return PaintJobSpec(**base)


# ---- textures -------------------------------------------------------------

def test_dds_header_mips_and_byte_order():
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    img.putpixel((0, 0), (10, 20, 30, 40))
    data = dds_bytes(img, mipmaps=True)
    flags, h, w, pitch, depth, mips = struct.unpack_from("<IIIIII", data, 8)
    assert (flags, h, w, pitch, depth, mips) == (0x2100F, 64, 64, 256, 1, 7)
    assert struct.unpack_from("<I", data, 108)[0] == 0x401008       # caps with mipmaps
    assert data[128:132] == bytes([30, 20, 10, 40])                  # B G R A
    assert len(data) == 128 + 4 * sum((64 >> i) ** 2 for i in range(7))


def test_icon_dds_has_no_mips():
    data = dds_bytes(Image.new("RGBA", (256, 64)), mipmaps=False)
    assert struct.unpack_from("<I", data, 28)[0] == 1
    assert struct.unpack_from("<I", data, 108)[0] == 0x1000
    assert len(data) == 128 + 256 * 64 * 4


def test_tobj_length_and_path():
    path = "/vehicle/truck/upgrade/paintjob/widewhite.dds"
    for kind in ("icon", "livery"):
        t = tobj_bytes(path, kind)
        assert t[:4] == bytes.fromhex("010ab170")
        assert struct.unpack_from("<Q", t, 0x28)[0] == len(path)
        assert t[0x30:] == path.encode()
    assert tobj_bytes(path, "icon")[0x14:0x28] != tobj_bytes(path, "livery")[0x14:0x28]
    with pytest.raises(ValueError):
        tobj_bytes("no/leading/slash.dds", "icon")


# ---- validation -------------------------------------------------------------

@pytest.mark.parametrize("bad, reason", [
    ("WideWhite", "capital letters"),
    ("wide white", "spaces"),
    ("widewhitestripe", "15 characters"),
    ("wide-white", "other than letters"),
    ("", "empty"),
])
def test_id_rules_explain_the_problem(bad, reason):
    with pytest.raises(BuildError, match=reason):
        check_id(bad)


def test_good_ids():
    for ok in ("widewhite", "xmaspete", "hallolon", "a", "pete_389_ww1"):
        check_id(ok)


def test_cabin_must_belong_to_profile(skin, profile):
    with pytest.raises(BuildError, match="Known cabins"):
        build_paintjob(spec(skin, cabins=["legacy.peterbilt.389.cabin"]), profile)


def test_skin_must_be_square_power_of_two(tmp_path):
    bad = tmp_path / "bad.png"
    Image.new("RGBA", (100, 64)).save(bad)
    with pytest.raises(BuildError, match="power-of-two"):
        build_paintjob(spec(str(bad)))


def test_skin_without_transparency_gets_a_note(tmp_path):
    flat = tmp_path / "flat.png"
    Image.new("RGB", (64, 64), (200, 0, 0)).save(flat)
    r = build_paintjob(spec(str(flat)))
    assert any("color picker won't show through" in n for n in r.notes)


# ---- building ---------------------------------------------------------------

def test_files_and_explanations(skin, profile):
    r = build_paintjob(spec(skin), profile)
    paths = [f.path for f in r.files]
    assert paths == [
        "/manifest.sii", "/mod_description.txt", "/mod_icon.jpg",
        f"/def/vehicle/truck/{TOKEN}/paint_job/widewhite.sii",
        "/material/ui/accessory/widewhite.dds", "/material/ui/accessory/widewhite.tobj",
        "/material/ui/accessory/widewhite.mat",
        "/vehicle/truck/upgrade/paintjob/widewhite.dds",
        "/vehicle/truck/upgrade/paintjob/widewhite.tobj"]
    assert all(f.why for f in r.files)
    assert "widewhite.example.hauler.paint_job" in r.explain()


def test_built_mod_reads_back_with_mod_tutor(skin, profile, tmp_path):
    scs = tmp_path / "widewhite.scs"
    build_paintjob(spec(skin, base_color=(0.0, 0.5, 0.25), base_color_locked=True,
                        metallic=Metallic(flake_density=1.5, flake_uvscale=20.0,
                                          flip_color=(0.15, 0.15, 0.15),
                                          flip_color_locked=True)),
                   profile).write_scs(str(scs))
    # The scanner finds the paint job and its cabin
    prof = scan_source(str(scs), game="ats")[0]
    pj = prof.paint_jobs[0]
    assert (pj.unit, pj.name, pj.suitable_for) == (
        "widewhite.example.hauler.paint_job", "Wide White Stripe", [CABIN])
    assert pj.problems == [] and pj.notes == []
    # The .sii reader sees every value, including the metallic include
    from modtutor.core.sources import open_source
    fs = LayeredFS([open_source(str(scs))])
    unit = fs.read_sii(f"/def/vehicle/truck/{TOKEN}/paint_job/widewhite.sii").units[0]
    assert unit.get("base_color") == (0.0, 0.5, 0.25)
    assert unit.get("base_color_locked") is True
    assert unit.get("airbrush") is True and unit.get("alternate_uvset") is False
    assert unit.get("flipflake") is True and unit.get("flake_density") == 1.5
    assert unit.get("flake_uvscale") == 20.0 and unit.get("flip_color_locked") is True
    assert unit.get("flake_color_locked") is False
    assert unit.get("stock") is False
    assert unit.get("paint_job_mask") == "/vehicle/truck/upgrade/paintjob/widewhite.tobj"
    # Manifest
    man = fs.read_sii("/manifest.sii").units[0]
    assert man.get("category") == ["paint_job"] and man.get("author") == "Mod Tutor Tests"
    # Transparency survived into the livery: bottom half fully transparent, top opaque white
    dds = fs.read("/vehicle/truck/upgrade/paintjob/widewhite.dds")[0]
    px = lambda x, y: dds[128 + 4 * (y * 64 + x): 128 + 4 * (y * 64 + x) + 4]
    assert px(10, 10) == bytes([255, 255, 255, 255])
    assert px(10, 50)[3] == 0
    assert px(1, 1) == bytes([30, 20, 10, 255])          # stored B G R A
    fs.close()


def test_folder_and_scs_hold_the_same_files(skin, tmp_path):
    r = build_paintjob(spec(skin))
    r.write_folder(str(tmp_path / "folder"))
    r.write_scs(str(tmp_path / "m.scs"))
    from modtutor.core.sources import open_source
    a = LayeredFS([FolderSource(str(tmp_path / "folder"), "f")])
    b = LayeredFS([open_source(str(tmp_path / "m.scs"))])
    assert list(a.walk("/")) == list(b.walk("/"))
    for f in r.files:
        assert a.read(f.path)[0] == b.read(f.path)[0] == f.data
    b.close()


def test_cli_paintjob(skin, profile, tmp_path, capsys):
    prof_path = tmp_path / "p.json"
    prof_path.write_text(json.dumps(profile))
    rc = main(["paintjob", "--profile", str(prof_path), "--cabin", CABIN, "--skin", skin,
               "--id", "widewhite", "--name", "Wide White Stripe", "--base-color", "#008040",
               "--scs", str(tmp_path / "out.scs")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Packed mod written" in out and "ID: lowercase letters" in out
    assert (tmp_path / "out.scs").exists()


def test_cli_paintjob_bad_id_explains(skin, profile, tmp_path, capsys):
    prof_path = tmp_path / "p.json"
    prof_path.write_text(json.dumps(profile))
    rc = main(["paintjob", "--profile", str(prof_path), "--cabin", CABIN, "--skin", skin,
               "--id", "Wide White", "--name", "Wide White Stripe"])
    assert rc == 2
    assert "capital letters" in capsys.readouterr().out


# ---- stock, paint modes, metallic rules -----------------------------------

def test_stock_false_is_always_written(skin):
    for kw in ({}, {"mode": "colormask"}):
        text = next(f.data for f in build_paintjob(spec(skin, **kw)).files
                    if f.path.endswith("widewhite.sii")).decode()
        assert "\tstock: false" in text


def test_colormask_writes_mask_settings(skin, tmp_path):
    r = build_paintjob(spec(skin, mode="colormask",
                            mask=ColorMask(red=(0.5, 0.0, 0.0), blue_locked=True)))
    paths = [f.path for f in r.files]
    assert f"/def/vehicle/truck/{TOKEN}/paint_job/widewhite_mask.sui" in paths
    assert not any(p.endswith("_metallic.sui") for p in paths)
    r.write_scs(str(tmp_path / "m.scs"))
    from modtutor.core.sources import open_source
    fs = LayeredFS([open_source(str(tmp_path / "m.scs"))])
    unit = fs.read_sii(f"/def/vehicle/truck/{TOKEN}/paint_job/widewhite.sii").units[0]
    assert unit.get("airbrush") is False and unit.get("stock") is False
    assert unit.get("mask_r_color") == (0.5, 0.0, 0.0)
    assert unit.get("mask_g_color") == (0.0, 1.0, 0.0)
    assert unit.get("mask_r_locked") is False and unit.get("mask_b_locked") is True
    fs.close()


def test_colormask_default_mask_is_red_green_blue(skin):
    r = build_paintjob(spec(skin, mode="colormask"))
    sui = next(f.data for f in r.files if f.path.endswith("_mask.sui")).decode()
    assert "mask_b_color: (0.000000, 0.000000, 1.000000)" in sui


def test_metallic_with_colormask_is_refused_with_reason(skin):
    with pytest.raises(BuildError, match="flipflake cannot be used with colormask"):
        build_paintjob(spec(skin, mode="colormask", metallic=Metallic()))


def test_mask_colors_on_airbrush_are_a_note_not_a_refusal(skin):
    """SCS sets mask colors on some airbrush paint jobs, so Mod Tutor allows it with a note."""
    r = build_paintjob(spec(skin, mask=ColorMask(red=(0.2, 0.2, 0.2))))
    assert any("haven't been tested" in n or "hasn't been tested" in n for n in r.notes)
    text = next(f.data for f in r.files if f.path.endswith("widewhite.sii")).decode()
    assert "airbrush: true" in text and '@include "widewhite_mask.sui"' in text


def test_bad_paint_mode_and_metallic_values(skin):
    with pytest.raises(BuildError, match="Paint mode"):
        build_paintjob(spec(skin, mode="sparkly"))
    with pytest.raises(BuildError, match="Flake UV scale"):
        build_paintjob(spec(skin, metallic=Metallic(flake_uvscale=0)))
    with pytest.raises(BuildError, match="Flip color"):
        build_paintjob(spec(skin, metallic=Metallic(flip_color=(2, 0, 0))))


def test_metallic_defaults_are_scs_defaults():
    s = Metallic().settings()
    assert s["flipflake"] is True and s["flake_uvscale"] == 32.0
    assert s["flip_strength"] == 0.27 and s["flake_clearcoat_rolloff"] == 2.2
    assert "flake_noise" not in s


def test_colormask_skin_without_transparency_gets_no_alpha_note(tmp_path):
    path = tmp_path / "rgb.png"
    Image.new("RGB", (64, 64), (255, 0, 0)).save(path)
    r = build_paintjob(spec(str(path), mode="colormask"))
    assert not any("transparency" in n for n in r.notes)


# ---- mask test skin -------------------------------------------------------

def test_mask_test_skin_bands():
    img = mask_test_skin(64, repeats=1)
    assert img.size == (64, 64) and img.mode == "RGBA"
    n = len(BANDS)
    for i, (_, color) in enumerate(BANDS):
        middle = (i * 64 // n + (i + 1) * 64 // n) // 2
        assert img.getpixel((10, middle)) == color
    with pytest.raises(ValueError):
        mask_test_skin(100)


def test_cli_masktest_then_build(profile, tmp_path, capsys):
    png = tmp_path / "mask.png"
    assert main(["masktest", "--out", str(png), "--size", "256"]) == 0
    assert "red, green, blue, white, black, transparent" in capsys.readouterr().out
    prof_path = tmp_path / "p.json"
    prof_path.write_text(json.dumps(profile))
    rc = main(["paintjob", "--profile", str(prof_path), "--cabin", CABIN, "--skin", str(png),
               "--id", "masktest", "--name", "Mask Test", "--mode", "colormask",
               "--lock-mask-green", "--scs", str(tmp_path / "mt.scs")])
    assert rc == 0
    assert "Color-changing" in capsys.readouterr().out


def test_cli_metallic_with_colormask_explains(skin, profile, tmp_path, capsys):
    prof_path = tmp_path / "p.json"
    prof_path.write_text(json.dumps(profile))
    rc = main(["paintjob", "--profile", str(prof_path), "--cabin", CABIN, "--skin", skin,
               "--id", "x", "--name", "X", "--mode", "colormask", "--metallic"])
    assert rc == 2 and "Pick one" in capsys.readouterr().out


def test_scs_entries_are_dos_style(skin, tmp_path):
    """The game rejects Unix-style zip entries ('incompatible zip entry')."""
    import zipfile
    out = tmp_path / "dos.scs"
    build_paintjob(spec(skin)).write_scs(str(out))
    with zipfile.ZipFile(out) as zf:
        infos = zf.infolist()
        assert infos and all(i.create_system == 0 and i.external_attr == 0 for i in infos)
        assert all(i.compress_type == zipfile.ZIP_DEFLATED for i in infos)
        assert not any(i.filename.startswith("/") for i in infos)

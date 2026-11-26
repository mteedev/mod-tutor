"""Tests for the .sii reader, using synthetic fixtures only (fake truck: example.hauler)."""
import os

from modtutor.core.sii import read_sii
from modtutor.core.sources import FolderSource
from modtutor.core.vfs import LayeredFS

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
BASE = os.path.join(HERE, "fixtures", "example_base")
TRUCK = "/def/vehicle/truck/example.hauler"


def mod_only():
    return LayeredFS([FolderSource(MOD, "example_mod")])


def base_and_mod():
    return LayeredFS([FolderSource(BASE, "base"), FolderSource(MOD, "example_mod")])


def test_cabin_unit_name_and_fields():
    r = mod_only().read_sii(f"{TRUCK}/cabin/tall.sii")
    cab = r.unit("tall.example.hauler.cabin")
    assert cab is not None and cab.cls == "accessory_cabin_data"
    assert cab.get("name") == "Tall Sleeper"          # trailing // comment stripped
    assert cab.get("price") == 35000
    assert cab.get("part_type") == "factory"
    assert cab.get("drl_with_headlights") == 1.0
    assert len(cab.get("defaults")) == 2
    assert cab.get("conflict_with") == ["6x2.example.hauler.chassis", "8x4.example.hauler.chassis"]


def test_values_keep_file_and_line():
    r = mod_only().read_sii(f"{TRUCK}/cabin/tall.sii")
    name = r.unit("tall.example.hauler.cabin").attrs["name"]
    assert name.file == f"{TRUCK}/cabin/tall.sii"
    assert name.line == 6
    assert name.source == "example_mod"


def test_missing_include_is_a_problem_not_a_crash():
    r = mod_only().read_sii(f"{TRUCK}/cabin/tall.sii")
    assert r.unit("tall.example.hauler.cabin") is not None
    msgs = [str(p) for p in r.problems]
    assert any("include not found" in m and "sound.sui" in m for m in msgs)
    assert any(":17:" in m for m in msgs)               # points at the @include line


def test_include_falls_back_to_base_layer():
    r = base_and_mod().read_sii(f"{TRUCK}/cabin/tall.sii")
    cab = r.unit("tall.example.hauler.cabin")
    assert cab.get("sound") == "/def/vehicle/truck/example.hauler/sound/engine.sii"
    assert cab.attrs["sound"].source == "base"           # provenance: came from base game
    assert cab.attrs["sound"].file.endswith("/cabin/sound.sui")
    assert not r.problems


def test_paint_job_pulls_settings_from_sui():
    r = mod_only().read_sii(f"{TRUCK}/paint_job/shiny_c.sii")
    pj = r.unit("shiny_c.example.hauler.paint_job")
    assert pj.get("name") == "Shiny Test Metallic"
    assert pj.get("flipflake") is True
    assert pj.get("base_color") == (0.25, 0.5, 0.75)
    assert pj.get("flake_density") == 0.5                # &3f000000 hex float
    assert pj.get("suitable_for") == ["tall.example.hauler.cabin"]
    assert pj.attrs["name"].file.endswith("shiny_settings.sui")
    assert not r.problems


def test_dealer_preset_local_names_and_counted_arrays():
    r = mod_only().read_sii("/def/vehicle/truck_dealer/example/preset_a.sii")
    names = [u.name for u in r.units]
    assert names == [".truck", ".data", ".cabin", ".flares", ".unlisted_trim"]
    assert all(u.is_local for u in r.units)
    assert r.unit(".truck").get("accessories") == [".data", ".cabin", ".flares"]
    assert r.unit(".truck").attrs["accessories"][0].kind == "ref"
    assert r.unit(".flares").get("slot_name") == ["slot_0", "slot_3", "slot_8"]
    assert r.unit(".unlisted_trim") is not None          # kept, never dropped
    assert not r.problems


def test_locale_keys_kept_as_written():
    r = mod_only().read_sii(f"{TRUCK}/accessory/doorstep/pnt_step.sii")
    assert r.unit("pnt_step.example.hauler.doorstep").get("name") == "@@paint@@, @@exclusive@@"


def test_locked_files_are_reported_not_decoded():
    for sig in (b"BSII", b"ScsC", b"3nK\x01"):
        r = read_sii(sig + b"\x00\x01garbage", "/def/x.sii")
        assert r.units == []
        assert "not readable" in str(r.problems[0])


def test_broken_file_never_raises():
    data = b'SiiNunit\n{\nthing : a.b {\n  name: "unterminated\n  ???\n'
    r = read_sii(data, "/def/broken.sii")
    assert r.unit("a.b") is not None
    assert len(r.problems) >= 2


def test_include_loop_detected():
    files = {"/def/a.sui": b'@include "b.sui"\n', "/def/b.sui": b'@include "a.sui"\n'}
    data = b'SiiNunit\n{\nx : y.z {\n@include "a.sui"\n}\n}\n'
    r = read_sii(data, "/def/top.sii", resolve=lambda p: (files[p], "t") if p in files else None)
    assert any("include loop" in str(p) for p in r.problems)


def test_placement_style_double_tuple():
    data = b'SiiNunit\n{\nx : y.z {\n  pos: (1, 2, 3) (1; 0, 0, 0)\n}\n}\n'
    r = read_sii(data, "/def/p.sii")
    assert r.unit("y.z").get("pos") == ((1, 2, 3), (1, 0, 0, 0))

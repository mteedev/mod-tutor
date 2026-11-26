"""Tests for the truck scanner, using synthetic fixtures only (fake truck: example.hauler)."""
import json
import os

import pytest

from modtutor.__main__ import main
from modtutor.core.scan import find_trucks, merge_profiles, paint_hint, scan_source, scan_truck
from modtutor.core.sources import FolderSource
from modtutor.core.vfs import LayeredFS

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
BASE = os.path.join(HERE, "fixtures", "example_base")
TOKEN = "example.hauler"


@pytest.fixture
def mod_profile():
    return scan_truck(LayeredFS([FolderSource(MOD, "example_mod")]), TOKEN, "ats")


def test_finds_trucks():
    assert find_trucks(LayeredFS([FolderSource(MOD, "m")])) == [TOKEN]


def test_cabins_by_unit_name_not_file_name(mod_profile):
    units = {c.unit: c for c in mod_profile.cabins}
    assert set(units) == {"tall.example.hauler.cabin", "tall_d.example.hauler.cabin"}
    drop = units["tall_d.example.hauler.cabin"]
    assert drop.file.endswith("/cabin/tall_drp.sii")          # file name differs
    assert drop.name == "Tall Sleeper Drop"
    assert drop.source == "example_mod"


def test_missing_base_include_is_a_note_not_a_problem(mod_profile):
    tall = next(c for c in mod_profile.cabins if c.unit.startswith("tall."))
    assert tall.problems == []
    assert any("sound.sui" in n and "base game" in n for n in tall.notes)


def test_chassis_and_paint_jobs(mod_profile):
    assert [c.unit for c in mod_profile.chassis] == ["6x4_tall.example.hauler.chassis"]
    pj = mod_profile.paint_jobs[0]
    assert pj.unit == "shiny_c.example.hauler.paint_job"
    assert pj.name == "Shiny Test Metallic"                     # pulled in from the .sui
    assert pj.suitable_for == ["tall.example.hauler.cabin"]


def test_accessories_types_locale_and_paint_hints(mod_profile):
    acc = {a.unit: a for a in mod_profile.accessories}
    paint = acc["pnt_step.example.hauler.doorstep"]
    chrome = acc["chr_step.example.hauler.doorstep"]
    assert paint.type == chrome.type == "doorstep"
    assert paint.paint == "likely" and chrome.paint == "unknown"
    assert paint.name_is_locale and chrome.name_is_locale


def test_paint_hint_rules():
    # Patterns taken from the real 389 scan (names only, no files)
    assert paint_hint("x.t.doorstep", "@@paint@@, @@exclusive@@", "/a/x.sii") == "likely"
    assert paint_hint("qrt_pnt.t.r_fender", "Quarter", "/a/q.sii") == "likely"
    assert paint_hint("q.t.r_fender", "Quarter", "/a/quarter_paint.sii") == "likely"
    assert paint_hint("skirt01.t.cab_skirt", "@@Short Painted Skirt@@", "/a/skirt01.sii") == "likely"
    assert paint_hint("skirt04.t.cab_skirt", "@@Painted Skirts with Lights@@", "/a/s4.sii") == "likely"
    # Signals disagree -> check
    assert paint_hint("trim_pnt2.t.fdr_trim", "@@Front Fender Chrome Trim Small@@", "/a/t.sii") == "check"
    assert paint_hint("part_pnt.t.tnk_fairing", "@@Chrome Tank Fairing@@", "/a/p.sii") == "check"
    # No paint signal -> unknown
    assert paint_hint("chr2_leg.t.doorstep", "@@Chrome@@ II", "/a/chrome2_leg.sii") == "unknown"
    assert paint_hint("skirt03.t.cab_skirt", "@@Long Chrome Skirt@@", "/a/skirt03.sii") == "unknown"
    assert paint_hint("shape03a.t.doorhndl", "@@chrom@@", "/a/s.sii") == "unknown"
    assert paint_hint("antenna_1a.t.antenna", "@@CB Radio Antenna Straight@@", "/a/a.sii") == "unknown"
    assert paint_hint("spaint.t.x", "Spaint", "/a/spaint.sii") == "unknown"   # no mid-word match
    assert paint_hint("x.t.y", "Unpainted Panel", "/a/x.sii") == "unknown"     # "painted" inside a word


def test_manifest_is_recorded(mod_profile):
    assert mod_profile.sources == [{
        "display_name": "Example Hauler Tall Sleeper", "author": "Mod Tutor Tests",
        "version": "1.2b", "category": ["truck"], "source": "example_mod"}]


def test_merge_mod_onto_stock():
    stock = scan_truck(LayeredFS([FolderSource(BASE, "base")]), TOKEN, "ats")
    mod = scan_truck(LayeredFS([FolderSource(MOD, "mod")]), TOKEN, "ats")
    merged = merge_profiles(stock, mod)
    assert [c.unit for c in merged.cabins] == [
        "std.example.hauler.cabin", "tall.example.hauler.cabin", "tall_d.example.hauler.cabin"]
    assert {c.unit: c.source for c in merged.cabins}["std.example.hauler.cabin"] == "base"
    std = next(c for c in merged.cabins if c.unit.startswith("std."))
    assert std.name == "@@cab_standard@@" and std.name_is_locale


def test_merge_rejects_different_trucks(mod_profile):
    other = scan_truck(LayeredFS([FolderSource(MOD, "m")]), TOKEN, "ats")
    other.truck = "some.other"
    with pytest.raises(ValueError):
        merge_profiles(other, mod_profile)


def test_profile_json_roundtrip(mod_profile):
    data = json.loads(mod_profile.to_json())
    assert data["truck"] == TOKEN and data["game"] == "ats" and data["profile_version"] == 1
    assert {c["unit"] for c in data["cabins"]} == {"tall.example.hauler.cabin", "tall_d.example.hauler.cabin"}


def test_scan_source_validates_game():
    with pytest.raises(ValueError):
        scan_source(MOD, game="farming_sim")


def test_cli_scan_writes_profile(tmp_path, capsys):
    assert main(["scan", MOD, "--game", "ats", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "example.hauler (ats): 2 cabins, 1 chassis, 2 accessories (1 likely paintable, 0 to check), 1 paint jobs" in out
    saved = json.loads((tmp_path / "example.hauler.json").read_text())
    assert saved["truck"] == TOKEN


def test_cli_without_game_and_no_terminal_says_how(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(SystemExit, match="--game ats"):
        main(["scan", MOD])


def test_scan_with_base_layer_resolves_includes():
    """--with lays a base-game archive underneath so @includes from it resolve."""
    def all_notes(prof):
        return [n for c in prof.cabins for n in c.notes]
    alone = scan_source(MOD, game="ats")[0]
    layered = scan_source(MOD, game="ats", under=(BASE,))[0]
    assert any("sound.sui" in n for n in all_notes(alone))
    assert not any("sound.sui" in n for n in all_notes(layered))
    assert [p.truck for p in scan_source(MOD, game="ats", under=(BASE,))] == [TOKEN]


def test_cli_scan_with(capsys):
    assert main(["scan", MOD, "--game", "ats", "--with", BASE]) == 0
    assert TOKEN in capsys.readouterr().out

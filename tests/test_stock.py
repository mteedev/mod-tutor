"""Shipped stock profiles and remembered mods. Everything here is synthetic."""
import json
import os
import subprocess
import sys

from modtutor.__main__ import main
from modtutor.core.library import (is_trimmed_stock, mod_label, remember_mod, remembered_mods,
                                   stock_profiles, trim_for_stock)
from modtutor.core.scan import scan_source

HERE = os.path.dirname(__file__)
ROOT = os.path.dirname(HERE)
MOD = os.path.join(HERE, "fixtures", "example_mod")
TOKEN = "example.hauler"


def scanned():
    return scan_source(MOD, game="ats")[0].to_dict()


def test_trim_keeps_only_what_a_skinner_needs():
    full = scanned()
    full["accessories"].append({"unit": "x.example.hauler.y", "paint": "unknown", "name": "Beacon"})
    t = trim_for_stock(full)
    assert t["stock"] is True and t["truck"] == TOKEN
    assert all(set(c) <= {"unit", "name", "display_name"} for c in t["cabins"])
    assert all(a["paint"] in ("likely", "check") for a in t["accessories"])
    assert "paint_jobs" not in t and "sources" not in t and "chassis" not in t
    assert is_trimmed_stock(t) and not is_trimmed_stock(full)
    assert not is_trimmed_stock(dict(t, mod_path="/somewhere/mark.scs"))


def test_export_stock_command(tmp_path, capsys):
    src, dest = tmp_path / "profiles", tmp_path / "stock"
    src.mkdir()
    (src / f"{TOKEN}.json").write_text(json.dumps(scanned()))
    (src / "mod.json").write_text(json.dumps(dict(scanned(), truck="x.y", mod_name="Legacy")))
    assert main(["export-stock", "--game", "ats", "--from", str(src), "--to", str(dest)]) == 0
    assert os.listdir(dest) == [f"{TOKEN}.json"]               # the mod never ships
    assert is_trimmed_stock(json.loads((dest / f"{TOKEN}.json").read_text()))


def test_your_scan_overrides_the_shipped_one(tmp_path):
    shipped = tmp_path / "shipped" / "ats"
    yours = tmp_path / "yours" / "ats"
    shipped.mkdir(parents=True)
    yours.mkdir(parents=True)
    (shipped / "a.json").write_text(json.dumps(trim_for_stock(scanned())))
    newer = dict(scanned(), series_name="Hauler 2027")
    (yours / "a.json").write_text(json.dumps(newer))
    got = stock_profiles("ats", str(tmp_path / "yours"), str(tmp_path / "shipped"))
    assert len(got) == 1 and got[0]["origin"] == "yours" and got[0]["series_name"] == "Hauler 2027"
    only_shipped = stock_profiles("ats", str(tmp_path / "nobody"), str(tmp_path / "shipped"))
    assert only_shipped[0]["origin"] == "shipped"


def test_remembered_mods_live_in_your_folder(tmp_path):
    prof = dict(scanned(), sources=[{"display_name": "Hauler Legacy", "version": "1.2"}])
    remember_mod([prof], "/mods/hauler_legacy_v1.2.scs", "ats", str(tmp_path))
    got = remembered_mods("ats", str(tmp_path))
    assert len(got) == 1 and got[0]["mod_path"] == "/mods/hauler_legacy_v1.2.scs"
    assert mod_label(got[0]) == "Example Hauler (Hauler Legacy 1.2)"
    assert os.path.isdir(tmp_path / "ats" / "mods")
    # stock list ignores the mods subfolder
    assert stock_profiles("ats", str(tmp_path), None) == []


def test_repo_guard_on_stock_json(tmp_path):
    folder = os.path.join(ROOT, "modtutor", "stock", "zz_test")
    os.makedirs(folder, exist_ok=True)
    good = os.path.join(folder, "good.json")
    bad = os.path.join(folder, "bad.json")
    try:
        with open(good, "w") as fh:
            json.dump(trim_for_stock(scanned()), fh)
        with open(bad, "w") as fh:
            json.dump(dict(scanned(), mod_path="/mods/mark.scs"), fh)
        tool = os.path.join(ROOT, "tools", "check_repo_files.py")
        rel = lambda p: os.path.relpath(p, ROOT)
        ok = subprocess.run([sys.executable, tool, rel(good)], cwd=ROOT, capture_output=True)
        no = subprocess.run([sys.executable, tool, rel(bad)], cwd=ROOT, capture_output=True,
                            text=True)
        assert ok.returncode == 0
        assert no.returncode == 1 and "trimmed stock" in no.stderr
    finally:
        for p in (good, bad):
            if os.path.exists(p):
                os.remove(p)
        os.rmdir(folder)

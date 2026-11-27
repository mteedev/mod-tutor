"""The pre-flight checks (no window needed)."""
import os

import pytest
from PIL import Image

from modtutor.core.paintjob import ColorMask, Metallic, PaintJobSpec
from modtutor.core.preflight import (CAUTION, CHECKS, FAIL, GO, Context, game_mod_folders,
                                     run_all)


@pytest.fixture
def good(tmp_path):
    skin = tmp_path / "skin.png"
    Image.new("RGBA", (256, 256), (255, 255, 255, 0)).save(skin)
    spec = PaintJobSpec(truck="example.hauler", cabins=["a.example.hauler.cabin"],
                        skin_png=str(skin), id="test", name="Test", author="Nerdy Pappy")
    return Context(spec=spec, game="ats", finish="plain", folder=str(tmp_path / "mod"),
                   file_name="test.scs")


def statuses(ctx):
    return {c.title: (st, msg) for c, st, msg in run_all(ctx)}


def test_every_check_has_a_lesson_and_a_stage():
    assert len(CHECKS) == 9
    for c in CHECKS:
        assert c.lesson and 0 <= c.stage <= 5


def test_a_good_paint_job_passes(good):
    res = statuses(good)
    assert all(st != FAIL for st, _m in res.values())
    # the mod folder doesn't exist yet: caution, not a failure
    assert res["Destination"][0] == CAUTION


def test_existing_file_is_a_caution(good, tmp_path):
    os.makedirs(good.folder)
    open(os.path.join(good.folder, "test.scs"), "w").close()
    st, msg = statuses(good)["Destination"]
    assert st == CAUTION and "replaced" in msg


@pytest.mark.parametrize("change, title, words", [
    (lambda c: setattr(c, "game", ""), "Game and truck", "No game"),
    (lambda c: setattr(c.spec, "cabins", []), "Cabs", "No cab"),
    (lambda c: setattr(c.spec, "cabins", ["x.other.truck.cabin"]), "Cabs", "Not a cab"),
    (lambda c: setattr(c.spec, "skin_png", ""), "Skin picture", "No skin"),
    (lambda c: setattr(c.spec, "id", "Wide White"), "Name and ID", "capital"),
    (lambda c: setattr(c.spec, "author", 'say "hi"'), "Name and ID", "double quote"),
    (lambda c: setattr(c.spec, "price", -1), "Shop price and unlock", "negative"),
    (lambda c: setattr(c, "finish", ""), "Finish", "No finish"),
    (lambda c: (setattr(c.spec, "mode", "colormask"), setattr(c.spec, "metallic", Metallic())),
     "Finish", "color mask"),
    (lambda c: setattr(c.spec, "icon_png", "/nope.png"), "Pictures", "Can't open"),
    (lambda c: setattr(c.spec, "version", ""), "Mod Manager details", "empty"),
    (lambda c: setattr(c, "file_name", "test.zip"), "Destination", ".scs"),
])
def test_each_problem_is_caught_and_explained(good, change, title, words):
    change(good)
    st, msg = statuses(good)[title]
    assert st == FAIL and words in msg


def test_unwritable_folder(good, tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    os.chmod(locked, 0o500)
    good.folder = str(locked / "mod")
    try:
        if os.access(locked, os.W_OK):              # running as root: can't test this
            pytest.skip("root can write anywhere")
        assert statuses(good)["Destination"][0] == FAIL
    finally:
        os.chmod(locked, 0o700)


def test_a_crashing_check_becomes_a_failure(good, monkeypatch):
    import modtutor.core.preflight as pf
    monkeypatch.setattr(pf.CHECKS[0], "run", lambda ctx: 1 / 0)
    st, msg = statuses(good)["Game and truck"]
    assert st == FAIL and "Couldn't check" in msg


def test_game_mod_folders(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "American Truck Simulator").mkdir()
    assert game_mod_folders("ats")[0] == str(tmp_path / "American Truck Simulator" / "mod")
    assert game_mod_folders("nope") == []

"""Stages 1 and 2 and the window's navigation. Headless; skipped without PySide6.
Truck profiles come from the synthetic fixture mod, never from a real game."""
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PIL import Image
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication

from modtutor.core.library import cabin_label, readable, stock_profiles, truck_label
from modtutor.core.scan import scan_source
from modtutor.ui.app import DISCLAIMER, MainWindow
from modtutor.ui.stages import Project, SkinStage, TruckStage
from modtutor.ui.theme import apply_theme

HERE = os.path.dirname(__file__)
MOD = os.path.join(HERE, "fixtures", "example_mod")
TOKEN = "example.hauler"


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a, "dark", save=False)
    return a


@pytest.fixture(autouse=True)
def private_settings(tmp_path):
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "settings"))
    yield


@pytest.fixture
def profiles(tmp_path):
    root = tmp_path / "profiles"
    (root / "ats").mkdir(parents=True)
    prof = scan_source(MOD, game="ats")[0]
    (root / "ats" / f"{TOKEN}.json").write_text(prof.to_json())
    (root / "ats" / "broken.json").write_text("{ not json")
    return str(root)


def pick_game(stage, game):
    btn = next(b for b in stage.game_buttons.buttons() if b.property("game") == game)
    btn.click()


def truck_rows(stage):
    return [stage.truck_list.item(i) for i in range(stage.truck_list.count())]


# ---- library ---------------------------------------------------------------

def test_readable_names_without_locale():
    assert readable("@@cabin_hi_rise_sleeper@@") == "Hi rise sleeper"
    assert readable("Legacy Sleeper") == "Legacy Sleeper"
    assert readable(None, "duty") == "duty"
    assert truck_label("intnational.9900i") == "International 9900i"
    assert truck_label("intnational.lonestar") == "International Lonestar"
    assert cabin_label({"unit": "exclusive.peterbilt.579.cabin",
                        "name": "@@cabin_hi_rise_sleeper@@"}) == "Hi rise sleeper (exclusive)"


def test_stock_profiles_skip_broken_files(profiles):
    found = stock_profiles("ats", profiles, None)
    assert [p["truck"] for p in found] == [TOKEN]
    assert stock_profiles("ets2", profiles, None) == []


# ---- stage 1 ---------------------------------------------------------------

def test_truck_stage_game_first(app, profiles):
    st = TruckStage(Project(profiles, None))
    assert st.check() == "Pick the game first."
    assert "Pick the game first" in st.truck_empty.text()
    pick_game(st, "ats")
    assert st.project.game == "ats"
    labels = [i.text().strip() for i in truck_rows(st)]
    assert labels == ["Example", "Example Hauler"]          # make header, then the truck


def test_stock_list_search_and_cabins_start_unticked(app, profiles):
    st = TruckStage(Project(profiles, None))
    pick_game(st, "ats")
    st.search.setText("zzz")
    assert all(i.isHidden() for i in truck_rows(st))
    st.search.setText("haul")
    st.truck_list.setCurrentRow(1)
    assert st.project.spec.truck == TOKEN
    assert st.cabin_list.count() >= 1
    assert all(st.cabin_list.item(i).checkState() == Qt.Unchecked
               for i in range(st.cabin_list.count()))
    assert st.check() == "Tick at least one cab your template covers."
    st.cabin_list.item(0).setCheckState(Qt.Checked)
    unit = st.cabin_list.item(0).data(Qt.UserRole)
    assert st.project.spec.cabins == [unit]
    assert f'suitable_for[]: "{unit}"' in st.live.text.toPlainText()
    assert st.check() == ""


def test_changing_game_clears_truck_and_says_why(app, profiles):
    st = TruckStage(Project(profiles, None))
    pick_game(st, "ats")
    st.truck_list.setCurrentRow(1)
    pick_game(st, "ets2")
    assert st.project.spec.truck == "" and st.project.spec.cabins == []
    assert "cleared" in st.booster.text()
    assert "No stock ETS2 trucks yet" in st.truck_empty.text()


def test_game_choice_is_remembered(app, profiles):
    st = TruckStage(Project(profiles, None))
    pick_game(st, "ets2")
    assert Project(profiles, None).game == "ets2"


def test_mod_route_scans_one_mod(app, profiles):
    st = TruckStage(Project(profiles, None))
    pick_game(st, "ats")
    st.mod_radio.setChecked(True)
    assert st.scan_row.isVisibleTo(st) and not st.search.isVisibleTo(st)
    st.load_mod(MOD)
    assert st.project.spec.truck == TOKEN               # one truck: picked for you
    again = TruckStage(Project(profiles, None))          # next session: still listed
    pick_game(again, "ats")
    again.mod_radio.setChecked(True)
    rows = [again.truck_list.item(i).text() for i in range(again.truck_list.count())]
    assert rows == ["Example Hauler Tall Sleeper 1.2b"]       # no "Example Hauler" twice
    st.load_mod(os.path.join(HERE, "fixtures"))         # a folder with no trucks
    assert "No trucks" in st.flow.node("truck").error.text()


# ---- stage 2 ---------------------------------------------------------------

def test_skin_stage_checks_the_png(app, tmp_path):
    st = SkinStage(Project())
    bad = tmp_path / "bad.png"
    Image.new("RGBA", (100, 60)).save(bad)
    st.set_skin(str(bad))
    assert "square" in st.flow.node("skin").error.text().lower()
    assert st.check() == "Choose your skin PNG."
    good = tmp_path / "good.png"
    Image.new("RGBA", (64, 64), (255, 255, 255, 0)).save(good)
    st.set_skin(str(good))
    assert st.flow.node("skin").error.isHidden() and st.check() == ""
    assert "64 x 64" in st.skin_info.text()


def test_altuv_reaches_the_file(app):
    st = SkinStage(Project())
    st.altuv_box.setChecked(True)
    assert "alternate_uvset: true" in st.live.text.toPlainText()
    assert st.live.highlighted.strip().startswith("alternate_uvset")


# ---- window ----------------------------------------------------------------

def test_next_explains_what_is_missing_and_back_works(app, profiles):
    win = MainWindow(app, profiles_root=profiles, bundled_root=None)
    win.ask = lambda: "discard"
    assert win.index == -1                                # opens on the start screen
    win.new_project()
    win.go_next()
    assert win.index == 0 and "Not yet" in win.status.text()
    st = win.stages[0]
    pick_game(st, "ats")
    st.truck_list.setCurrentRow(1)
    st.cabin_list.item(0).setCheckState(Qt.Checked)
    win.go_next()
    assert win.index == 1 and win.status.text() == ""
    win.go_back()
    assert win.index == 0
    win.go_back()
    assert win.index == -1                                # back to the start screen
    assert win.disclaimer.text() == DISCLAIMER == "Not an official SCS Software product."
    win.close()


def test_cabin_label_prefers_the_locale_name():
    assert cabin_label({"unit": "s51.intnational.9900i.cabin", "name": "@@cabin_51in_sleeper@@",
                        "display_name": '51" Sleeper'}) == '51" Sleeper (s51)'


def test_mod_label_says_the_truck_once():
    from modtutor.core.library import mod_label
    base = {"truck": "peterbilt.389", "brand_name": "Peterbilt", "series_name": "389"}
    assert mod_label(dict(base, mod_name="Peterbilt 389 Legacy")) == "Peterbilt 389 Legacy"
    assert mod_label(dict(base, mod_name="Legacy", mod_version="1.49b")) == \
        "Peterbilt 389 (Legacy 1.49b)"

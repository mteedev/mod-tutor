"""Stage 4, Paint: the three-road finish choice and its options. Headless."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from modtutor.core.paintjob import SCS_METALLIC_PRESET, check_spec
from modtutor.ui.app import MainWindow
from modtutor.ui.flow import ChoiceDiamond
from modtutor.ui.stages import PaintStage, Project
from modtutor.ui.theme import apply_theme
from modtutor.ui.tips import TIPS


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a, "dark", save=False)
    return a


@pytest.fixture(autouse=True)
def private_settings(tmp_path):
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path))
    yield


@pytest.fixture
def stage(app):
    p = Project()
    p.spec.truck, p.spec.cabins = "peterbilt.389", ["legacy.peterbilt.389.cabin"]
    p.spec.id, p.spec.name = "widewhite", "Wide White Stripe"
    return PaintStage(p)


def shown(stage, key):
    return next(item for k, _n, item in stage.flow.nodes if k == key).isVisible()


def text(stage):
    return stage.live.text.toPlainText()


def test_nothing_picked_at_first_and_next_explains(stage):
    assert stage.finish.value == ""
    assert not any(b.isChecked() for b in stage.finish.buttons.values())
    assert not shown(stage, "base_color")
    assert "Plain is fine" in stage.check()


def test_three_labeled_roads(stage):
    labels = [b.text() for b in stage.finish.buttons.values()]
    assert labels == ["Plain (airbrush)", "Metallic", "Color mask"]
    assert isinstance(stage.finish, ChoiceDiamond)


def test_plain_road(stage):
    stage.finish.buttons["plain"].click()
    assert stage.check() == ""
    assert shown(stage, "base_color") and not shown(stage, "metallic") and not shown(stage, "mask")
    t = text(stage)
    assert "airbrush: true" in t and "@include" not in t
    assert "base_color_locked: false" in t          # everything starts unlocked


def test_metallic_road_shows_sliders_at_scs_preset(stage):
    stage.finish.buttons["metallic"].click()
    assert shown(stage, "metallic") and not shown(stage, "mask")
    for key, value in SCS_METALLIC_PRESET.items():
        assert stage.sliders[key].value == value
    t = text(stage)
    assert "airbrush: true" in t and '@include "widewhite_metallic.sui"' in t
    assert "flipflake: true" in t and "flip_strength: 0.93" in t
    assert "flip_color_locked: false" in t and "flake_color_locked: false" in t


def test_sliders_and_reset(stage):
    stage.finish.buttons["metallic"].click()
    stage.sliders["flake_uvscale"].slider.setValue(40)
    assert "flake_uvscale: 40" in text(stage)
    stage.reset_preset()
    assert "flake_uvscale: 20" in text(stage)


def test_color_mask_road(stage):
    stage.finish.buttons["colormask"].click()
    assert shown(stage, "mask") and not shown(stage, "metallic")
    stage.mask_picks["green"].set_color(QColor("#ff00ff"))
    t = text(stage)
    assert "airbrush: false" in t and '@include "widewhite_mask.sui"' in t
    assert "mask_g_color: (1.000000, 0.000000, 1.000000)" in t
    assert "mask_r_locked: false" in t and "flipflake" not in t
    check_spec(stage.project.spec)                   # a legal combination


def test_switching_roads_keeps_each_roads_settings(stage):
    stage.finish.buttons["metallic"].click()
    stage.sliders["flake_shininess"].slider.setValue(77)
    stage.finish.buttons["colormask"].click()
    assert stage.project.spec.metallic is None       # never metallic + mask
    stage.finish.buttons["metallic"].click()
    assert stage.sliders["flake_shininess"].value == 77
    assert stage.project.spec.mask is None


def test_base_color_and_lock(stage):
    stage.finish.buttons["plain"].click()
    stage.base.set_color(QColor("#ff8000"))
    assert "base_color: (1.000000, 0.501961, 0.000000)" in text(stage)
    stage.base.lock.setChecked(True)
    assert "base_color_locked: true" in text(stage)


def test_picked_road_lights_up_others_dim(stage):
    stage.finish.buttons["plain"].click()
    roads = stage.finish.roads
    assert roads["plain"].opacity() == 1.0
    assert roads["metallic"].opacity() < 1.0 and roads["colormask"].opacity() < 1.0


def test_flow_carries_on_from_the_picked_road(stage):
    stage.flow.layout_flow()
    assert stage.flow.arrows == []                   # no road picked: no way out yet
    stage.finish.buttons["colormask"].click()
    stage.flow.layout_flow()
    assert len(stage.flow.arrows) == 2               # diamond -> base -> mask colors
    start = stage.flow.arrows[0].path().elementAt(0)
    expected = stage.finish.pos().y() + stage.finish.road_y("colormask")
    assert abs(start.y - expected) < 1


def test_focus_highlights_the_right_line(stage):
    stage.finish.buttons["metallic"].click()
    stage.on_focus("finish")
    assert stage.live.highlighted.strip().startswith("airbrush:")
    stage.on_focus("metallic")
    assert stage.live.highlighted.strip().startswith("flipflake:")
    assert TIPS["metallic"]["booster"] in stage.booster.text()


def test_window_has_the_paint_stage(app):
    win = MainWindow(app, profiles_root=None, bundled_root=None)
    assert isinstance(win.stages[3], PaintStage)

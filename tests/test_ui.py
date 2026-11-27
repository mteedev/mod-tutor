"""Tests for the Mod Tutor window. They run headless (no window opens) and are
skipped if PySide6 isn't installed."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from modtutor.ui.app import DISCLAIMER, MARKERS, MainWindow
from modtutor.ui.stages import NameItStage, PaintStage, Project, SkinStage, TruckStage
from modtutor.ui.theme import apply_theme, build_style, is_dark, saved_theme
from modtutor.ui.tips import TIPS


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a, "light", save=False)
    return a


@pytest.fixture(autouse=True)
def private_settings(tmp_path):
    """Keep the tests away from the real Mod Tutor settings."""
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path))
    yield


@pytest.fixture
def project(app):
    p = Project()
    p.spec.truck, p.spec.cabins = "peterbilt.389", ["legacy.peterbilt.389.cabin"]
    p.spec.id, p.spec.name = "widewhite", "Wide White Stripe"
    return p


@pytest.fixture
def stage(project):
    return NameItStage(project)


def test_every_field_has_its_teaching_text():
    for key in list(MARKERS) + list(PaintStage.markers):
        assert TIPS[key]["booster"] and TIPS[key]["flyout"]
    assert TIPS["finish"]["why"]


def test_live_file_follows_typing(stage):
    stage.name_edit.setText("Big Dummy Blue")
    assert 'name: "Big Dummy Blue"' in stage.live.text.toPlainText()
    stage.id_edit.setText("bigdummy")
    assert "accessory_paint_job_data : bigdummy.peterbilt.389.paint_job" in stage.live.text.toPlainText()
    assert stage.live.path.text().endswith("/paint_job/bigdummy.sii")


def test_bad_id_turns_the_bubble_red_with_the_reason(stage):
    bubble = stage.flow.node("id")
    stage.id_edit.setText("Wide White")
    assert bubble.property("state") == "error"
    assert "capital letters" in bubble.error.text() and "spaces" in bubble.error.text()
    stage.id_edit.setText("widewhite")
    assert bubble.property("state") != "error" and bubble.error.isHidden()


def test_name_rules(stage):
    stage.name_edit.setText('Say "hi"')
    assert "double quotes" in stage.flow.node("name").error.text()
    stage.name_edit.setText("")
    assert stage.flow.node("name").error.text() == ""        # no nagging while typing
    assert "Give the paint job a name" in stage.check()      # but Next says why


def test_focus_moves_highlight_and_booster(stage):
    stage.on_focus("name")
    assert stage.live.highlighted.strip().startswith("name:")
    assert TIPS["name"]["booster"] in stage.booster.text()
    assert stage.flow.node("name").property("state") == "active"
    assert stage.flow.node("id").property("state") == "normal"


def test_rules_shown_in_bold_beside_the_fields(stage):
    rule = stage.flow.node("id").rule
    assert rule.isVisible() or not rule.isHidden()
    assert rule.text().startswith("Lowercase letters")
    assert "#bubbleRule { font-weight: bold; }" in build_style(False)


def test_theme_choice_is_saved_and_applied(app):
    apply_theme(app, "dark")
    assert saved_theme() == "dark" and is_dark(app)
    apply_theme(app, "light")
    assert saved_theme() == "light" and not is_dark(app)
    apply_theme(app, "system", save=False)
    assert saved_theme() == "light"


def test_lines_never_use_the_desktop_palette():
    """COSMIC and friends can recolor palette(mid); borders must not depend on it."""
    for dark in (False, True):
        css = build_style(dark)
        assert "palette(mid)" not in css and "border: 2px solid #" in css


def test_main_window_opens(app):
    win = MainWindow(app)
    win.ask = lambda: "discard"
    win.show()
    app.processEvents()
    assert win.windowTitle() == "Mod Tutor"
    assert [a.text() for a in win.theme_actions.actions()] == ["System", "Light", "Dark"]
    win.close()


def test_fields_always_set_their_own_text_color():
    """Never white text on a white box, whatever the desktop's palette says."""
    for dark in (False, True):
        css = build_style(dark)
        assert "background: #" in css and "color: #" in css.split("#bubble QLineEdit")[1]


def test_system_mode_goes_by_actual_colors(app):
    from PySide6.QtGui import QPalette, QColor
    from modtutor.ui.theme import system_is_dark
    apply_theme(app, "system", save=False)
    pal = QPalette(app.palette())
    pal.setColor(QPalette.Window, QColor("#202020"))
    app.setPalette(pal)
    app.processEvents()
    assert system_is_dark(app) and is_dark(app)
    apply_theme(app, "light", save=False)


def test_diamond_text_shrinks_to_fit_big_fonts(app):
    from PySide6.QtGui import QFont, QImage, QPainter
    from modtutor.ui.flow import draw_fitted
    img = QImage(84, 84, QImage.Format_ARGB32)
    painter = QPainter(img)
    painter.setFont(QFont("Sans", 20))
    draw_fitted(painter, 84, "Own Mod Manager picture?")
    used = painter.font().pointSizeF()
    from PySide6.QtCore import QRectF, Qt
    need = painter.boundingRect(QRectF(11, 18, 62, 49), Qt.AlignCenter | Qt.TextWordWrap,
                                "Own Mod Manager picture?")
    painter.end()
    assert used < 20 and need.height() <= 49.5


def test_help_menu_icon_and_about(app):
    from modtutor import __version__
    from modtutor.ui.splash import ABOUT_HTML, GUIDE_HTML, splash_pixmap
    win = MainWindow(app)
    win.ask = lambda: "discard"
    assert [a.text() for a in win.help_actions] == ["Getting started", "Open my Mod Tutor folder",
                                                     "About Mod Tutor"]
    assert not win.windowIcon().isNull()
    assert __version__ in ABOUT_HTML and "Mark Brower" in ABOUT_HTML and "GNU" in ABOUT_HTML
    assert "Not an official SCS Software product." in ABOUT_HTML
    assert GUIDE_HTML.count("<li><b>") == 6
    pix = splash_pixmap()
    assert (pix.width(), pix.height()) == (640, 360)

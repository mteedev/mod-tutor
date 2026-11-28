"""The docs export: everything the app teaches, in one Markdown file."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_export_has_every_stage_check_and_no_leftover_html(tmp_path):
    out = tmp_path / "docs.md"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "export_docs.py"), "--out",
                    str(out)], check=True, env=env, capture_output=True)
    text = out.read_text(encoding="utf-8")
    for n, stage in enumerate(["Truck", "Skin", "Name it", "Paint", "Icons", "Build"], 1):
        assert f"## Stage {n}: {stage}" in text
    assert text.count("**Professor Brower's lesson:**") == 9
    assert "### Decision: What finish?" in text and "**Plain (airbrush)**" in text
    assert "<b>" not in text and "</" not in text
    assert "Not an official SCS Software product." in text
    assert "## Changelog" in text and "#### Getting started" not in text


def _export(tmp_path):
    out = tmp_path / "docs.md"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "export_docs.py"), "--out",
                    str(out)], check=True, env=env, capture_output=True)
    return out.read_text(encoding="utf-8")


def test_tick_boxes_read_as_tick_boxes_not_answers(tmp_path):
    text = _export(tmp_path)
    assert "Answer:" not in text
    assert text.count("Tick box: **Yes, I made one** (unticked to start).") == 2
    assert "Choose one: **Stock truck**, **Mod truck** (starts on **Stock truck**)." in text
    assert "**Add text**, **Add sticker…**" in text
    assert "**#ff" not in text                       # color swatches aren't buttons to doc


def test_settings_section_comes_from_the_real_menu(tmp_path):
    from modtutor.ui.theme import THEME_HELP
    text = _export(tmp_path)
    section = text.split("## Settings", 1)[1].split("\n## ", 1)[0]
    assert "### Theme" in section and "Choose one: **System**, **Light**, **Dark**." in section
    for name, help_text in THEME_HELP.items():
        assert f"- **{name.capitalize()}**: {help_text}" in section
    assert "Mod Tutor.ini" in section
    assert "| Settings (theme, recent projects) |" in text
    assert "(remembered mods, sticker shelf, settings)" not in text


def test_every_settings_option_has_a_tooltip():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMenuBar
    _app = QApplication.instance() or QApplication([])
    from modtutor.ui.app import add_settings_menu
    bar = QMenuBar()
    menu, _group = add_settings_menu(bar, lambda _t: None)
    for action in menu.actions():
        sub = action.menu()
        for a in (sub.actions() if sub else [action]):
            assert a.toolTip() and a.toolTip() != a.text(), a.text()

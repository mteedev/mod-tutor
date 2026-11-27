"""The AppImage's app menu entry (Linux)."""
import os

from modtutor.ui import desktop


def test_not_an_appimage_means_nothing_happens(monkeypatch):
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert desktop.appimage() == ""
    assert desktop.keep_in_step() is False


def test_install_writes_entry_and_icon(tmp_path):
    exe = "/home/me/Apps/My Stuff/ModTutor-1.0.0-x86_64.AppImage"
    entry = desktop.install(exe, home=str(tmp_path))
    text = open(entry).read()
    assert 'Exec="/home/me/Apps/My Stuff/ModTutor-1.0.0-x86_64.AppImage"' in text
    assert "Icon=mod-tutor" in text and "StartupWMClass=mod-tutor" in text
    assert os.path.isfile(desktop.icon_path(str(tmp_path)))
    assert desktop.installed_exec(str(tmp_path)) == exe


def test_moved_appimage_updates_the_entry(tmp_path, monkeypatch):
    home = str(tmp_path / "share")
    new = tmp_path / "ModTutor-1.0.1-x86_64.AppImage"
    new.write_text("")
    desktop.install("/old/place/ModTutor-1.0.0-x86_64.AppImage", home=home)
    monkeypatch.setenv("APPIMAGE", str(new))
    monkeypatch.setattr(desktop.sys, "platform", "linux")
    assert desktop.keep_in_step(home) is True
    assert desktop.installed_exec(home) == str(new)
    assert desktop.keep_in_step(home) is False          # already in step

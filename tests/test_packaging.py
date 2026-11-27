"""The packaging helpers: the launcher's build check and the release notes."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))


def test_launcher_build_check_makes_a_game_ready_scs():
    import launcher
    assert launcher.build_check() == []


def test_smoke_log_is_written(tmp_path, monkeypatch):
    import launcher
    log = tmp_path / "smoke.txt"
    monkeypatch.setenv("MODTUTOR_SMOKE_LOG", str(log))
    launcher.report("hello")
    assert log.read_text() == "hello\n"


def test_release_notes_pick_the_right_section():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "release_notes.py"),
                          "1.0.0"], capture_output=True, text=True, check=True).stdout
    assert "first public release" in out and "Release candidate" not in out
    assert out.strip().endswith("Not an official SCS Software product.")


def test_version_is_in_the_changelog():
    from modtutor import __version__
    text = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    assert f"## {__version__}" in text, "add a CHANGELOG.md section for this version"


@pytest.mark.parametrize("path", ["packaging/modtutor.spec", "packaging/windows/modtutor.iss",
                                  "packaging/linux/mod-tutor.desktop", "packaging/linux/AppRun",
                                  ".github/workflows/release.yml"])
def test_packaging_files_exist(path):
    assert os.path.isfile(os.path.join(ROOT, path))

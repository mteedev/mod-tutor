"""Stage 6, Build: details, destination, the pre-flight dashboard and the build. Headless."""
import os
import zipfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PIL import Image
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

import modtutor.ui.buildstage as B
from modtutor.ui.stages import Project
from modtutor.ui.theme import apply_theme


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a, "dark", save=False)
    return a


@pytest.fixture(autouse=True)
def quick(tmp_path, monkeypatch):
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "settings"))
    monkeypatch.setattr(B, "ANIMATE", False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    (tmp_path / "data" / "American Truck Simulator").mkdir(parents=True)
    yield


@pytest.fixture
def stage(app, tmp_path):
    skin = tmp_path / "skin.png"
    Image.new("RGBA", (256, 256), (255, 0, 0, 255)).save(skin)
    p = Project()
    p.game, p.finish = "ats", "plain"
    s = p.spec
    s.truck, s.cabins = "example.hauler", ["a.example.hauler.cabin"]
    s.id, s.name, s.skin_png, s.author = "test", "Test Job", str(skin), "Nerdy Pappy"
    st = B.BuildStage(p)
    st.handbuilt_folder = lambda: str(tmp_path / "handbuilt")
    st.shown()
    return st


def words(stage):
    return [w.text() for _n, _b, w in stage.panel.rows]


def test_goes_to_the_game_mod_folder_by_default(stage, tmp_path):
    assert stage.folder() == str(tmp_path / "data" / "American Truck Simulator" / "mod")
    assert stage.dest.buttons["game"].text() == "My ATS mod folder"
    assert stage.file_name() == "test.scs"


def test_ready_to_ship(stage):
    assert "FAIL" not in words(stage)
    assert stage.panel.verdict.text() == "READY TO SHIP!"
    assert stage.build_btn.isEnabled() and not stage.chalk.showing


def test_build_writes_the_mod(stage, tmp_path):
    stage.title_edit.setText("Test Job Deluxe")
    stage.version_edit.setText("1.2")
    assert not stage.build_btn.isEnabled()           # changed: pre-flight again first
    stage.run_preflight()
    assert stage.build_mod()
    target = os.path.join(stage.folder(), "test.scs")
    with zipfile.ZipFile(target) as zf:
        names = zf.namelist()
        manifest = zf.read("manifest.sii").decode()
    assert "def/vehicle/truck/example.hauler/paint_job/test.sii" in names
    assert 'display_name: "Test Job Deluxe"' in manifest and '"1.2"' in manifest
    assert stage.tree.topLevelItemCount() > 0 and not stage.after.isHidden()
    assert "save the project too" in stage.result_label.text()


def test_problems_turn_red_and_bring_the_chalkboard(stage):
    stage.project.spec.cabins = []
    stage.project.finish = ""
    stage.run_preflight()
    assert words(stage).count("FAIL") == 2
    assert "2 PROBLEMS" in stage.panel.verdict.text()
    assert not stage.build_btn.isEnabled()
    assert stage.chalk.showing and "Cabs" in stage.chalk.heading.text()
    assert "stage 1" in stage.chalk.text.text()
    jumped = []
    stage.go_to.connect(jumped.append)
    stage.panel.go_to.emit(0)
    assert jumped == [0]


def test_replace_asks_first(stage):
    assert stage.build_mod()
    stage.run_preflight()
    assert "CAUTION" in words(stage)
    stage.ask_replace = lambda path: False
    assert not stage.build_mod()
    stage.ask_replace = lambda path: True
    assert stage.build_mod()


def test_other_folder_and_handbuilt(stage, tmp_path):
    stage.project.build["folder"] = str(tmp_path / "elsewhere")
    stage.dest.choose("other")
    stage.handbuilt_box.setChecked(True)
    stage.run_preflight()
    assert stage.build_mod()
    assert os.path.isfile(tmp_path / "elsewhere" / "test.scs")
    assert os.path.isfile(tmp_path / "handbuilt" / "manifest.sii")


def test_live_file_shows_the_manifest_and_description(stage):
    stage.desc_edit.setPlainText("Taco Tuesday, every day.")
    stage.mp_box.setChecked(True)
    text = stage.live.text.toPlainText()
    assert stage.live.path.text().endswith("/manifest.sii")
    assert "mp_mod_optional: true" in text and "Taco Tuesday, every day." in text


def test_build_settings_are_saved_with_the_project(stage, tmp_path):
    stage.project.build["folder"] = str(tmp_path / "elsewhere")
    stage.dest.choose("other")
    path = str(tmp_path / "p.mtproj")
    stage.project.save(path)
    again = Project.open(path)
    assert again.build["dest"] == "other" and again.build["folder"].endswith("elsewhere")


def test_animated_run_finishes(app, stage, monkeypatch):
    monkeypatch.setattr(B, "ANIMATE", True)
    monkeypatch.setattr(B.PreflightPanel, "FILL_MS", 20)
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    stage.panel.finished.connect(loop.quit)
    QTimer.singleShot(5000, loop.quit)
    stage.run_preflight()
    assert stage.panel.running
    loop.exec()
    assert not stage.panel.running and stage.panel.verdict.text() == "READY TO SHIP!"
    assert stage.build_btn.isEnabled()


def test_rerun_replaces_the_problem_list(stage):
    stage.project.spec.cabins = []
    stage.run_preflight()
    stage.run_preflight()
    rows = [stage.panel.problems.itemAt(i).widget() for i in range(stage.panel.problems.count())]
    titles = [c.title for c, st, m in stage.panel.results if st != "go"]
    assert len(rows) == len(titles) == 3             # cabs, plus two cautions, once each
    buttons = [b.text() for r in rows for b in r.findChildren(B.QPushButton)]
    assert buttons == ["Go to stage 1", "Go to stage 2"]   # none for stage 6, where you are


def test_got_it_slides_the_professor_away(stage):
    stage.project.spec.cabins = []
    stage.run_preflight()
    assert stage.chalk.showing
    stage.chalk.ok.click()
    assert not stage.chalk.showing and stage.chalk.isHidden()


def test_professor_artwork_ships():
    assert os.path.isfile(B.BOARD_ART)


def test_lesson_for_this_stage_says_here(stage):
    stage.project.build["folder"] = ""
    stage.dest.choose("other")
    stage.run_preflight()
    assert "right here on this stage" in stage.chalk.text.text()


def test_last_stage_says_done_and_goes_home(app, tmp_path):
    from modtutor.ui.app import MainWindow
    win = MainWindow(app, profiles_root=None, bundled_root=None)
    win.new_project()
    win.show_stage(4)
    assert win.next_btn.text() == "Next"
    win.show_stage(5)
    assert win.next_btn.text() == "Done"
    win.stages[2].name_edit.setText("Changed")      # unsaved work: asks first
    win.ask = lambda: "cancel"
    win.go_next()
    assert win.index == 5
    win.ask = lambda: "discard"
    win.go_next()
    assert win.index == -1                          # the start screen

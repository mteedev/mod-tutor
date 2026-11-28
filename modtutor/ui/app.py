"""
app.py - the Mod Tutor window.

    python3 -m modtutor gui

Stage strip on top, the current stage in the middle (flowchart, Knowledge
booster, live hand-built file), Back/Next and the disclaimer at the bottom.
"""
from __future__ import annotations

import os
import sys
from typing import Optional

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtGui import QActionGroup, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from modtutor.core.project import EXTENSION, ProjectError

from modtutor.ui.stages import (ComingStage, IconsStage, NameItStage, PaintStage, Project,
                                SkinStage,
                                TruckStage,
                                hex_to_rgb01, rule_text)  # noqa: F401 (re-exported for callers)
from modtutor.ui.theme import THEME_HELP, THEMES, apply_theme, saved_theme, settings

APP_NAME = "Mod Tutor"
DISCLAIMER = "Not an official SCS Software product."
STAGES = ("Truck", "Skin", "Name it", "Paint", "Icons", "Build")
MARKERS = NameItStage.markers        # kept for older imports


class StageStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        title = QLabel(APP_NAME)
        title.setStyleSheet("font-weight: bold; margin-right: 12px;")
        lay.addWidget(title)
        self.labels = []
        for i, name in enumerate(STAGES, 1):
            if i > 1:
                lay.addWidget(QLabel("›"))
            lab = QLabel(f"{i}  {name}")
            lab.setObjectName("stage")
            lay.addWidget(lab)
            self.labels.append(lab)
        lay.addStretch(1)

    def set_current(self, index: int) -> None:
        for i, lab in enumerate(self.labels):
            lab.setProperty("current", "true" if i == index else "false")
            lab.style().unpolish(lab)
            lab.style().polish(lab)


MAX_RECENT = 8
FILTER = f"Mod Tutor projects (*{EXTENSION})"


def projects_folder() -> str:
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or os.path.expanduser("~")
    return os.path.join(docs, "Mod Tutor")


def recent_projects() -> list:
    paths = settings().value("recent_projects", []) or []
    if isinstance(paths, str):
        paths = [paths]
    return [p for p in paths if os.path.isfile(p)]


def remember_recent(path: str) -> None:
    paths = [p for p in recent_projects() if os.path.abspath(p) != os.path.abspath(path)]
    settings().setValue("recent_projects", ([path] + paths)[:MAX_RECENT])


class StartPage(QWidget):
    """The first screen: start a new paint job or open a saved project."""

    def __init__(self, window: "MainWindow", parent=None):
        super().__init__(parent)
        self.main = window
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 30, 40, 20)
        lay.setSpacing(14)
        from PySide6.QtGui import QPixmap
        from modtutor.ui.splash import LOGO
        logo = QPixmap(LOGO) if os.path.isfile(LOGO) else QPixmap()
        if not logo.isNull():
            pic = QLabel()
            pic.setPixmap(logo.scaledToWidth(min(logo.width(), 420), Qt.SmoothTransformation))
            pic.setAccessibleName(APP_NAME)
            lay.addWidget(pic)
            title = QLabel("Build a paint job mod, and see how it's made by hand as you go.")
        else:
            title = QLabel(f"<h1>{APP_NAME}</h1>Build a paint job mod, and see how it's made "
                           f"by hand as you go.")
        title.setWordWrap(True)
        lay.addWidget(title)
        row = QHBoxLayout()
        self.new_btn = QPushButton("New paint job")
        self.open_btn = QPushButton("Open project…")
        for b in (self.new_btn, self.open_btn):
            b.setMinimumHeight(48)
            b.setMinimumWidth(200)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.new_btn.clicked.connect(window.new_project)
        self.open_btn.clicked.connect(lambda: window.open_project())
        self.recent_title = QLabel("<b>Recent projects</b> (double-click to open)")
        self.recent = QListWidget()
        self.recent.setAccessibleName("Recent projects")
        self.recent.itemActivated.connect(lambda item: window.open_project(item.data(Qt.UserRole)))
        lay.addWidget(self.recent_title)
        lay.addWidget(self.recent, 1)
        tip = QLabel("<b>Knowledge booster:</b> a project file (.mtproj) remembers every "
                     "answer, so you can open a paint job later and change it. It points to "
                     "your skin and pictures; keep them together in one folder.")
        tip.setObjectName("booster")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        self.fill()

    def fill(self) -> None:
        self.recent.clear()
        paths = recent_projects()
        for path in paths:
            item = QListWidgetItem(f"{os.path.splitext(os.path.basename(path))[0]}    {path}")
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)
            self.recent.addItem(item)
        self.recent_title.setVisible(bool(paths))
        self.recent.setVisible(bool(paths))


def add_settings_menu(menubar, on_theme):
    """The Settings menu. Every option carries a tooltip saying what it does;
    tools/export_docs.py reads this same menu to write the Settings docs."""
    menu = menubar.addMenu("&Settings")
    theme_menu = menu.addMenu("Theme")
    theme_menu.setToolTipsVisible(True)
    group = QActionGroup(menu)
    current = saved_theme()
    for name in THEMES:
        act = theme_menu.addAction(name.capitalize())
        act.setCheckable(True)
        act.setChecked(name == current)
        act.setToolTip(THEME_HELP[name])
        act.triggered.connect(lambda _=False, n=name: on_theme(n))
        group.addAction(act)
    return menu, group


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication, profiles_root: Optional[str] = None,
                 bundled_root="default"):
        super().__init__()
        self.app = app
        self.setWindowTitle(APP_NAME)
        self.resize(1200, 760)
        from modtutor.ui.flow import scale_to_font
        scale_to_font(app)
        self.profiles_root, self.bundled_root = profiles_root, bundled_root
        self.project = Project(profiles_root, bundled_root)
        self.ask = self._ask_save         # replaced in tests, so no dialog pops up
        self.strip = StageStrip()
        self.pages = QStackedWidget()
        self.start = StartPage(self)
        self.pages.addWidget(self.start)
        self.stages = []
        self._build_stages()
        self.saved = self.project.snapshot()   # after the stages fill in their defaults
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.strip)
        lay.addWidget(self.pages, 1)
        nav = QHBoxLayout()
        nav.setContentsMargins(12, 8, 12, 4)
        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        nav.addWidget(self.status, 1)
        self.back_btn = QPushButton("Back")
        self.next_btn = QPushButton("Next")
        self.back_btn.clicked.connect(self.go_back)
        self.next_btn.clicked.connect(self.go_next)
        nav.addWidget(self.back_btn)
        nav.addWidget(self.next_btn)
        lay.addLayout(nav)
        self.disclaimer = QLabel(DISCLAIMER)
        self.disclaimer.setObjectName("disclaimer")
        self.disclaimer.setContentsMargins(12, 0, 12, 8)
        lay.addWidget(self.disclaimer)
        self.nav = (self.status, self.back_btn, self.next_btn)
        self.setCentralWidget(central)
        self._menus()
        self._help_menu()
        from modtutor.ui.splash import app_icon
        self.setWindowIcon(app_icon())
        self.show_start()

    # --- navigation ---------------------------------------------------------
    def _build_stages(self) -> None:
        for st in self.stages:
            self.pages.removeWidget(st)
            st.deleteLater()
        p = self.project
        from modtutor.ui.buildstage import BuildStage
        build = BuildStage(p)
        build.go_to.connect(self.show_stage)
        build.save_btn.clicked.connect(lambda: self.save_project())
        self.stages = [TruckStage(p), SkinStage(p), NameItStage(p), PaintStage(p), IconsStage(p),
                       build]
        for st in self.stages:
            self.pages.addWidget(st)

    @property
    def index(self) -> int:
        """The current stage (0 = Truck); -1 on the start screen."""
        return self.pages.currentIndex() - 1

    def show_start(self) -> None:
        self.start.fill()
        self.pages.setCurrentWidget(self.start)
        self.strip.hide()
        for w in self.nav:
            w.hide()
        self._title()

    def show_stage(self, index: int) -> None:
        self.strip.show()
        for w in self.nav:
            w.show()
        self.pages.setCurrentWidget(self.stages[index])
        self.strip.set_current(index)
        last = index == len(self.stages) - 1
        # No button should ever do nothing: on the last stage, Next becomes Done.
        self.next_btn.setText("Done" if last else "Next")
        self.next_btn.setToolTip("Back to the start screen. Asks to save the project first "
                                 "if anything changed." if last else "")
        self.stages[index].shown()
        self.set_status("")
        self._title()

    def _title(self) -> None:
        name = (os.path.splitext(os.path.basename(self.project.path))[0]
                if self.project.path else "Untitled")
        star = "*" if self.dirty() else ""
        self.setWindowTitle(f"{name}{star} - {APP_NAME}" if self.index >= 0 else APP_NAME)

    # --- projects -----------------------------------------------------------
    def dirty(self) -> bool:
        return self.project.snapshot() != self.saved

    def _ask_save(self) -> str:
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText("Save the changes to this paint job first?")
        box.setStandardButtons(QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Save)
        answer = box.exec()
        return {QMessageBox.Save: "save", QMessageBox.Discard: "discard"}.get(answer, "cancel")

    def maybe_save(self) -> bool:
        """True when it's fine to drop the current project (saved, discarded or unchanged)."""
        if not self.dirty():
            return True
        answer = self.ask()
        if answer == "save":
            return self.save_project()
        return answer == "discard"

    def _use(self, project) -> None:
        self.project = project
        self._build_stages()
        self.saved = project.snapshot()
        self.show_stage(0)

    def new_project(self) -> None:
        if self.maybe_save():
            self._use(Project(self.profiles_root, self.bundled_root))

    def open_project(self, path: str = "") -> bool:
        if not self.maybe_save():
            return False
        if not path:
            os.makedirs(projects_folder(), exist_ok=True)
            from modtutor.ui.stages import remember_folder, start_folder
            path, _ = QFileDialog.getOpenFileName(self, "Open project",
                                                  start_folder("projects") or projects_folder(),
                                                  FILTER)
            remember_folder("projects", path)
            if not path:
                return False
        try:
            project = Project.open(path, self.profiles_root, self.bundled_root)
        except ProjectError as exc:
            self.show_start()
            self.start.recent_title.setText(f"<b>Couldn't open it:</b> {exc}")
            self.start.recent_title.show()
            return False
        remember_recent(path)
        self._use(project)
        if project.problems:
            self.set_status("Opened, but: " + " ".join(project.problems), problem=True)
        else:
            self.set_status(f"Opened {os.path.basename(path)}.")
        return True

    def save_project(self, path: str = "") -> bool:
        path = path or self.project.path
        if not path:
            return self.save_project_as()
        try:
            self.project.save(path)
        except OSError as exc:
            self.set_status(f"Couldn't save: {exc.strerror or exc}", problem=True)
            return False
        self.saved = self.project.snapshot()
        remember_recent(path)
        self.set_status(f"Saved {os.path.basename(path)}.")
        self._title()
        return True

    def save_project_as(self) -> bool:
        os.makedirs(projects_folder(), exist_ok=True)
        from modtutor.ui.stages import remember_folder, start_folder
        folder = start_folder("projects") or projects_folder()
        start = self.project.path or os.path.join(folder,
                                                  (self.project.spec.id or "paintjob") + EXTENSION)
        path, _ = QFileDialog.getSaveFileName(self, "Save project", start, FILTER)
        if not path:
            return False
        remember_folder("projects", path)
        if not path.endswith(EXTENSION):
            path += EXTENSION
        return self.save_project(path)

    def closeEvent(self, event) -> None:
        if self.maybe_save():
            event.accept()
        else:
            event.ignore()

    def set_status(self, message: str, problem: bool = False) -> None:
        self.status.setText(message)
        self.status.setProperty("state", "error" if problem else "normal")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def go_next(self) -> None:
        problem = self.stages[self.index].check()
        if problem:
            self.set_status(f"Not yet: {problem}", problem=True)
            return
        if self.index < len(self.stages) - 1:
            self.show_stage(self.index + 1)
        elif self.maybe_save():
            self.show_start()
        self._title()

    def go_back(self) -> None:
        if self.index > 0:
            self.show_stage(self.index - 1)
        else:
            self.show_start()

    # --- menus --------------------------------------------------------------
    def _menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for label, keys, slot in (("&New paint job", QKeySequence.New, self.new_project),
                                  ("&Open project…", QKeySequence.Open, lambda: self.open_project()),
                                  ("&Save", QKeySequence.Save, lambda: self.save_project()),
                                  ("Save &as…", QKeySequence.SaveAs, self.save_project_as),
                                  ("Start screen", None, self.show_start),
                                  ("&Quit", QKeySequence.Quit, self.close)):
            act = file_menu.addAction(label)
            if keys is not None:
                act.setShortcut(keys)
            act.triggered.connect(lambda _=False, f=slot: f())
        self.settings_menu, self.theme_actions = add_settings_menu(self.menuBar(),
                                                                    self.set_theme)

    def _help_menu(self) -> None:
        from modtutor.ui.splash import ABOUT_HTML, GUIDE_HTML, show_text
        help_menu = self.menuBar().addMenu("&Help")
        guide = help_menu.addAction("Getting started")
        guide.setShortcut(QKeySequence.HelpContents)
        guide.triggered.connect(lambda: show_text(self, "Getting started", GUIDE_HTML).exec())
        folder = help_menu.addAction("Open my Mod Tutor folder")
        folder.setToolTip("Where your remembered mods and sticker shelf live")
        folder.triggered.connect(self.open_data_folder)
        help_menu.addSeparator()
        from modtutor.ui.desktop import appimage
        self.menu_action = None
        if appimage():                                # only for the Linux AppImage
            self.menu_action = help_menu.addAction("Add Mod Tutor to the app menu")
            self.menu_action.setToolTip("Puts Mod Tutor in your app menu, with its icon in "
                                        "the dock")
            self.menu_action.triggered.connect(lambda: self.add_to_menu(ask=False))
        about = help_menu.addAction("About Mod Tutor")
        about.triggered.connect(lambda: show_text(self, "About Mod Tutor", ABOUT_HTML,
                                                  with_icon=True).exec())
        self.help_actions = [guide, folder, about]

    def add_to_menu(self, ask: bool = True) -> bool:
        """Offer (or just do) the app menu entry for the AppImage. Asked once, ever."""
        from modtutor.ui import desktop
        path = desktop.appimage()
        if not path:
            return False
        if ask:
            if settings().value("asked_app_menu", False, type=bool) or desktop.installed_exec():
                return False
            settings().setValue("asked_app_menu", True)
            answer = QMessageBox.question(
                self, APP_NAME, "Add Mod Tutor to your app menu?\n\nIt'll show up in the menu "
                "and search, with its own icon in the dock. You can do this later from the "
                "Help menu too.")
            if answer != QMessageBox.Yes:
                return False
        try:
            desktop.install(path)
        except OSError as exc:
            self.set_status(f"Couldn't add it to the app menu: {exc.strerror or exc}",
                            problem=True)
            return False
        self.set_status("Mod Tutor is in your app menu now. If you move the AppImage, it "
                        "updates the entry next time it starts.")
        return True

    def open_data_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from modtutor.core.library import data_dir
        os.makedirs(data_dir(), exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(data_dir()))

    def set_theme(self, theme: str) -> None:
        apply_theme(self.app, theme)
        for st in self.stages:
            if hasattr(st, "flow"):
                st.flow.layout_flow()


def run(argv=None) -> int:
    import time
    from modtutor.ui.splash import Splash, app_icon
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Nerdy Pappy")
    app.setWindowIcon(app_icon())
    app.setDesktopFileName("mod-tutor")       # lets Linux desktops match the icon
    splash = Splash()
    splash.show()
    splash.say("Loading trucks…")
    app.processEvents()
    started = time.monotonic()
    apply_theme(app, saved_theme(), save=False)
    win = MainWindow(app)
    while time.monotonic() - started < 1.5:  # long enough to be seen, never longer
        app.processEvents()
        time.sleep(0.02)
    win.show()
    splash.finish(win)
    from modtutor.ui.desktop import keep_in_step
    try:
        keep_in_step()                        # a moved or newer AppImage: fix the menu entry
    except OSError:
        pass
    win.add_to_menu(ask=True)                 # first run of the AppImage only
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())

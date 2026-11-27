"""
app.py - the Mod Tutor window.

    python3 -m modtutor gui

Stage strip on top, the current stage in the middle (flowchart, Knowledge
booster, live hand-built file), Back/Next and the disclaimer at the bottom.
"""
from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from modtutor.ui.stages import (ComingStage, IconsStage, NameItStage, PaintStage, Project,
                                SkinStage,
                                TruckStage,
                                hex_to_rgb01, rule_text)  # noqa: F401 (re-exported for callers)
from modtutor.ui.theme import THEMES, apply_theme, saved_theme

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


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication, profiles_root: Optional[str] = None,
                 bundled_root="default"):
        super().__init__()
        self.app = app
        self.setWindowTitle(APP_NAME)
        self.resize(1200, 760)
        self.project = Project(profiles_root, bundled_root)
        self.strip = StageStrip()
        self.pages = QStackedWidget()
        self.stages = [TruckStage(self.project), SkinStage(self.project),
                       NameItStage(self.project), PaintStage(self.project),
                       IconsStage(self.project)]
        self.stages += [ComingStage(t) for t in STAGES[5:]]
        for st in self.stages:
            self.pages.addWidget(st)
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
        self.setCentralWidget(central)
        self._menus()
        self.show_stage(0)

    # --- navigation ---------------------------------------------------------
    @property
    def index(self) -> int:
        return self.pages.currentIndex()

    def show_stage(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.strip.set_current(index)
        self.stages[index].shown()
        self.set_status("")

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

    def go_back(self) -> None:
        if self.index > 0:
            self.show_stage(self.index - 1)
        else:
            self.set_status("This is the first stage.")

    # --- menus --------------------------------------------------------------
    def _menus(self) -> None:
        settings = self.menuBar().addMenu("&Settings")
        theme_menu = settings.addMenu("Theme")
        self.theme_actions = QActionGroup(self)
        current = saved_theme()
        for name in THEMES:
            act = theme_menu.addAction(name.capitalize())
            act.setCheckable(True)
            act.setChecked(name == current)
            act.triggered.connect(lambda _=False, n=name: self.set_theme(n))
            self.theme_actions.addAction(act)

    def set_theme(self, theme: str) -> None:
        apply_theme(self.app, theme)
        for st in self.stages:
            if hasattr(st, "flow"):
                st.flow.layout_flow()


def run(argv=None) -> int:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Nerdy Pappy")
    apply_theme(app, saved_theme(), save=False)
    win = MainWindow(app)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())

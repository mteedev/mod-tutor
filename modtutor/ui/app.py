"""
app.py - the Mod Tutor window.

    python3 -m modtutor gui

First slice: the "Name it" stage, with sample truck data. Stages 1, 2 and 4 to
6 come next. The window is: stage strip on top, the flowchart in the middle,
the Knowledge booster line under it, and the live hand-built file at the bottom.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup, QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QPushButton, QSplitter, QVBoxLayout,
                               QWidget)

from modtutor.core.paintjob import (BuildError, ID_RULES, NAME_RULES, PaintJobSpec,
                                    check_id, paint_job_text)
from modtutor.ui.flow import Bubble, Diamond, FlowView
from modtutor.ui.livefile import LiveFile
from modtutor.ui.theme import THEMES, apply_theme, saved_theme
from modtutor.ui.tips import TIPS

APP_NAME = "Mod Tutor"
STAGES = ("Truck", "Skin", "Name it", "Paint", "Icons", "Build")

# Which line of the paint job file each field owns
MARKERS = {"id": "accessory_paint_job_data", "name": "\tname:",
           "base_color": "\tbase_color:", "lock_base": "base_color_locked"}



def rule_text(rules: str, prefix: str) -> str:
    text = rules.removeprefix(prefix)
    return text[:1].upper() + text[1:]


def hex_to_rgb01(color: QColor) -> tuple:
    return tuple(round(v / 255, 6) for v in (color.red(), color.green(), color.blue()))


class StageStrip(QWidget):
    def __init__(self, current: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        title = QLabel(APP_NAME)
        title.setStyleSheet("font-weight: bold; margin-right: 12px;")
        lay.addWidget(title)
        self.labels = {}
        for i, name in enumerate(STAGES, 1):
            if i > 1:
                lay.addWidget(QLabel("›"))
            lab = QLabel(f"{i}  {name}")
            lab.setObjectName("stage")
            lab.setProperty("current", "true" if name == current else "false")
            lay.addWidget(lab)
            self.labels[name] = lab
        lay.addStretch(1)


class NameItStage(QWidget):
    """Stage 3: ID, Name, base color, and the lock decision."""

    def __init__(self, spec: PaintJobSpec, parent=None):
        super().__init__(parent)
        self.spec = spec
        self.flow = FlowView()
        self.flow.setMinimumHeight(300)

        self.id_edit = QLineEdit(spec.id)
        self.id_edit.setPlaceholderText("widewhite")
        self.id_edit.setMaxLength(40)     # longer than allowed, so the rule can explain it
        self.name_edit = QLineEdit(spec.name)
        self.name_edit.setPlaceholderText("Wide White Stripe")
        self.color_btn = QPushButton()
        self.color_btn.setAccessibleName("Pick base color")
        self.color_btn.clicked.connect(self.pick_color)
        self.lock_box = QCheckBox("Lock base color")
        self.lock_box.setChecked(spec.base_color_locked)

        self.flow.add(Bubble("id", "ID", self.id_edit, rule_text(ID_RULES, "ID: "),
                             TIPS["id"]["flyout"]))
        self.flow.add(Bubble("name", "Name", self.name_edit,
                             rule_text(NAME_RULES, "Name: "), TIPS["name"]["flyout"]))
        self.flow.add(Bubble("base_color", "Base color", self.color_btn,
                             "Default is white.", TIPS["base_color"]["flyout"]))
        self.flow.add(Diamond("lock_base", "Lock it?", self.lock_box,
                              TIPS["lock_base"]["why"], TIPS["lock_base"]["flyout"]))
        self.flow.layout_flow()

        self.booster = QLabel()
        self.booster.setObjectName("booster")
        self.booster.setWordWrap(True)
        self.live = LiveFile()
        split = QSplitter(Qt.Vertical)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        tl.addWidget(self.flow, 1)
        tl.addWidget(self.booster)
        split.addWidget(top)
        split.addWidget(self.live)
        split.setSizes([360, 240])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)

        self.id_edit.textChanged.connect(self.refresh)
        self.name_edit.textChanged.connect(self.refresh)
        self.lock_box.toggled.connect(self.refresh)
        self.flow.focused.connect(self.on_focus)
        self.current = "id"
        self._show_color()
        self.refresh()
        self.on_focus("id")

    # --- inputs -------------------------------------------------------------
    def pick_color(self) -> None:
        start = QColor.fromRgbF(*self.spec.base_color)
        color = QColorDialog.getColor(start, self, "Base color")
        if color.isValid():
            self.set_base_color(color)

    def set_base_color(self, color: QColor) -> None:
        self.spec.base_color = hex_to_rgb01(color)
        self._show_color()
        self.on_focus("base_color")
        self.refresh()

    def _show_color(self) -> None:
        c = QColor.fromRgbF(*self.spec.base_color)
        text = "black" if c.lightness() > 140 else "white"
        self.color_btn.setText(c.name())
        self.color_btn.setStyleSheet(f"background: {c.name()}; color: {text}; "
                                     f"border: 1px solid palette(mid); border-radius: 6px; "
                                     f"padding: 6px; font-family: monospace;")

    # --- live updates -------------------------------------------------------
    def refresh(self) -> None:
        self.spec.id = self.id_edit.text()
        self.spec.name = self.name_edit.text()
        self.spec.base_color_locked = self.lock_box.isChecked()
        try:
            check_id(self.spec.id)
            id_error = ""
        except BuildError as exc:
            id_error = str(exc).split(f" {ID_RULES}")[0]
        self.flow.node("id").set_error(id_error)
        name_error = ""
        if not self.spec.name.strip():
            name_error = "Give the paint job a name."
        elif '"' in self.spec.name:
            name_error = 'The name can\'t contain double quotes (").'
        self.flow.node("name").set_error(name_error)
        self.flow.layout_flow()
        show_id = self.spec.id or "<id>"
        path = f"/def/vehicle/truck/{self.spec.truck}/paint_job/{show_id}.sii"
        self.live.show_file(path, self._text(), MARKERS[self.current])

    def _text(self) -> str:
        shown = PaintJobSpec(**{**self.spec.__dict__, "id": self.spec.id or "<id>"})
        return paint_job_text(shown)

    def on_focus(self, key: str) -> None:
        self.current = key
        self.booster.setText(f"<b>Knowledge booster:</b> {TIPS[key]['booster']}")
        for k, node, _ in self.flow.nodes:
            node.set_active(k == key)
        self.live.highlight(MARKERS[key])


def sample_spec() -> PaintJobSpec:
    """Sample data until stages 1 and 2 exist: one stock-style truck and cabin name."""
    return PaintJobSpec(truck="peterbilt.389", cabins=["legacy.peterbilt.389.cabin"],
                        skin_png="", id="widewhite", name="Wide White Stripe")


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 720)
        self.stage = NameItStage(sample_spec())
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(StageStrip("Name it"))
        lay.addWidget(self.stage, 1)
        nav = QHBoxLayout()
        nav.setContentsMargins(12, 8, 12, 12)
        self.status = QLabel("First slice: only the Name it stage is built so far.")
        nav.addWidget(self.status)
        nav.addStretch(1)
        nav.addWidget(QPushButton("Back"))
        nav.addWidget(QPushButton("Next"))
        lay.addLayout(nav)
        self.setCentralWidget(central)
        self._menus()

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
        self.stage.flow.layout_flow()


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

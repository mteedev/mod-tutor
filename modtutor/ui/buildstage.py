"""
buildstage.py - stage 6: the mod's details, where it goes, the pre-flight check, and Build.

The pre-flight check is a dashboard: each line sweeps amber while it's checked, then
lights green (go), amber (caution) or red (fail). When every line is done it shows
READY TO SHIP! with a big neon check, or the problems with a button to the stage that
fixes each one. A failure also brings Professor Brower up with his board for a short
teaching moment.

Mod Tutor builds straight from the answers on screen. There's no "save first, then
export": saving the project is only for coming back to it later.
"""
from __future__ import annotations

import os

from PySide6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRectF, QStandardPaths,
                            QTimer, QUrl, Qt, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QGraphicsDropShadowEffect,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from modtutor.core.paintjob import BuildError, build_paintjob, manifest_text
from modtutor.core.preflight import (CAUTION, CHECKS, FAIL, GO, Context, game_mod_folders,
                                     run_all)
from modtutor.ui.flow import Bubble, ChoiceDiamond, Diamond
from modtutor.ui.stages import GAME_SHORT, Stage, remember_folder, start_folder
from modtutor.ui.tips import TIPS

ANIMATE = True                     # tests switch this off
NEON = {GO: "#39ff14", CAUTION: "#ffb000", FAIL: "#ff3b30", "busy": "#ffb000", "idle": "#2a3a2e"}
WORDS = {GO: "GO", CAUTION: "CAUTION", FAIL: "FAIL"}
ART = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "art")


def glow(widget: QWidget, color: str, radius: int = 18) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setColor(QColor(color))
    effect.setBlurRadius(radius)
    effect.setOffset(0, 0)
    widget.setGraphicsEffect(effect)


class CheckBar(QWidget):
    """One dashboard bar: fills left to right in the current color."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fraction = 0.0
        self.color = NEON["idle"]
        self.setFixedHeight(14)
        self.setMinimumWidth(160)

    def set(self, fraction: float, color: str) -> None:
        self.fraction, self.color = fraction, color
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor("#2f4234"), 1))
        p.setBrush(QColor("#0e1510"))
        p.drawRoundedRect(r, 3, 3)
        if self.fraction > 0:
            fill = QRectF(r.left() + 2, r.top() + 2, (r.width() - 4) * self.fraction, r.height() - 4)
            c = QColor(self.color)
            grad = QLinearGradient(fill.topLeft(), fill.bottomLeft())
            grad.setColorAt(0, c.lighter(150))
            grad.setColorAt(1, c.darker(120))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(fill, 2, 2)
        p.end()


class NeonMark(QWidget):
    """The big glowing check (or cross) at the end of the pre-flight."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(84, 84)
        self.kind = GO
        self.progress = 0.0

    def show_mark(self, kind: str, progress: float = 1.0) -> None:
        self.kind, self.progress = kind, progress
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(NEON[self.kind])
        path = QPainterPath()
        if self.kind == FAIL:
            path.moveTo(20, 20)
            path.lineTo(64, 64)
            path.moveTo(64, 20)
            path.lineTo(20, 64)
        else:
            path.moveTo(14, 44)
            path.lineTo(34, 64)
            path.lineTo(70, 18)
        length = path.length()
        if self.progress < 1.0:            # draw it on, like a pen stroke
            part = QPainterPath()
            steps = 60
            last = path.pointAtPercent(0)
            part.moveTo(last)
            for i in range(1, int(steps * self.progress) + 1):
                pt = path.pointAtPercent(path.percentAtLength(length * i / steps))
                part.lineTo(pt)
            path = part
        for width, alpha in ((14, 60), (9, 120), (5, 255)):
            c = QColor(color)
            c.setAlpha(alpha)
            p.setPen(QPen(c, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        p.end()


BOARD_ART = os.path.join(ART, "professor_board.png")
# Where the lesson goes on the board picture, as fractions of the picture: the left part
# of the screen, so Professor Brower's pointer points right at it.
BOARD_TEXT = (0.05, 0.11, 0.50, 0.68)
BOARD_HEADING = "#39ff14"


class Chalkboard(QWidget):
    """The teaching moment: Professor Brower slides up over the dashboard with his board,
    and the lesson types itself out on the screen he's pointing at. "Got it" slides him
    back down. Without the artwork it's a plain green chalkboard."""
    closed = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("chalkboard")
        self.art = QPixmap(BOARD_ART) if os.path.isfile(BOARD_ART) else QPixmap()
        self.ok = QPushButton("Got it", self)
        self.ok.setStyleSheet("QPushButton { color: #f3f1e7; background: #23402c; "
                              "border: 1px solid #39ff14; border-radius: 4px; "
                              "padding: 5px 16px; font-weight: bold; }")
        self.ok.clicked.connect(self.dismiss)
        self.heading = QLabel(self)               # kept for screen readers and tests
        self.text = QLabel(self)
        self.heading.hide()
        self.text.hide()
        self.title = ""
        self.full = ""
        self.typed = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._type)
        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.setDuration(550)
        self.anim.finished.connect(self._anim_done)
        self.leaving = False
        self.hide()

    # --- where it sits -------------------------------------------------------------
    def _rest_rect(self) -> QRectF:
        """Fill the parent, bottom-aligned, like it stepped up from below."""
        par = self.parentWidget().rect()
        return QRectF(par.adjusted(6, 6, -6, -6))

    def art_rect(self) -> QRectF:
        """Where the picture is drawn inside this widget: as big as fits, at the bottom."""
        w, h = self.width(), self.height()
        if self.art.isNull():
            return QRectF(0, 0, w, h)
        ratio = self.art.height() / self.art.width()
        dw = min(w, h / ratio)
        dh = dw * ratio
        return QRectF((w - dw) / 2, h - dh, dw, dh)

    def resizeEvent(self, _event):
        a = self.art_rect()
        self.ok.adjustSize()
        if self.art.isNull():
            self.ok.move(int(a.right() - self.ok.width() - 14), int(a.bottom() - self.ok.height() - 12))
        else:                                     # under the board, beside the professor
            self.ok.move(int(a.left() + a.width() * 0.04),
                         int(a.top() + a.height() * 0.80))

    # --- showing and hiding ------------------------------------------------------------
    @property
    def showing(self) -> bool:
        return not self.isHidden() and not self.leaving

    def teach(self, heading: str, lesson: str) -> None:
        self.title, self.full, self.typed = heading, lesson, 0
        self.heading.setText(heading)
        self.text.setText("")
        rest = self._rest_rect().toRect()
        self.setGeometry(rest)
        self.leaving = False
        self.show()
        self.raise_()
        self.resizeEvent(None)
        if ANIMATE:
            self.anim.stop()
            self.anim.setEasingCurve(QEasingCurve.OutBack)
            self.anim.setStartValue(QPointF(rest.x(), self.parentWidget().height()).toPoint())
            self.anim.setEndValue(rest.topLeft())
            self.anim.start()
            self.timer.start(18)
        else:
            self.typed = len(lesson)
            self.text.setText(lesson)
        self.update()

    def dismiss(self) -> None:
        self.timer.stop()
        if self.isHidden():
            return
        self.leaving = True
        if ANIMATE:
            self.anim.stop()
            self.anim.setEasingCurve(QEasingCurve.InCubic)
            self.anim.setStartValue(self.pos())
            self.anim.setEndValue(QPointF(self.x(), self.parentWidget().height()).toPoint())
            self.anim.start()
        else:
            self._anim_done()
        self.closed.emit()

    def _anim_done(self) -> None:
        if self.leaving:
            self.hide()
            self.leaving = False

    def _type(self) -> None:
        self.typed = min(len(self.full), self.typed + 2)
        self.text.setText(self.full[:self.typed])
        if self.typed >= len(self.full):
            self.timer.stop()
        self.update()

    # --- drawing -------------------------------------------------------------------------
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        a = self.art_rect()
        if self.art.isNull():
            p.setBrush(QColor("#23402c"))
            p.setPen(QPen(QColor("#7a5230"), 6))
            p.drawRoundedRect(a.adjusted(3, 3, -3, -3), 6, 6)
            box = a.adjusted(22, 18, -22, -54)
        else:
            p.drawPixmap(a.toRect(), self.art)
            l, t, r, b = BOARD_TEXT
            box = QRectF(a.left() + l * a.width(), a.top() + t * a.height(),
                         (r - l) * a.width(), (b - t) * a.height())
        shown = self.full[:self.typed] + ("▌" if self.typed < len(self.full) else "")
        mono = QFont("monospace")
        mono.setStyleHint(QFont.Monospace)
        size = max(7.0, box.height() / 11)
        while True:                               # shrink until the whole lesson fits
            head = QFont(mono)
            head.setBold(True)
            head.setPointSizeF(size * 1.15)
            body = QFont(mono)
            body.setPointSizeF(size)
            p.setFont(head)
            hb = p.boundingRect(box, Qt.TextWordWrap, self.title)
            gap = size * 0.7
            p.setFont(body)
            rest = QRectF(box.left(), box.top() + hb.height() + gap, box.width(),
                          max(1.0, box.height() - hb.height() - gap))
            bb = p.boundingRect(QRectF(rest.left(), rest.top(), rest.width(), 10000),
                                Qt.TextWordWrap, self.full + "▌")
            if hb.height() + gap + bb.height() <= box.height() or size <= 5.5:
                break
            size -= 0.25
        p.setFont(head)
        p.setPen(QColor(BOARD_HEADING))
        p.drawText(box, Qt.TextWordWrap, self.title)
        p.setFont(body)
        p.setPen(QColor("#e8ffe9"))
        p.drawText(rest, Qt.TextWordWrap, shown)
        p.end()


class PreflightPanel(QFrame):
    """The dashboard. run(results) animates them; finished() fires when it's done."""
    finished = Signal()
    go_to = Signal(int)                    # a stage that fixes a problem
    FILL_MS = 420
    TICK_MS = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("preflight")
        self.setStyleSheet(
            "#preflight { background: #070b08; border: 1px solid #1f3a26; border-radius: 10px; }"
            "#preflight QLabel { background: transparent; color: #b9f5c0; }"
            "#preflight QLabel#pfTitle { color: #39ff14; letter-spacing: 3px; }"
            "#preflight QLabel#pfNum { color: #4d7a57; }"
            "#preflight QPushButton { color: #b9f5c0; background: #0e1a11; "
            "border: 1px solid #2f6b3c; border-radius: 4px; padding: 3px 10px; }"
            "#preflight QPushButton:hover { border-color: #39ff14; }")
        mono = QFont("monospace")
        mono.setStyleHint(QFont.Monospace)
        mono.setBold(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)
        title = QLabel("PRE-FLIGHT CHECK")
        title.setObjectName("pfTitle")
        tf = QFont(mono)
        tf.setPointSizeF(tf.pointSizeF() * 1.3 if tf.pointSizeF() > 0 else 13)
        title.setFont(tf)
        glow(title, NEON[GO], 14)
        lay.addWidget(title)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(2, 1)
        self.rows = []
        for i, check in enumerate(CHECKS):
            num = QLabel(f"{i + 1:02d}")
            num.setObjectName("pfNum")
            num.setFont(mono)
            name = QLabel(check.title.upper())
            name.setFont(mono)
            bar = CheckBar()
            word = QLabel("")
            word.setFont(mono)
            word.setMinimumWidth(110)
            grid.addWidget(num, i, 0)
            grid.addWidget(name, i, 1)
            grid.addWidget(bar, i, 2)
            grid.addWidget(word, i, 3)
            self.rows.append((name, bar, word))
        lay.addLayout(grid)
        end = QHBoxLayout()
        self.mark = NeonMark()
        self.mark.hide()
        self.verdict = QLabel("")
        vf = QFont(mono)
        vf.setPointSizeF((vf.pointSizeF() if vf.pointSizeF() > 0 else 10) * 2.0)
        self.verdict.setFont(vf)
        self.verdict.setWordWrap(True)
        end.addWidget(self.mark)
        end.addWidget(self.verdict, 1)
        lay.addLayout(end)
        self.problems = QVBoxLayout()
        lay.addLayout(self.problems)
        self.results = []
        self.step = 0
        self.fill = 0.0
        self.mark_progress = 0.0
        self.dots = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.running = False
        self.here = 5                            # the Build stage's own number (0-based)

    # --- running -------------------------------------------------------------
    def reset(self) -> None:
        self.timer.stop()
        self.running = False
        for name, bar, word in self.rows:
            bar.set(0.0, NEON["idle"])
            bar.setGraphicsEffect(None)
            word.setText("")
            word.setToolTip("")
            name.setToolTip("")
        self.mark.hide()
        self.verdict.setText("")
        self.verdict.setGraphicsEffect(None)
        while self.problems.count():
            w = self.problems.takeAt(0).widget()
            if w is not None:
                w.hide()                         # gone now, not when Qt gets round to it
                w.deleteLater()

    def run(self, results: list) -> None:
        self.reset()
        self.results = results
        self.step, self.fill = 0, 0.0
        if not ANIMATE:
            for i in range(len(results)):
                self._light(i, 1.0)
            self._finish(1.0)
            return
        self.running = True
        self.timer.start(self.TICK_MS)

    def _light(self, i: int, fraction: float) -> None:
        check, status, message = self.results[i]
        name, bar, word = self.rows[i]
        if fraction < 1.0:
            bar.set(fraction, NEON["busy"])
            self.dots = (self.dots + 1) % 24
            word.setText("CHECKING" + "." * (1 + self.dots // 8))
            word.setStyleSheet(f"color: {NEON['busy']};")
            return
        bar.set(1.0, NEON[status])
        glow(bar, NEON[status], 16)
        word.setText(WORDS[status])
        word.setStyleSheet(f"color: {NEON[status]};")
        word.setToolTip(message)
        name.setToolTip(message)
        bar.setToolTip(message)

    def _tick(self) -> None:
        if self.step < len(self.results):
            self.fill += self.TICK_MS / self.FILL_MS
            if self.fill >= 1.0:
                self._light(self.step, 1.0)
                self.step += 1
                self.fill = -0.25            # a short pause before the next line
            elif self.fill > 0:
                self._light(self.step, self.fill)
            return
        self.mark_progress = min(1.0, self.mark_progress + self.TICK_MS / 500)
        self._finish(self.mark_progress)
        if self.mark_progress >= 1.0:
            self.timer.stop()
            self.running = False
            self.mark_progress = 0.0
            self.finished.emit()

    @property
    def failures(self) -> list:
        return [(c, m) for c, st, m in self.results if st == FAIL]

    @property
    def cautions(self) -> list:
        return [(c, m) for c, st, m in self.results if st == CAUTION]

    @property
    def ready(self) -> bool:
        return bool(self.results) and not self.failures and not self.running

    def _finish(self, progress: float) -> None:
        fails = self.failures
        kind = FAIL if fails else GO
        self.mark.show()
        self.mark.show_mark(kind, progress)
        if progress < 1.0:
            return
        glow(self.mark, NEON[kind], 30)
        if fails:
            self.verdict.setText(f"{len(fails)} PROBLEM{'S' if len(fails) > 1 else ''} TO FIX")
        else:
            self.verdict.setText("READY TO SHIP!")
        self.verdict.setStyleSheet(f"color: {NEON[kind]};")
        glow(self.verdict, NEON[kind], 24)
        for check, message in fails + self.cautions:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            status = FAIL if (check, message) in fails else CAUTION
            text = QLabel(f"<b>{check.title}:</b> {message}")
            text.setWordWrap(True)
            text.setStyleSheet(f"color: {NEON[status]};")
            rl.addWidget(text, 1)
            if check.stage != self.here:         # no "go to" for the stage you're on
                btn = QPushButton(f"Go to stage {check.stage + 1}")
                btn.clicked.connect(lambda _=False, st=check.stage: self.go_to.emit(st))
                rl.addWidget(btn)
            self.problems.addWidget(row)
        if not ANIMATE:
            self.finished.emit()


# --------------------------------------------------------------------------
# Stage 6: Build
# --------------------------------------------------------------------------

class BuildStage(Stage):
    title = "Build"
    markers = {"details": "display_name", "mp": "mp_mod_optional", "dest": "", "where": "",
               "preflight": ""}
    go_to = Signal(int)

    def build(self) -> None:
        spec = self.project.spec
        details = QWidget()
        dl = QGridLayout(details)
        dl.setContentsMargins(0, 0, 0, 0)
        self.title_edit = QLineEdit(spec.mod_name)
        self.version_edit = QLineEdit(spec.version)
        self.version_edit.setMaximumWidth(90)
        self.desc_edit = QPlainTextEdit(spec.description)
        self.desc_edit.setFixedHeight(74)
        self.desc_edit.setPlaceholderText("A few lines for the Mod Manager's info panel.")
        dl.addWidget(QLabel("Mod title"), 0, 0)
        dl.addWidget(self.title_edit, 0, 1)
        dl.addWidget(QLabel("Version"), 1, 0)
        dl.addWidget(self.version_edit, 1, 1)
        dl.addWidget(QLabel("Description"), 2, 0, Qt.AlignTop)
        dl.addWidget(self.desc_edit, 2, 1)
        self.mp_box = QCheckBox("Yes, optional")
        self.mp_box.setChecked(spec.multiplayer_optional)

        self.dest = ChoiceDiamond("dest", "Where should it go?",
                                  [("game", "My game's mod folder"),
                                   ("other", "A folder I choose")],
                                  TIPS["dest"]["why"], TIPS["dest"]["flyout"])
        self.dest.chosen.connect(self.dest_chosen)
        where = QWidget()
        wl = QVBoxLayout(where)
        wl.setContentsMargins(0, 0, 0, 0)
        self.folder_label = QLabel("")
        self.folder_label.setWordWrap(True)
        self.change_btn = QPushButton("Change folder…")
        self.change_btn.clicked.connect(self.pick_folder)
        self.file_edit = QLineEdit(self.project.build.get("file", ""))
        self.handbuilt_box = QCheckBox("Also save the hand-built folder")
        self.handbuilt_box.setToolTip("The same mod as plain folders and files, saved in "
                                      "Documents/Mod Tutor/hand-built (not in the mod folder, "
                                      "so the game doesn't load it twice).")
        self.handbuilt_box.setChecked(bool(self.project.build.get("handbuilt")))
        wl.addWidget(self.folder_label)
        wl.addWidget(self.change_btn, 0, Qt.AlignLeft)
        row = QHBoxLayout()
        row.addWidget(QLabel("File name"))
        row.addWidget(self.file_edit, 1)
        wl.addLayout(row)
        wl.addWidget(self.handbuilt_box)

        self.flow.add(Bubble("details", "Mod Manager details", details,
                             "Shown in the Mod Manager. The title starts as your paint job's "
                             "name.", TIPS["details"]["flyout"], width=320))
        self.flow.add(Diamond("mp", "Optional in multiplayer?", self.mp_box, TIPS["mp"]["why"],
                              TIPS["mp"]["flyout"]))
        self.flow.add(self.dest)
        self.flow.add(Bubble("where", "Folder and file", where, "", TIPS["where"]["flyout"],
                             width=320))

        # The dashboard sits beside the flowchart.
        dash = QWidget()
        dv = QVBoxLayout(dash)
        dv.setContentsMargins(8, 8, 8, 8)
        self.panel = PreflightPanel()
        self.panel.finished.connect(self.preflight_done)
        self.panel.go_to.connect(self.go_to.emit)
        buttons = QHBoxLayout()
        self.again_btn = QPushButton("Run pre-flight again")
        self.again_btn.clicked.connect(self.run_preflight)
        self.build_btn = QPushButton("Build mod")
        self.build_btn.setEnabled(False)
        self.build_btn.setMinimumHeight(38)
        self.build_btn.clicked.connect(self.build_mod)
        buttons.addWidget(self.again_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.build_btn)
        self.result_label = QLabel("")
        self.result_label.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["What was written", "Why"])
        self.tree.setColumnWidth(0, 300)
        self.tree.hide()
        after = QHBoxLayout()
        self.open_btn = QPushButton("Open folder")
        self.open_btn.clicked.connect(self.open_folder)
        self.save_btn = QPushButton("Save project too")
        after.addWidget(self.open_btn)
        after.addWidget(self.save_btn)
        after.addStretch(1)
        self.after = QWidget()
        self.after.setLayout(after)
        self.after.hide()
        dv.addWidget(self.panel)
        dv.addLayout(buttons)
        dv.addWidget(self.result_label)
        dv.addWidget(self.tree, 1)
        dv.addWidget(self.after)
        self.dashboard = dash
        self.chalk = Chalkboard(dash)          # slides up over the dashboard
        self.last_built = ""
        self.ask_replace = self._ask_replace

        for w in (self.title_edit, self.version_edit, self.file_edit):
            w.textChanged.connect(self.refresh)
        self.desc_edit.textChanged.connect(self.refresh)
        self.mp_box.toggled.connect(self.refresh)
        self.handbuilt_box.toggled.connect(self.refresh)
        self.dest.choose(self.project.build.get("dest") or "game")

    def top_area(self) -> QWidget:
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.top)
        split.addWidget(self.dashboard)
        split.setSizes([700, 520])
        return split

    # --- where it goes -----------------------------------------------------------
    def game_folder(self) -> str:
        found = game_mod_folders(self.project.game)
        return found[0] if found else ""

    def folder(self) -> str:
        if self.project.build.get("dest") == "other":
            return self.project.build.get("folder", "")
        return self.game_folder()

    def file_name(self) -> str:
        name = self.file_edit.text().strip()
        return name or f"{self.project.spec.id or 'paintjob'}.scs"

    def dest_chosen(self, value: str) -> None:
        self.project.build["dest"] = value or "game"
        self.refresh()
        if value == "other" and not self.project.build.get("folder") and self.isVisible():
            self.pick_folder()                    # no folder yet: ask for one straight away

    def pick_folder(self) -> None:
        start = self.project.build.get("folder") or start_folder("build") or self.game_folder()
        path = QFileDialog.getExistingDirectory(self, "Where should the mod go?", start)
        if path:
            remember_folder("build", path)
            self.project.build["folder"] = path
            self.dest.choose("other")
            self.refresh()

    # --- the live file and the labels -------------------------------------------------
    def shown(self) -> None:
        game = GAME_SHORT.get(self.project.game, "game")
        self.dest.buttons["game"].setText(f"My {game} mod folder")
        self.dest.buttons["game"].adjustSize()
        if not self.title_edit.placeholderText() or self.project.spec.name:
            self.title_edit.setPlaceholderText(self.project.spec.name or "Your mod's title")
        super().shown()
        self.run_preflight()

    def refresh(self) -> None:
        if not hasattr(self, "panel"):
            return super().refresh()
        spec = self.project.spec
        spec.mod_name = self.title_edit.text().strip()
        spec.version = self.version_edit.text().strip()
        spec.description = self.desc_edit.toPlainText().strip()
        spec.multiplayer_optional = self.mp_box.isChecked()
        self.project.build["file"] = self.file_edit.text().strip()
        self.project.build["handbuilt"] = self.handbuilt_box.isChecked()
        folder = self.folder()
        other = self.project.build.get("dest") == "other"
        self.change_btn.setText("Change folder…" if other else "Choose another folder…")
        self.folder_label.setText(f"<b>Goes to:</b> {folder or 'no folder chosen yet'}")
        self.file_edit.setPlaceholderText(f"{spec.id or 'paintjob'}.scs")
        super().refresh()
        s = self.project.preview_spec()
        text = manifest_text(s) + ("\n// ---- /mod_description.txt (the info panel text) ----\n"
                                   + ((spec.description or spec.name) or "<name>") + "\n")
        self.live.show_file("/manifest.sii", text, self.markers.get(self.current, ""))
        if getattr(self.panel, "results", None) and not self.panel.running:
            self.build_btn.setEnabled(False)          # answers changed: check again first
            self.build_btn.setText("Run pre-flight first")

    # --- pre-flight -----------------------------------------------------------------
    def context(self) -> Context:
        p = self.project
        return Context(spec=p.spec, game=p.game, profile=p.profile, finish=p.finish,
                       folder=self.folder(), file_name=self.file_name())

    def run_preflight(self) -> None:
        self.build_btn.setEnabled(False)
        self.build_btn.setText("Checking…")
        self.tree.hide()
        self.after.hide()
        self.result_label.setText("")
        if not self.chalk.isHidden():
            self.chalk.dismiss()
        self.panel.run(run_all(self.context()))

    def preflight_done(self) -> None:
        ready = self.panel.ready
        self.build_btn.setEnabled(ready)
        self.build_btn.setText("Build mod" if ready else "Fix the problems first")
        if ready:
            glow(self.build_btn, NEON[GO], 22)
        else:
            self.build_btn.setGraphicsEffect(None)
            check, message = self.panel.failures[0]
            where = ("right here on this stage" if check.stage == self.panel.here
                     else f"in stage {check.stage + 1}")
            self.chalk.teach(f"Teaching moment: {check.title}",
                             f"{check.lesson}\n\nHere: {message}\n\n"
                             f"Fix it {where}, then run the pre-flight again.")

    # --- build ------------------------------------------------------------------------
    def _ask_replace(self, path: str) -> bool:
        answer = QMessageBox.question(self, "Replace it?",
                                      f"{os.path.basename(path)} is already there. Replace it "
                                      f"with this build?")
        return answer == QMessageBox.Yes

    def handbuilt_folder(self) -> str:
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or \
            os.path.expanduser("~")
        return os.path.join(docs, "Mod Tutor", "hand-built", self.project.spec.id or "paintjob")

    def build_mod(self) -> bool:
        if not self.panel.ready:
            return False
        target = os.path.join(self.folder(), self.file_name())
        if os.path.exists(target) and not self.ask_replace(target):
            return False
        try:
            result = build_paintjob(self.project.spec, self.project.profile)
            result.write_scs(target)
            extra = ""
            if self.handbuilt_box.isChecked():
                hb = self.handbuilt_folder()
                result.write_folder(hb)
                extra = f"<br>The hand-built folder is in {hb}."
        except (BuildError, OSError, ValueError) as exc:
            self.result_label.setText(f"<b style='color:{NEON[FAIL]}'>Build stopped:</b> "
                                      f"{exc}")
            self.chalk.teach("Teaching moment: the build stopped",
                             f"Mod Tutor stops rather than write a broken mod, and it always "
                             f"says why.\n\nWhat happened: {exc}")
            return False
        self.last_built = target
        self.tree.clear()
        folders = {}
        for f in result.files:
            parts = f.path.strip("/").split("/")
            parent = None
            for depth, part in enumerate(parts[:-1]):
                key = "/".join(parts[:depth + 1])
                if key not in folders:
                    item = QTreeWidgetItem([part + "/", ""])
                    (parent.addChild(item) if parent else self.tree.addTopLevelItem(item))
                    folders[key] = item
                parent = folders[key]
            leaf = QTreeWidgetItem([parts[-1], f.why])
            leaf.setToolTip(1, f.why)
            (parent.addChild(leaf) if parent else self.tree.addTopLevelItem(leaf))
        self.tree.expandAll()
        self.tree.show()
        notes = "".join(f"<br>• {n}" for n in result.notes)
        unsaved = ("<br><i>Tip: save the project too, so you can change this paint job "
                   "later.</i>" if not self.project.path else "")
        self.result_label.setText(f"<b style='color:{NEON[GO]}'>Built:</b> {target}"
                                  f"{extra}{notes}{unsaved}")
        self.after.show()
        self.build_btn.setText("Built! Build again")
        return True

    def open_folder(self) -> None:
        if self.last_built:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.last_built)))

    def check(self) -> str:
        return ""

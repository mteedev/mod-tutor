"""
flow.py - the flowchart pieces: bubbles (inputs), diamonds (decisions) and arrows.

Everything sits on a QGraphicsScene and flows left to right. Bubbles are real
Qt widgets placed on the scene, so typing, tab order and copy/paste all work
the normal way.

    view = FlowView()
    view.add(Bubble("id", "ID", editor=QLineEdit(), rule="lowercase..."))
    view.add(Diamond("lock_base", "Lock it?", why="...", choice=QCheckBox("Lock")))
    view.layout_flow()
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QFrame, QGraphicsItem, QGraphicsObject, QGraphicsPathItem,
                               QGraphicsProxyWidget, QGraphicsScene, QGraphicsView,
                               QHBoxLayout, QLabel, QVBoxLayout, QWidget)

from modtutor.ui.theme import ARROW_COLOR, ERROR_COLOR  # noqa: F401  (ERROR_COLOR re-exported)

GAP = 56            # space between nodes, where the arrows go


class _FocusWatcher(QObject):
    """Tells the owner when any of its child widgets gets keyboard focus."""

    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def eventFilter(self, obj, event):
        if event.type() == QEvent.FocusIn:
            self._callback()
        return False


def info_badge(flyout_html: str) -> QLabel:
    badge = QLabel("ⓘ")
    badge.setObjectName("infoBadge")
    badge.setToolTip(flyout_html)
    badge.setCursor(Qt.WhatsThisCursor)
    badge.setAccessibleName("More about this")
    return badge


class Bubble(QFrame):
    """An input bubble: title, the input itself, the rule in bold, and room for an error."""
    focused = Signal(str)

    def __init__(self, key: str, title: str, editor: QWidget, rule: str = "",
                 flyout: str = "", width: int = 220, parent=None):
        super().__init__(parent)
        self.key = key
        self.editor = editor
        self.setObjectName("bubble")
        self.setProperty("state", "normal")
        self.setFixedWidth(width)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(title)
        self.title.setObjectName("bubbleTitle")
        top.addWidget(self.title)
        top.addStretch(1)
        if flyout:
            self.badge = info_badge(flyout)
            top.addWidget(self.badge)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(6)
        lay.addLayout(top)
        lay.addWidget(editor)
        self.rule = QLabel(rule)
        self.rule.setObjectName("bubbleRule")
        self.rule.setWordWrap(True)
        self.rule.setVisible(bool(rule))
        lay.addWidget(self.rule)
        self.error = QLabel("")
        self.error.setObjectName("bubbleError")
        self.error.setWordWrap(True)
        self.error.hide()
        lay.addWidget(self.error)
        self._watch = _FocusWatcher(lambda: self.focused.emit(self.key))
        editor.installEventFilter(self._watch)
        for child in editor.findChildren(QWidget):
            child.installEventFilter(self._watch)

    def set_error(self, message: str) -> None:
        self.error.setText(message)
        self.error.setVisible(bool(message))
        self.setProperty("state", "error" if message else "normal")
        self.style().unpolish(self)
        self.style().polish(self)
        self.fit_height()

    def fit_height(self) -> None:
        """Grow or shrink to fit wrapped text (the rule and any error)."""
        lay = self.layout()
        lay.activate()
        # Wrapped text needs height-for-width; lists and buttons need the size hint.
        # Either can come back short on its own, so take the larger.
        h = max(lay.totalHeightForWidth(self.width()), lay.totalSizeHint().height(),
                lay.totalMinimumSize().height())
        self.setFixedHeight(h)

    def set_active(self, active: bool) -> None:
        if self.property("state") == "error":
            return
        self.setProperty("state", "active" if active else "normal")
        self.style().unpolish(self)
        self.style().polish(self)


class Diamond(QGraphicsObject):
    """A decision: the question in a diamond, the choice under it, and the always-on 'why'."""
    focused = Signal(str)
    SIZE = 84

    def __init__(self, key: str, question: str, choice: QWidget, why: str, flyout: str = ""):
        super().__init__()
        self.key = key
        self.question = question
        self.choice = choice
        self.active = False
        self.setFlag(QGraphicsItem.ItemHasNoContents, False)
        holder = QWidget()
        holder.setObjectName("diamondNotes")
        holder.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(choice)
        if flyout:
            self.badge = info_badge(flyout)
            row.addWidget(self.badge)
        row.addStretch(1)
        lay.addLayout(row)
        self.why = QLabel(f"<b>Why:</b> {why}")
        self.why.setObjectName("diamondWhy")
        self.why.setWordWrap(True)
        self.why.setAlignment(Qt.AlignHCenter)
        self.why.setFixedWidth(190)
        lay.addWidget(self.why)
        self.notes = QGraphicsProxyWidget(self)
        self.notes.setWidget(holder)
        holder.adjustSize()
        self.notes.setPos(self.SIZE / 2 - holder.width() / 2, self.SIZE + 8)
        self._watch = _FocusWatcher(lambda: self.focused.emit(self.key))
        choice.installEventFilter(self._watch)
        for child in choice.findChildren(QWidget):
            child.installEventFilter(self._watch)

    def width(self) -> float:
        return max(self.SIZE, self.notes.size().width())

    def boundingRect(self):
        r = self.notes.mapRectToParent(self.notes.boundingRect())
        return r.united(r.__class__(0, 0, self.SIZE, self.SIZE)).adjusted(-2, -2, 2, 2)

    def paint(self, painter: QPainter, option, widget=None):
        pal = self.scene().palette() if self.scene() else None
        s = self.SIZE
        poly = QPolygonF([QPointF(s / 2, 0), QPointF(s, s / 2), QPointF(s / 2, s), QPointF(0, s / 2)])
        painter.setRenderHint(QPainter.Antialiasing)
        accent = pal.highlight().color() if pal else QColor("#378add")
        fill = QColor("#ef9f27")
        fill.setAlpha(50)
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(accent if self.active else QColor("#ba7517"), 2 if self.active else 1))
        painter.drawPolygon(poly)
        painter.setPen(pal.text().color() if pal else QColor("black"))
        painter.drawText(poly.boundingRect().adjusted(8, 8, -8, -8),
                         Qt.AlignCenter | Qt.TextWordWrap, self.question)

    def set_active(self, active: bool) -> None:
        self.active = active
        self.update()


class Arrow(QGraphicsPathItem):
    def __init__(self, start: QPointF, end: QPointF, color: QColor):
        path = QPainterPath(start)
        path.lineTo(end)
        head = 7
        path.moveTo(end)
        path.lineTo(end.x() - head, end.y() - head / 1.6)
        path.moveTo(end)
        path.lineTo(end.x() - head, end.y() + head / 1.6)
        super().__init__(path)
        self.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))


class FlowView(QGraphicsView):
    """Holds the nodes of one stage and lays them out left to right with arrows."""
    focused = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setFrameShape(QFrame.NoFrame)
        self.nodes = []            # (key, scene item)
        self.arrows = []

    def add(self, node) -> None:
        if isinstance(node, QWidget):
            item = self.scene().addWidget(node)
            node.setAutoFillBackground(False)
            item.setAutoFillBackground(False)
        else:
            self.scene().addItem(node)
            item = node
        node.focused.connect(self._on_focus)
        self.nodes.append((node.key, node, item))

    def node(self, key: str):
        return next(n for k, n, _ in self.nodes if k == key)

    def _on_focus(self, key: str) -> None:
        for k, node, _ in self.nodes:
            node.set_active(k == key)
        self.focused.emit(key)

    def layout_flow(self) -> None:
        for a in self.arrows:
            self.scene().removeItem(a)
        self.arrows.clear()
        top = 24.0
        x, mid = 24.0, top + 46          # arrows line up with the input row
        prev_right = None
        color = QColor(ARROW_COLOR)
        for _, node, item in self.nodes:
            if isinstance(node, Diamond):
                item.setPos(x, mid - Diamond.SIZE / 2)
                left, right, width = x, x + Diamond.SIZE, Diamond.SIZE
                notes_w = node.notes.size().width()
                node.notes.setPos(Diamond.SIZE / 2 - notes_w / 2, Diamond.SIZE + 8)
            else:
                node.fit_height()
                item.resize(node.size())
                item.setPos(x, top)
                left, right, width = x, x + node.width(), node.width()
            if prev_right is not None:
                arrow = Arrow(QPointF(prev_right + 8, mid), QPointF(left - 8, mid), color)
                self.scene().addItem(arrow)
                self.arrows.append(arrow)
            prev_right = right
            x = right + GAP
        self.scene().setSceneRect(self.scene().itemsBoundingRect().adjusted(-16, -16, 16, 16))

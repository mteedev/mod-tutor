"""
flow.py - the flowchart pieces: bubbles (inputs), diamonds (decisions) and arrows.

Everything sits on a QGraphicsScene and flows left to right. Bubbles are real
Qt widgets placed on the scene, so typing, tab order and copy/paste all work
the normal way.

    view = FlowView()
    view.add(Bubble("id", "ID", editor=QLineEdit(), rule="lowercase..."))
    view.add(Diamond("altuv", "Alternate UV?", why="...", choice=QCheckBox("Yes")))
    view.add(ChoiceDiamond("finish", "What finish?",
                           [("plain", "Plain"), ("metallic", "Metallic")], why="..."))
    view.layout_flow()

Diamond is a yes/no question. ChoiceDiamond is the standard for any pick of three
or more: one labeled arrow per road, the chosen road lights up, the others dim
but stay visible.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGraphicsItem, QGraphicsObject,
                               QGraphicsPathItem, QGraphicsProxyWidget, QGraphicsScene,
                               QGraphicsView, QHBoxLayout, QLabel, QRadioButton, QVBoxLayout,
                               QWidget)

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


def scale_to_font(app) -> None:
    """Grow the diamonds on desktops with bigger fonts, so their questions stay readable."""
    from PySide6.QtGui import QFontMetrics
    line = QFontMetrics(app.font()).height()
    size = max(84, round(line * 5))
    Diamond.SIZE = ChoiceDiamond.SIZE = size
    ChoiceDiamond.SPACING = max(46, round(line * 2.6))


def draw_fitted(painter: QPainter, size: float, text: str) -> None:
    """Write a diamond's question inside it, shrinking the font until it fits. People's
    desktops use different font sizes, so the text can't assume one size."""
    w, h = size * 0.74, size * 0.58           # the part of a diamond that holds text well
    box = QRectF((size - w) / 2, (size - h) / 2, w, h)
    font = painter.font()
    pt = font.pointSizeF() if font.pointSizeF() > 0 else 10.0
    flags = Qt.AlignCenter | Qt.TextWordWrap
    while pt > 6:
        font.setPointSizeF(pt)
        painter.setFont(font)
        need = painter.boundingRect(box, flags, text)
        if need.width() <= w + 0.5 and need.height() <= h + 0.5:
            break
        pt -= 0.5
    painter.drawText(box, flags, text)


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
        draw_fitted(painter, s, self.question)

    def set_active(self, active: bool) -> None:
        self.active = active
        self.update()


def arrow_path(start: QPointF, end: QPointF, head: float = 7) -> QPainterPath:
    """A left-to-right arrow. If the ends are at different heights it bends twice
    (across, up or down, across), like a hand-drawn flowchart."""
    path = QPainterPath(start)
    if abs(start.y() - end.y()) > 0.5:
        bend = start.x() + 18 if end.x() - start.x() > 36 else (start.x() + end.x()) / 2
        path.lineTo(bend, start.y())
        path.lineTo(bend, end.y())
    path.lineTo(end)
    path.moveTo(end)
    path.lineTo(end.x() - head, end.y() - head / 1.6)
    path.moveTo(end)
    path.lineTo(end.x() - head, end.y() + head / 1.6)
    return path


class ChoiceDiamond(QGraphicsObject):
    """A decision with three or more roads. Each road is a labeled arrow out of the
    diamond. Nothing is picked at first; the picked road lights up and the others dim
    but stay visible, so people can see the roads they didn't take."""
    focused = Signal(str)
    chosen = Signal(str)
    SIZE = 84
    BRANCH = 64          # length of the road arrows
    SPACING = 46         # distance between roads

    def __init__(self, key: str, question: str, options: list, why: str, flyout: str = ""):
        super().__init__()
        self.key = key
        self.question = question
        self.active = False
        self.value = ""
        self.setFlag(QGraphicsItem.ItemHasNoContents, False)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        self.roads = {}                  # value -> proxy holding its radio button
        self._watch = _FocusWatcher(lambda: self.focused.emit(self.key))
        n = len(options)
        cy = self.SIZE / 2
        for i, (value, label) in enumerate(options):
            btn = QRadioButton(label)
            btn.setProperty("value", value)
            btn.setObjectName("road")
            btn.setAttribute(Qt.WA_TranslucentBackground)
            btn.installEventFilter(self._watch)
            self.group.addButton(btn)
            btn.toggled.connect(lambda on, v=value: on and self._pick(v))
            proxy = QGraphicsProxyWidget(self)
            proxy.setWidget(btn)
            btn.adjustSize()
            y = cy + (i - (n - 1) / 2) * self.SPACING
            proxy.setPos(self.SIZE + self.BRANCH, y - btn.height() / 2)
            self.buttons[value] = btn
            self.roads[value] = proxy
        holder = QWidget()
        holder.setObjectName("diamondNotes")
        holder.setAttribute(Qt.WA_TranslucentBackground)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        self.why = QLabel(f"<b>Why:</b> {why}")
        self.why.setObjectName("diamondWhy")
        self.why.setWordWrap(True)
        self.why.setFixedWidth(230)
        row.addWidget(self.why)
        if flyout:
            self.badge = info_badge(flyout)
            row.addWidget(self.badge, 0, Qt.AlignTop)
        self.notes = QGraphicsProxyWidget(self)
        self.notes.setWidget(holder)
        holder.adjustSize()
        lowest = max(p.pos().y() + p.size().height() for p in self.roads.values())
        self.notes.setPos(0, max(self.SIZE, lowest) + 10)

    def road_y(self, value: str) -> float:
        """Local height of a road's arrow, so the flow can carry on from it."""
        p = self.roads[value]
        return p.pos().y() + p.size().height() / 2

    def exit_y(self):
        return self.road_y(self.value) if self.value else None

    def width(self) -> float:
        roads = max(p.pos().x() + p.size().width() for p in self.roads.values())
        return max(roads, self.notes.size().width())

    def choose(self, value: str) -> None:
        """Pick a road from code ("" clears it)."""
        if not value:
            self.group.setExclusive(False)
            for b in self.buttons.values():
                b.setChecked(False)
            self.group.setExclusive(True)
            self._pick("")
        else:
            self.buttons[value].setChecked(True)

    def _pick(self, value: str) -> None:
        self.value = value
        for v, proxy in self.roads.items():
            proxy.setOpacity(1.0 if not value or v == value else 0.45)
        self.update()
        self.focused.emit(self.key)
        self.chosen.emit(value)

    def boundingRect(self):
        r = QRectF(0, 0, self.SIZE + self.BRANCH, self.SIZE)
        return r.united(self.childrenBoundingRect()).adjusted(-4, -4, 4, 4)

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
        draw_fitted(painter, s, self.question)
        painter.setBrush(Qt.NoBrush)
        for value in self.roads:
            start = QPointF(s, s / 2)
            end = QPointF(s + self.BRANCH - 6, self.road_y(value))
            if self.value == value:
                color, width = QColor(accent), 2.5
            else:
                color, width = QColor(ARROW_COLOR), 2
                if self.value:
                    color.setAlpha(90)
            painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
            painter.drawPath(arrow_path(start, end))

    def set_active(self, active: bool) -> None:
        self.active = active
        self.update()


class Arrow(QGraphicsPathItem):
    def __init__(self, start: QPointF, end: QPointF, color: QColor):
        super().__init__(arrow_path(start, end))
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

    def set_shown(self, key: str, shown: bool) -> None:
        """Show or hide a node; hidden nodes take no room and get no arrows."""
        for k, node, item in self.nodes:
            if k == key:
                item.setVisible(shown)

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
        prev_right, prev_y = None, mid
        color = QColor(ARROW_COLOR)
        for _, node, item in self.nodes:
            if not item.isVisible():
                continue
            exit_y = mid
            exit_x = None
            if isinstance(node, ChoiceDiamond):
                item.setPos(x, mid - ChoiceDiamond.SIZE / 2)
                left, right = x, x + node.width()
                local = node.exit_y()
                exit_y = None if local is None else mid - ChoiceDiamond.SIZE / 2 + local
            elif isinstance(node, Diamond):
                # The notes under a diamond are wider than the diamond: keep room for them,
                # so two diamonds side by side don't print over each other.
                notes_w = node.notes.size().width()
                pad = max(0.0, (notes_w - Diamond.SIZE) / 2)
                item.setPos(x + pad, mid - Diamond.SIZE / 2)
                left, right = x + pad, x + pad + Diamond.SIZE
                node.notes.setPos(Diamond.SIZE / 2 - notes_w / 2, Diamond.SIZE + 8)
                exit_x = right
                right = x + 2 * pad + Diamond.SIZE
            else:
                node.fit_height()
                item.resize(node.size())
                item.setPos(x, top)
                left, right, width = x, x + node.width(), node.width()
            if prev_right is not None:
                arrow = Arrow(QPointF(prev_right + 8, prev_y), QPointF(left - 8, mid), color)
                self.scene().addItem(arrow)
                self.arrows.append(arrow)
            # A choice with no road picked yet has no way out, so nothing gets an arrow from it.
            prev_right = (exit_x if exit_x is not None else right) if exit_y is not None else None
            prev_y = exit_y if exit_y is not None else mid
            x = right + GAP
        self.scene().setSceneRect(self.scene().itemsBoundingRect().adjusted(-16, -16, 16, 16))

"""
livefile.py - the hand-built file, shown live under the flowchart.

The text always comes from the same functions the builder uses, so what you
see here is exactly what gets written. The line that belongs to the bubble
you're in is highlighted.
"""
from PySide6.QtGui import QColor, QFontDatabase, QTextCursor, QTextFormat
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QTextEdit, QVBoxLayout, QWidget


class LiveFile(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = QLabel("")
        self.path.setObjectName("liveFilePath")
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.text.setAccessibleName("Hand-built file")
        self.text.setTabStopDistance(4 * self.text.fontMetrics().horizontalAdvance(" "))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.path)
        lay.addWidget(self.text)
        self.highlighted = ""        # text of the highlighted line, for tests and screen readers

    def show_file(self, path: str, content: str, marker: str = "") -> None:
        self.path.setText(f"Hand-built: {path}")
        if self.text.toPlainText() != content:
            self.text.setPlainText(content)
        self.highlight(marker)

    def highlight(self, marker: str) -> None:
        """Highlight the first line containing `marker` (nothing if empty or not found)."""
        self.highlighted = ""
        selections = []
        if marker:
            doc = self.text.document()
            block = doc.begin()
            while block.isValid():
                if marker in block.text():
                    sel = QTextEdit.ExtraSelection()
                    color = QColor(self.palette().highlight().color())
                    color.setAlpha(70)
                    sel.format.setBackground(color)
                    sel.format.setProperty(QTextFormat.FullWidthSelection, True)
                    sel.cursor = QTextCursor(block)
                    selections.append(sel)
                    self.highlighted = block.text()
                    self.text.setTextCursor(QTextCursor(block))
                    self.text.ensureCursorVisible()
                    break
                block = block.next()
        self.text.setExtraSelections(selections)

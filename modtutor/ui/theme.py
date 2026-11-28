"""
theme.py - light, dark, or follow the system. The choice is saved with QSettings.

"System" follows the desktop's light/dark setting and switches live when it
changes. Light and Dark use Mod Tutor's own palettes, so they look the same on
Linux and Windows.
"""
from PySide6.QtCore import QEvent, QObject, QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

THEMES = ("system", "light", "dark")
# What each choice does, in plain words. The Settings menu shows these as tooltips
# and tools/export_docs.py prints them, so the app and the docs say the same thing.
THEME_HELP = {
    "system": "Follows your desktop's light or dark setting, and switches by itself when "
              "the desktop does.",
    "light": "Mod Tutor's own light colors, the same on Linux and Windows.",
    "dark": "Mod Tutor's own dark colors, the same on Linux and Windows.",
}
ERROR_COLOR = "#d23c3c"
ARROW_COLOR = "#8a8984"      # readable on light and dark backgrounds

# Mod Tutor's own line and field colors. Desktops (COSMIC, KDE, GNOME) may lay
# their own palette over ours, so nothing structural is drawn with palette(mid).
LINES = {False: {"line": "#b4b2a9", "field": "#ffffff", "field_text": "#1e1f22",
                 "field_line": "#9c9a92", "muted": "#6b6a65", "accent": "#378add"},
         True: {"line": "#6b6a65", "field": "#2c2d31", "field_text": "#e8e8e6",
                "field_line": "#7a7974", "muted": "#a0a09a", "accent": "#5a9fe6"}}


def build_style(dark: bool) -> str:
    c = LINES[dark]
    return f"""
#bubble {{ border: 2px solid {c['line']}; border-radius: 18px; background: palette(base); }}
#bubble[state="active"] {{ border: 2px solid {c['accent']}; }}
#bubble[state="error"] {{ border: 2px solid {ERROR_COLOR}; }}
#bubble QLineEdit {{ border: 1px solid {c['field_line']}; border-radius: 6px;
                    background: {c['field']}; color: {c['field_text']}; padding: 4px 6px;
                    selection-background-color: {c['accent']}; selection-color: #ffffff; }}
#bubble QLineEdit:focus {{ border: 1px solid {c['accent']}; }}
#bubbleTitle {{ color: {c['muted']}; }}
#bubbleRule {{ font-weight: bold; }}
#bubbleError {{ color: {ERROR_COLOR}; }}
#infoBadge {{ color: {c['accent']}; font-size: 15px; }}
#booster {{ padding: 8px 12px; border-top: 1px solid {c['line']}; }}
#stage[current="true"] {{ background: {c['accent']}; color: #ffffff;
                          border-radius: 6px; padding: 2px 8px; }}
#stage {{ padding: 2px 8px; color: {c['muted']}; }}
#gameButton {{ border: 2px solid {c['field_line']}; border-radius: 10px; padding: 6px 14px;
              font-weight: bold; }}
#gameButton:checked {{ background: {c['accent']}; color: #ffffff; border-color: {c['accent']}; }}
#bubble QListWidget {{ border: 1px solid {c['field_line']}; border-radius: 6px;
                      background: {c['field']}; color: {c['field_text']}; }}
#bubble QListWidget::indicator {{ width: 14px; height: 14px; border-radius: 3px;
                                 border: 1px solid {c['field_line']}; background: {c['field']}; }}
#bubble QListWidget::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; }}
#skinThumb {{ border: 1px dashed {c['field_line']}; border-radius: 6px; color: {c['muted']}; }}
#status[state="error"] {{ color: {ERROR_COLOR}; font-weight: bold; }}
#disclaimer {{ color: {c['muted']}; font-size: 11px; }}
"""


def settings() -> QSettings:
    """Mod Tutor's settings file (an .ini on every platform, so tests can redirect it)."""
    return QSettings(QSettings.IniFormat, QSettings.UserScope, "Nerdy Pappy", "Mod Tutor")


def settings_file_hint() -> dict:
    """Where settings() keeps its .ini, as people would type it on each system."""
    return {"linux": "~/.config/Nerdy Pappy/Mod Tutor.ini",
            "windows": "%APPDATA%\\Nerdy Pappy\\Mod Tutor.ini"}


def saved_theme() -> str:
    value = settings().value("theme", "system")
    return value if value in THEMES else "system"


def dark_palette() -> QPalette:
    p = QPalette()
    c = {QPalette.Window: "#1e1f22", QPalette.WindowText: "#e8e8e6",
         QPalette.Base: "#26272b", QPalette.AlternateBase: "#2c2d31",
         QPalette.Text: "#e8e8e6", QPalette.Button: "#2c2d31",
         QPalette.ButtonText: "#e8e8e6", QPalette.ToolTipBase: "#303136",
         QPalette.ToolTipText: "#e8e8e6", QPalette.Highlight: "#378add",
         QPalette.HighlightedText: "#ffffff", QPalette.Mid: "#5f5e5a",
         QPalette.PlaceholderText: "#a0a09a", QPalette.Link: "#85b7eb",
         QPalette.BrightText: "#ffffff", QPalette.Light: "#3a3b40",
         QPalette.Dark: "#141518", QPalette.Shadow: "#000000"}
    for role, hexcolor in c.items():
        p.setColor(role, QColor(hexcolor))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor("#7a7a76"))
    return p


def light_palette(app: QApplication) -> QPalette:
    p = app.style().standardPalette()
    p.setColor(QPalette.Highlight, QColor("#378add"))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    return p


def system_is_dark(app: QApplication) -> bool:
    """Go by the colors the desktop actually hands over, not its light/dark label
    (COSMIC, for one, can say "light" while giving dark colors)."""
    return app.palette().window().color().lightness() < 128


def _use(app: QApplication, dark: bool, own_palette: bool) -> None:
    if own_palette:
        app.setPalette(dark_palette() if dark else light_palette(app))
    app.setStyleSheet(build_style(dark))
    app.setProperty("modtutor_dark", dark)


class _SystemWatcher(QObject):
    """In System mode, re-check light/dark whenever the desktop changes its colors."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.busy = False

    def recheck(self):
        if self.busy or self.app.property("modtutor_theme") != "system":
            return
        dark = system_is_dark(self.app)
        if dark != self.app.property("modtutor_dark"):
            self.busy = True
            _use(self.app, dark, own_palette=False)
            self.busy = False

    def eventFilter(self, obj, event):
        if obj is self.app and event.type() == QEvent.ApplicationPaletteChange:
            self.recheck()
        return False


def apply_theme(app: QApplication, theme: str, save: bool = True) -> None:
    if theme not in THEMES:
        theme = "system"
    app.setStyle("Fusion")
    app.setProperty("modtutor_theme", theme)
    if theme == "system":
        app.setPalette(QPalette())          # back to the desktop's own colors
        _use(app, system_is_dark(app), own_palette=False)
    else:
        _use(app, theme == "dark", own_palette=True)
    if not app.property("modtutor_watching"):
        watcher = _SystemWatcher(app)
        app.installEventFilter(watcher)
        app.styleHints().colorSchemeChanged.connect(lambda _s: watcher.recheck())
        app.setProperty("modtutor_watching", True)
    if save:
        settings().setValue("theme", theme)


def is_dark(app: QApplication) -> bool:
    return bool(app.property("modtutor_dark"))

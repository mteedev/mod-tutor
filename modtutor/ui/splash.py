"""
splash.py - the start-up splash screen, the window icon, and Help > About.

If modtutor/art/splash.png exists (Nerdy Pappy's artwork), the splash shows it.
Until then Mod Tutor draws a simple one of its own: the icon, the long name, the
tagline, the version and the disclaimer.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QSplashScreen,
                               QVBoxLayout)

from modtutor import __version__

ART = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "art")
ICON = os.path.join(ART, "icon.png")
LOGO = os.path.join(ART, "logo.png")
SPLASH = os.path.join(ART, "splash.png")
LONG_NAME = "Professor Brower's Mod Tutor"
TAGLINE = "Easily create mods & learn while doing!"
DISCLAIMER = "Not an official SCS Software product."
SPLASH_SIZE = (640, 360)


def app_icon() -> QIcon:
    return QIcon(ICON) if os.path.isfile(ICON) else QIcon()


def splash_pixmap() -> QPixmap:
    """The artwork if it's there, otherwise a drawn stand-in."""
    if os.path.isfile(SPLASH):
        pix = QPixmap(SPLASH)
        if not pix.isNull():
            return pix.scaled(*SPLASH_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    w, h = SPLASH_SIZE
    pix = QPixmap(w, h)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    grad = QLinearGradient(0, 0, 0, h)
    grad.setColorAt(0, QColor("#0c1a33"))
    grad.setColorAt(1, QColor("#050a14"))
    p.fillRect(0, 0, w, h, grad)
    p.setPen(QColor(55, 138, 221, 60))
    for x in range(0, w, 32):                      # a faint blueprint grid
        p.drawLine(x, 0, x, h)
    for y in range(0, h, 32):
        p.drawLine(0, y, w, y)
    logo = QPixmap(LOGO) if os.path.isfile(LOGO) else QPixmap()
    if not logo.isNull():                          # the real logo, at its own size
        lw = min(logo.width(), w - 80)
        logo = logo.scaledToWidth(lw, Qt.SmoothTransformation)
        p.drawPixmap((w - logo.width()) // 2, 70, logo)
        top = 70 + logo.height() + 18
        small = QFont()
        small.setPointSize(13)
        p.setFont(small)
        p.setPen(QColor("#cfe3ff"))
        p.drawText(QRectF(0, top, w, 26), Qt.AlignHCenter, LONG_NAME)
        info_rect = QRectF(0, top + 30, w, 20)
        align = Qt.AlignHCenter
    else:
        if os.path.isfile(ICON):
            p.drawPixmap(40, 70, 150, 150, QPixmap(ICON))
        title = QFont()
        title.setPointSize(30)
        title.setBold(True)
        p.setFont(title)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(210, 80, 400, 50), Qt.AlignLeft | Qt.AlignVCenter, "Mod")
        tw = p.fontMetrics().horizontalAdvance("Mod ")
        p.setPen(QColor("#ffc21a"))
        p.drawText(QRectF(210 + tw, 80, 400, 50), Qt.AlignLeft | Qt.AlignVCenter, "Tutor")
        small = QFont()
        small.setPointSize(13)
        p.setFont(small)
        p.setPen(QColor("#cfe3ff"))
        p.drawText(QRectF(212, 130, 410, 26), Qt.AlignLeft, LONG_NAME)
        p.setPen(QColor("#5fb3ff"))
        p.drawText(QRectF(212, 160, 410, 26), Qt.AlignLeft, TAGLINE)
        info_rect = QRectF(212, 196, 410, 20)
        align = Qt.AlignLeft
    tiny = QFont()
    tiny.setPointSize(9)
    p.setFont(tiny)
    p.setPen(QColor("#8aa0bf"))
    p.drawText(info_rect, align,
               f"Version {__version__}  ·  Linux and Windows  ·  by Nerdy Pappy")
    p.drawText(QRectF(0, h - 30, w - 16, 20), Qt.AlignRight, DISCLAIMER)
    p.end()
    return pix


class Splash(QSplashScreen):
    def __init__(self):
        super().__init__(splash_pixmap())
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

    def say(self, message: str) -> None:
        self.showMessage(message, Qt.AlignLeft | Qt.AlignBottom, QColor("#cfe3ff"))


ABOUT_HTML = f"""
<div><i>{LONG_NAME}</i> &middot; version {__version__}</div>
<p>Build paint job mods for American Truck Simulator and Euro Truck Simulator 2,
and see how each one is made by hand as you go.</p>
<p><b>Made by</b> Nerdy Pappy (<a href="https://github.com/mteedev">github.com/mteedev</a>)<br>
<b>With the blessing of</b> Professor Mark Brower, whose teacher character appears in the
teaching moments.</p>
<p><b>License:</b> GNU General Public License, version 2. Mod Tutor is free software: you can
share and change it under those terms.<br>
<b>Also inside:</b> CityHash (Google, MIT licence); the fonts Bebas Neue, Pacifico and
Barlow (SIL Open Font License); Professor Brower's artwork (&copy; Mark Brower, used with
permission, not covered by the GPL). Full details are in the NOTICE file.</p>
<p><a href="https://modtutor.net">modtutor.net</a></p>
<p style="color:#888">{DISCLAIMER} American Truck Simulator, Euro Truck Simulator 2 and
SCS Software are trademarks of their owners.</p>
"""

GUIDE_HTML = """
<h3>Getting started</h3>
<p>Mod Tutor walks you through six stages. Each one is a small flowchart: <b>bubbles</b>
are things you fill in, <b>diamonds</b> are decisions, and every decision says <i>why</i>.
Under the flowchart, the <b>hand-built file</b> shows exactly what Mod Tutor will write.</p>
<ol>
<li><b>Truck:</b> pick the game, a stock or mod truck, and tick the cabs your template covers.</li>
<li><b>Skin:</b> choose your finished skin PNG (square: 1024, 2048 or 4096).</li>
<li><b>Name it:</b> ID, name, shop price, unlock level and author.</li>
<li><b>Paint:</b> Plain, Metallic or Color mask, and the colors players start with.</li>
<li><b>Icons:</b> use your own pictures, or let Mod Tutor make them; add text and stickers.</li>
<li><b>Build:</b> the pre-flight check, then the .scs goes straight into your mod folder.</li>
</ol>
<p><b>Tips</b></p>
<ul>
<li>Hover the <b>&#9432;</b> badges for more; the <b>Knowledge booster</b> line teaches as you click.</li>
<li>Save with <b>Ctrl+S</b> to come back to a paint job later. Building never needs saving first.</li>
<li>On the Icons stage, hold <b>Ctrl</b> while dragging or scrolling to fine-tune the shop icon only.</li>
</ul>
"""


def show_text(parent, title: str, html: str, with_icon: bool = False) -> QDialog:
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    lay = QVBoxLayout(dlg)
    row = QHBoxLayout()
    if with_icon and os.path.isfile(LOGO):
        pic = QLabel()
        pic.setPixmap(QPixmap(LOGO).scaledToWidth(360, Qt.SmoothTransformation))
        pic.setAlignment(Qt.AlignHCenter)
        lay.addWidget(pic)
    text = QLabel(html)
    text.setWordWrap(True)
    text.setOpenExternalLinks(True)
    text.setTextInteractionFlags(Qt.TextBrowserInteraction)
    text.setMinimumWidth(460)
    row.addWidget(text, 1)
    lay.addLayout(row)
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dlg.reject)
    buttons.accepted.connect(dlg.accept)
    lay.addWidget(buttons)
    return dlg

"""
stages.py - one screen per stage. Every stage shares one Project, so answers
flow from stage to stage, and every stage shows the same live hand-built file.

    project = Project()
    TruckStage(project) -> SkinStage(project) -> NameItStage(project) -> ...

A stage's check() returns "" when it's complete, or a plain-English reason why
Next can't go on yet.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog,
                               QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QRadioButton,
                               QSlider, QSplitter, QVBoxLayout, QWidget)

from modtutor.core.library import (brand_of, cabin_label, mod_label, profile_label,
                                   remember_mod, remembered_mods, stock_profiles)
from modtutor.core.paintjob import (BuildError, ColorMask, ID_RULES, Metallic, NAME_RULES,
                                    PaintJobSpec, SCS_METALLIC_PRESET, check_id, load_skin,
                                    paint_job_text, sui_text)
from modtutor.core.scan import GAMES, scan_source
from modtutor.core.sources import LockedArchive, UnsupportedSource
from modtutor.ui.flow import Bubble, ChoiceDiamond, Diamond, FlowView
from modtutor.ui.livefile import LiveFile
from modtutor.ui.theme import settings
from modtutor.ui.tips import TIPS

GAME_LABELS = {"ats": "American Truck Simulator", "ets2": "Euro Truck Simulator 2"}
GAME_SHORT = {"ats": "ATS", "ets2": "ETS2"}


def rule_text(rules: str, prefix: str) -> str:
    text = rules.removeprefix(prefix)
    return text[:1].upper() + text[1:]


def hex_to_rgb01(color: QColor) -> tuple:
    return tuple(round(v / 255, 6) for v in (color.red(), color.green(), color.blue()))


class Project:
    """Everything the stages fill in together."""

    def __init__(self, profiles_root: Optional[str] = None, bundled_root="default"):
        from modtutor.core.library import BUNDLED_ROOT
        self.profiles_root = profiles_root
        self.bundled_root = BUNDLED_ROOT if bundled_root == "default" else bundled_root
        game = settings().value("last_game", "")
        self.game = game if game in GAMES else ""
        self.source = "stock"             # "stock" or "mod"
        self.finish = ""                  # "plain", "metallic" or "colormask"; none at first
        self.profile = None               # the chosen truck's profile (dict)
        self.spec = PaintJobSpec(truck="", cabins=[], skin_png="", id="", name="")

    def set_game(self, game: str) -> bool:
        """Returns True if this cleared a truck that was already chosen."""
        cleared = bool(self.spec.truck)
        self.game = game
        self.profile = None
        self.spec.truck, self.spec.cabins = "", []
        settings().setValue("last_game", game)
        return cleared

    def preview_spec(self) -> PaintJobSpec:
        """The spec with placeholders where answers are still missing, for the live file."""
        return replace(self.spec, id=self.spec.id or "<id>", truck=self.spec.truck or "<truck>",
                       cabins=list(self.spec.cabins), name=self.spec.name or "<name>")

    def paint_job_path(self) -> str:
        s = self.preview_spec()
        return f"/def/vehicle/truck/{s.truck}/paint_job/{s.id}.sii"

    def live_text(self) -> str:
        """The paint job file, followed by any file it @includes, as the builder writes them."""
        s = self.preview_spec()
        text = paint_job_text(s)
        folder = f"/def/vehicle/truck/{s.truck}/paint_job"
        extra = []
        if s.mode == "colormask" or s.mask:
            extra.append((f"{s.id}_mask.sui", sui_text((s.mask or ColorMask()).settings())))
        if s.metallic:
            extra.append((f"{s.id}_metallic.sui", sui_text(s.metallic.settings())))
        for name, body in extra:
            text += f"\n// ---- {folder}/{name} (pulled in by the @include line) ----\n{body}"
        return text


class Stage(QWidget):
    """Shared layout: flowchart, Knowledge booster line, live hand-built file."""
    title = ""
    markers: dict = {}

    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self.flow = FlowView()
        self.flow.setMinimumHeight(330)
        self.booster = QLabel()
        self.booster.setObjectName("booster")
        self.booster.setWordWrap(True)
        self.live = LiveFile()
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        tl.addWidget(self.flow, 1)
        tl.addWidget(self.booster)
        split = QSplitter(Qt.Vertical)
        split.addWidget(top)
        split.addWidget(self.live)
        split.setSizes([400, 220])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)
        self.current = ""
        self.build()
        self.flow.layout_flow()
        self.flow.focused.connect(self.on_focus)
        first = self.flow.nodes[0][0] if self.flow.nodes else ""
        self.refresh()
        if first:
            self.on_focus(first)

    def build(self) -> None:
        raise NotImplementedError

    def shown(self) -> None:
        """Called each time the stage comes on screen (answers may have changed)."""
        self.refresh()

    def refresh(self) -> None:
        self.flow.layout_flow()
        self.live.show_file(self.project.paint_job_path(), self.project.live_text(),
                            self.markers.get(self.current, ""))

    def on_focus(self, key: str) -> None:
        self.current = key
        tip = TIPS.get(key, {})
        self.booster.setText(f"<b>Knowledge booster:</b> {tip.get('booster', '')}")
        for k, node, _ in self.flow.nodes:
            node.set_active(k == key)
        self.live.highlight(self.markers.get(key, ""))

    def check(self) -> str:
        return ""


# --------------------------------------------------------------------------
# Stage 1: Truck
# --------------------------------------------------------------------------

class TruckStage(Stage):
    title = "Truck"
    markers = {"game": "", "source": "", "truck": "accessory_paint_job_data",
               "cabins": "suitable_for"}

    def build(self) -> None:
        # Game: text buttons for now; each can take a logo later (setIcon) if SCS agrees
        game_box = QWidget()
        gl = QHBoxLayout(game_box)
        gl.setContentsMargins(0, 0, 0, 0)
        self.game_buttons = QButtonGroup(self)
        for game in GAMES:
            btn = QPushButton(GAME_SHORT[game])
            btn.setObjectName("gameButton")
            btn.setCheckable(True)
            btn.setToolTip(GAME_LABELS[game])
            btn.setAccessibleName(GAME_LABELS[game])
            btn.setMinimumHeight(44)
            btn.setChecked(game == self.project.game)
            self.game_buttons.addButton(btn)
            btn.setProperty("game", game)
            gl.addWidget(btn)
        self.game_buttons.buttonClicked.connect(lambda b: self.choose_game(b.property("game")))

        src_box = QWidget()
        sl = QVBoxLayout(src_box)
        sl.setContentsMargins(0, 0, 0, 0)
        self.stock_radio = QRadioButton("Stock truck")
        self.mod_radio = QRadioButton("Mod truck")
        self.stock_radio.setChecked(True)
        sl.addWidget(self.stock_radio)
        sl.addWidget(self.mod_radio)
        self.stock_radio.toggled.connect(lambda on: on and self.choose_source("stock"))
        self.mod_radio.toggled.connect(lambda on: on and self.choose_source("mod"))

        truck_box = QWidget()
        tl = QVBoxLayout(truck_box)
        tl.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search, e.g. pete")
        self.search.textChanged.connect(self.filter_trucks)
        self.scan_row = QWidget()
        sr = QHBoxLayout(self.scan_row)
        sr.setContentsMargins(0, 0, 0, 0)
        self.scan_file_btn = QPushButton("Scan a mod file…")
        self.scan_dir_btn = QPushButton("Folder…")
        self.scan_file_btn.clicked.connect(self.pick_mod_file)
        self.scan_dir_btn.clicked.connect(self.pick_mod_folder)
        sr.addWidget(self.scan_file_btn, 1)
        sr.addWidget(self.scan_dir_btn)
        self.truck_list = QListWidget()
        self.truck_list.setFixedHeight(170)
        self.truck_list.setAccessibleName("Trucks")
        self.truck_list.currentItemChanged.connect(self.choose_truck)
        self.truck_empty = QLabel("")
        self.truck_empty.setWordWrap(True)
        self.truck_empty.setObjectName("bubbleRule")
        tl.addWidget(self.search)
        tl.addWidget(self.scan_row)
        tl.addWidget(self.truck_list)
        tl.addWidget(self.truck_empty)

        self.cabin_list = QListWidget()
        self.cabin_list.setFixedHeight(150)
        self.cabin_list.setAccessibleName("Cabins")
        self.cabin_list.itemChanged.connect(self.cabins_changed)

        self.flow.add(Bubble("game", "Game", game_box, "Pick one to start.",
                             TIPS["game"]["flyout"], width=200))
        self.flow.add(Diamond("source", "Stock or mod?", src_box, TIPS["source"]["why"],
                              TIPS["source"]["flyout"]))
        self.flow.add(Bubble("truck", "Truck", truck_box, "", TIPS["truck"]["flyout"], width=300))
        self.flow.add(Bubble("cabins", "Cabins", self.cabin_list,
                             "Tick every cab your template covers.",
                             TIPS["cabins"]["flyout"], width=270))
        self.fill_trucks()

    # --- choices ------------------------------------------------------------
    def choose_game(self, game: str) -> None:
        if game == self.project.game:
            return
        cleared = self.project.set_game(game)
        self.fill_trucks()
        self.fill_cabins()
        self.on_focus("game")
        if cleared:
            self.booster.setText("<b>Game changed:</b> the truck and cabins were cleared, "
                                 "because each game has its own trucks.")
        self.refresh()

    def choose_source(self, source: str) -> None:
        if source == self.project.source:
            return
        self.project.source = source
        self.project.profile = None
        self.project.spec.truck, self.project.spec.cabins = "", []
        self.fill_trucks()
        self.fill_cabins()
        self.refresh()

    def fill_trucks(self) -> None:
        stock = self.project.source == "stock"
        self.search.setVisible(stock)
        self.scan_row.setVisible(not stock)
        self.truck_list.blockSignals(True)
        self.truck_list.clear()
        message = ""
        game = self.project.game
        if not game:
            message = "Pick the game first."
            profiles = []
        elif stock:
            profiles = stock_profiles(game, self.project.profiles_root, self.project.bundled_root)
            if not profiles:
                message = (f"No stock {GAME_SHORT[game]} trucks yet. They're made by "
                           f"scanning the game's own files. Meanwhile, the Mod route works.")
        else:
            profiles = remembered_mods(game, self.project.profiles_root)
            if not profiles:
                message = (f"Scan a {GAME_SHORT[game]} truck mod: a .scs, .zip or folder. "
                           f"Mod Tutor remembers it, so you only scan once.")
        bold = QFont()
        bold.setBold(True)
        last_make = None
        for prof in profiles:
            make = brand_of(prof)
            if stock and make != last_make:
                head = QListWidgetItem(make)
                head.setFlags(Qt.NoItemFlags)
                head.setFont(bold)
                head.setData(Qt.UserRole + 1, "header")
                self.truck_list.addItem(head)
                last_make = make
            item = QListWidgetItem(f"  {profile_label(prof)}" if stock else mod_label(prof))
            item.setData(Qt.UserRole, prof)
            item.setToolTip(prof["truck"] + (f"\nRead from: {prof['mod_path']}"
                                              if prof.get("mod_path") else ""))
            self.truck_list.addItem(item)
        self.truck_list.blockSignals(False)
        self.truck_empty.setText(message)
        self.truck_empty.setVisible(bool(message))
        self.filter_trucks(self.search.text())

    def filter_trucks(self, text: str) -> None:
        text = text.strip().lower()
        header = None
        header_has = False
        for i in range(self.truck_list.count()):
            item = self.truck_list.item(i)
            if item.data(Qt.UserRole + 1) == "header":
                if header is not None:
                    header.setHidden(not header_has)
                header, header_has = item, False
                continue
            prof = item.data(Qt.UserRole)
            hit = not text or text in item.text().lower() or text in prof["truck"].lower()
            item.setHidden(not hit)
            header_has = header_has or hit
        if header is not None:
            header.setHidden(not header_has)

    def choose_truck(self, item, _old=None) -> None:
        prof = item.data(Qt.UserRole) if item else None
        if not prof:
            return
        self.project.profile = prof
        self.project.spec.truck = prof["truck"]
        self.project.spec.cabins = []
        self.fill_cabins()
        self.on_focus("truck")
        self.refresh()

    def fill_cabins(self) -> None:
        self.cabin_list.blockSignals(True)
        self.cabin_list.clear()
        prof = self.project.profile
        for cab in (prof or {}).get("cabins", []):
            item = QListWidgetItem(cabin_label(cab))
            item.setData(Qt.UserRole, cab["unit"])
            item.setToolTip(cab["unit"])
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if cab["unit"] in self.project.spec.cabins
                               else Qt.Unchecked)
            self.cabin_list.addItem(item)
        self.cabin_list.blockSignals(False)

    def cabins_changed(self, _item=None) -> None:
        self.project.spec.cabins = [
            self.cabin_list.item(i).data(Qt.UserRole) for i in range(self.cabin_list.count())
            if self.cabin_list.item(i).checkState() == Qt.Checked]
        self.on_focus("cabins")
        self.refresh()

    # --- mod scanning -------------------------------------------------------
    def pick_mod_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Scan a truck mod", "",
                                              "Truck mods (*.scs *.zip);;All files (*)")
        if path:
            self.load_mod(path)

    def pick_mod_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Scan a truck mod folder")
        if path:
            self.load_mod(path)

    def load_mod(self, path: str) -> None:
        node = self.flow.node("truck")
        if not self.project.game:
            node.set_error("Pick the game first.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            profiles = [p.to_dict() for p in scan_source(path, game=self.project.game)]
        except (LockedArchive, UnsupportedSource, OSError, ValueError) as exc:
            node.set_error(f"Couldn't read that mod: {exc}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        if not profiles:
            node.set_error("No trucks in that mod (nothing under /def/vehicle/truck/).")
            return
        node.set_error("")
        saved = remember_mod(profiles, path, self.project.game, self.project.profiles_root)
        self.fill_trucks()
        wanted = {(p["truck"], p["mod_path"]) for p in saved}
        hits = [i for i in range(self.truck_list.count())
                if (lambda d: d and (d["truck"], d.get("mod_path")) in wanted)(
                    self.truck_list.item(i).data(Qt.UserRole))]
        if len(hits) == 1:
            self.truck_list.setCurrentRow(hits[0])
        self.refresh()

    def check(self) -> str:
        if not self.project.game:
            return "Pick the game first."
        if not self.project.spec.truck:
            return "Pick a truck."
        if not self.project.spec.cabins:
            return "Tick at least one cab your template covers."
        return ""


# --------------------------------------------------------------------------
# Stage 2: Skin
# --------------------------------------------------------------------------

class SkinStage(Stage):
    title = "Skin"
    markers = {"skin": "paint_job_mask", "altuv": "alternate_uvset"}

    def build(self) -> None:
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        self.pick_btn = QPushButton("Choose PNG…")
        self.pick_btn.clicked.connect(self.pick_skin)
        self.thumb = QLabel("No skin chosen yet.")
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setFixedSize(180, 180)
        self.thumb.setObjectName("skinThumb")
        self.skin_info = QLabel("")
        self.skin_info.setWordWrap(True)
        bl.addWidget(self.pick_btn)
        bl.addWidget(self.thumb, 0, Qt.AlignHCenter)
        bl.addWidget(self.skin_info)
        self.altuv_box = QCheckBox("Alternate UV set")
        self.altuv_box.setChecked(self.project.spec.alternate_uvset)
        self.altuv_box.toggled.connect(self.altuv_changed)
        self.flow.add(Bubble("skin", "Skin PNG", box,
                             "Square: 1024, 2048 or 4096.", TIPS["skin"]["flyout"], width=240))
        self.flow.add(Diamond("altuv", "Alternate UV?", self.altuv_box, TIPS["altuv"]["why"],
                              TIPS["altuv"]["flyout"]))

    def pick_skin(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose your finished skin", "",
                                              "PNG images (*.png)")
        if path:
            self.set_skin(path)

    def set_skin(self, path: str) -> None:
        notes = []
        node = self.flow.node("skin")
        try:
            img = load_skin(path, notes, self.project.spec.mode)
        except BuildError as exc:
            self.project.spec.skin_png = ""
            self.thumb.setPixmap(QPixmap())
            self.thumb.setText("That one won't work.")
            self.skin_info.setText("")
            node.set_error(str(exc))
        else:
            self.project.spec.skin_png = path
            pix = QPixmap(path)
            self.thumb.setPixmap(pix.scaled(176, 176, Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation))
            self.skin_info.setText(f"{img.size[0]} x {img.size[1]}. " + " ".join(notes))
            node.set_error("")
        self.on_focus("skin")
        self.refresh()

    def altuv_changed(self, on: bool) -> None:
        self.project.spec.alternate_uvset = on
        self.on_focus("altuv")
        self.refresh()

    def check(self) -> str:
        return "" if self.project.spec.skin_png else "Choose your skin PNG."


# --------------------------------------------------------------------------
# Stage 3: Name it
# --------------------------------------------------------------------------

class NameItStage(Stage):
    title = "Name it"
    markers = {"id": "accessory_paint_job_data", "name": "\tname:"}

    def build(self) -> None:
        spec = self.project.spec
        self.id_edit = QLineEdit(spec.id)
        self.id_edit.setPlaceholderText("widewhite")
        self.id_edit.setMaxLength(40)     # longer than allowed, so the rule can explain it
        self.name_edit = QLineEdit(spec.name)
        self.name_edit.setPlaceholderText("Wide White Stripe")
        self.flow.add(Bubble("id", "ID", self.id_edit, rule_text(ID_RULES, "ID: "),
                             TIPS["id"]["flyout"]))
        self.flow.add(Bubble("name", "Name", self.name_edit, rule_text(NAME_RULES, "Name: "),
                             TIPS["name"]["flyout"]))
        self.id_edit.textChanged.connect(self.refresh)
        self.name_edit.textChanged.connect(self.refresh)

    def id_error(self, force: bool = False) -> str:
        spec_id = self.id_edit.text()
        if not spec_id and not force:
            return ""
        try:
            check_id(spec_id)
            return ""
        except BuildError as exc:
            return str(exc).split(f" {ID_RULES}")[0]

    def name_error(self, force: bool = False) -> str:
        name = self.name_edit.text()
        if '"' in name:
            return 'The name can\'t contain double quotes (").'
        if force and not name.strip():
            return "Give the paint job a name."
        return ""

    def refresh(self) -> None:
        if not hasattr(self, "id_edit"):
            return super().refresh()
        spec = self.project.spec
        spec.id = self.id_edit.text()
        spec.name = self.name_edit.text()
        self.flow.node("id").set_error(self.id_error())
        self.flow.node("name").set_error(self.name_error())
        super().refresh()

    def check(self) -> str:
        problem = self.id_error(force=True) or self.name_error(force=True)
        if problem:
            self.flow.node("id").set_error(self.id_error(force=True))
            self.flow.node("name").set_error(self.name_error(force=True))
            self.flow.layout_flow()
        return problem


# --------------------------------------------------------------------------
# Stage 4: Paint
# --------------------------------------------------------------------------

class ColorPick(QWidget):
    """A color button with its own "Lock this color" box (unticked: players may change it)."""
    changed = Signal()

    def __init__(self, title: str, color: tuple, locked: bool = False, label: str = "",
                 parent=None):
        super().__init__(parent)
        self.title = title
        self.color = tuple(color)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if label:
            self.label = QLabel(label)
            self.label.setMinimumWidth(96)
            lay.addWidget(self.label)
        self.button = QPushButton()
        self.button.setAccessibleName(f"Pick {title.lower()}")
        self.button.setMinimumWidth(84)
        self.button.clicked.connect(self.pick)
        self.lock = QCheckBox("Lock this color")
        self.lock.setChecked(locked)
        self.lock.toggled.connect(lambda _on: self.changed.emit())
        lay.addWidget(self.button)
        lay.addWidget(self.lock)
        lay.addStretch(1)
        self._show()

    @property
    def locked(self) -> bool:
        return self.lock.isChecked()

    def pick(self) -> None:
        color = QColorDialog.getColor(QColor.fromRgbF(*self.color), self, self.title)
        if color.isValid():
            self.set_color(color)

    def set_color(self, color) -> None:
        self.color = hex_to_rgb01(color) if isinstance(color, QColor) else tuple(color)
        self._show()
        self.changed.emit()

    def _show(self) -> None:
        c = QColor.fromRgbF(*self.color)
        text = "black" if c.lightness() > 140 else "white"
        self.button.setText(c.name())
        self.button.setStyleSheet(f"background: {c.name()}; color: {text}; "
                                  f"border: 1px solid #8a8984; border-radius: 6px; "
                                  f"padding: 6px; font-family: monospace;")


class SliderRow:
    """One labeled slider with its value shown beside it. Values are floats; the
    slider itself counts in steps."""

    def __init__(self, grid: QGridLayout, row: int, label: str, lo: float, hi: float,
                 step: float, value: float, on_change):
        self.step = step
        self.digits = 0 if step >= 1 else len(f"{step}".split(".")[1])
        self.name = QLabel(label)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName(label)
        self.slider.setRange(round(lo / step), round(hi / step))
        self.shown = QLabel()
        self.shown.setMinimumWidth(40)
        self.shown.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        grid.addWidget(self.name, row, 0)
        grid.addWidget(self.slider, row, 1)
        grid.addWidget(self.shown, row, 2)
        self.set(value)
        self.slider.valueChanged.connect(lambda _v: (self._show(), on_change()))

    @property
    def value(self) -> float:
        return round(self.slider.value() * self.step, self.digits)

    def set(self, value: float) -> None:
        self.slider.setValue(round(value / self.step))
        self._show()

    def _show(self) -> None:
        self.shown.setText(f"{self.value:.{self.digits}f}")


FINISHES = [("plain", "Plain (airbrush)"), ("metallic", "Metallic"), ("colormask", "Color mask")]


class PaintStage(Stage):
    title = "Paint"
    markers = {"finish": "\tairbrush:", "base_color": "\tbase_color:",
               "metallic": "flipflake", "mask": "mask_r_color"}

    def build(self) -> None:
        spec = self.project.spec
        # Each road keeps its own settings, so trying another road and coming back loses nothing.
        self.mask = spec.mask or ColorMask()
        self.metallic = spec.metallic or Metallic(**SCS_METALLIC_PRESET)

        self.finish = ChoiceDiamond("finish", "What finish?", FINISHES,
                                    TIPS["finish"]["why"], TIPS["finish"]["flyout"])
        self.finish.chosen.connect(self.choose_finish)

        self.base = ColorPick("Base color", spec.base_color, spec.base_color_locked)
        self.base.changed.connect(self.refresh)

        mask_box = QWidget()
        ml = QVBoxLayout(mask_box)
        ml.setContentsMargins(0, 0, 0, 0)
        self.mask_picks = {}
        for ch, label, picker in (("red", "Red areas", "2nd"), ("green", "Green areas", "3rd"),
                                  ("blue", "Blue areas", "4th")):
            pick = ColorPick(f"{label} color", getattr(self.mask, ch),
                             getattr(self.mask, f"{ch}_locked"),
                             f"{label}\n= {picker} picker")
            pick.setToolTip(f"{label} of your skin take the {picker} color picker in the shop.")
            pick.changed.connect(self.refresh)
            self.mask_picks[ch] = pick
            ml.addWidget(pick)

        met_box = QWidget()
        mt = QVBoxLayout(met_box)
        mt.setContentsMargins(0, 0, 0, 0)
        m = self.metallic
        self.flip_pick = ColorPick("Flip color", m.flip_color, m.flip_color_locked, "Flip color")
        self.flake_pick = ColorPick("Flake color", m.flake_color, m.flake_color_locked,
                                    "Flake color")
        for pick in (self.flip_pick, self.flake_pick):
            pick.changed.connect(self.refresh)
            mt.addWidget(pick)
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        self.sliders = {
            "flip_strength": SliderRow(grid, 0, "Flip strength", 0, 1, 0.01, m.flip_strength,
                                       self.refresh),
            "flake_uvscale": SliderRow(grid, 1, "Flake scale", 1, 64, 1, m.flake_uvscale,
                                       self.refresh),
            "flake_density": SliderRow(grid, 2, "Flake density", 0, 2, 0.01, m.flake_density,
                                       self.refresh),
            "flake_shininess": SliderRow(grid, 3, "Shine", 0, 100, 1, m.flake_shininess,
                                         self.refresh),
            "flake_clearcoat_rolloff": SliderRow(grid, 4, "Clearcoat", 0, 10, 0.1,
                                                 m.flake_clearcoat_rolloff, self.refresh),
        }
        mt.addLayout(grid)
        self.preset_btn = QPushButton("Reset to SCS preset")
        self.preset_btn.clicked.connect(self.reset_preset)
        mt.addWidget(self.preset_btn, 0, Qt.AlignLeft)

        self.flow.add(self.finish)
        self.flow.add(Bubble("base_color", "Base color", self.base,
                             "Default is white. Unlocked: players can change it.",
                             TIPS["base_color"]["flyout"], width=270))
        self.flow.add(Bubble("metallic", "Metallic flakes", met_box,
                             "Starts at SCS's own metallic settings.",
                             TIPS["metallic"]["flyout"], width=360))
        self.flow.add(Bubble("mask", "Mask colors", mask_box,
                             "Black areas of your skin show the base color.",
                             TIPS["mask"]["flyout"], width=340))
        start = "" if not getattr(self.project, "finish", "") else self.project.finish
        self.finish.choose(start)
        self._show_roads(start)

    def _show_roads(self, finish: str) -> None:
        self.flow.set_shown("base_color", bool(finish))
        self.flow.set_shown("metallic", finish == "metallic")
        self.flow.set_shown("mask", finish == "colormask")

    def choose_finish(self, finish: str) -> None:
        self.project.finish = finish
        self._show_roads(finish)
        self.refresh()
        self.on_focus("finish")

    def reset_preset(self) -> None:
        for key, value in SCS_METALLIC_PRESET.items():
            self.sliders[key].set(value)
        self.refresh()

    def refresh(self) -> None:
        if not hasattr(self, "sliders"):
            return super().refresh()
        spec = self.project.spec
        finish = getattr(self.project, "finish", "")
        spec.base_color, spec.base_color_locked = self.base.color, self.base.locked
        for ch, pick in self.mask_picks.items():
            setattr(self.mask, ch, pick.color)
            setattr(self.mask, f"{ch}_locked", pick.locked)
        m = self.metallic
        m.flip_color, m.flip_color_locked = self.flip_pick.color, self.flip_pick.locked
        m.flake_color, m.flake_color_locked = self.flake_pick.color, self.flake_pick.locked
        for key, row in self.sliders.items():
            setattr(m, key, row.value)
        spec.mode = "colormask" if finish == "colormask" else "airbrush"
        spec.mask = self.mask if finish == "colormask" else None
        spec.metallic = self.metallic if finish == "metallic" else None
        super().refresh()

    def check(self) -> str:
        if not getattr(self.project, "finish", ""):
            return "Pick a finish. Plain is fine: lots of skinners go flat."
        return ""


class ComingStage(QWidget):
    """Placeholder for stages not built yet."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.title = title
        lay = QVBoxLayout(self)
        label = QLabel(f"<h3>{title}</h3>This stage is coming next.")
        label.setAlignment(Qt.AlignCenter)
        lay.addWidget(label)

    def shown(self) -> None:
        pass

    def check(self) -> str:
        return ""

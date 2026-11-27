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

from PySide6.QtCore import QPointF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog,
                               QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QRadioButton, QSlider, QSpinBox, QSplitter, QStackedWidget,
                               QVBoxLayout, QWidget)

from modtutor.core.library import (STICKER_TYPES, add_to_shelf, brand_of, cabin_label,
                                   mod_label, profile_label, remember_mod, remembered_mods,
                                   remove_from_shelf, shelf_stickers, stock_profiles)
from modtutor.core.paintjob import (BuildError, ColorMask, ICON_SIZE, ID_RULES, Metallic,
                                    MOD_ICON_SIZE, NAME_RULES, PaintJobSpec,
                                    SCS_METALLIC_PRESET, _fit, check_id, load_skin,
                                    paint_job_text, sui_text, ui_mat_text)
from modtutor.core.pictures import (BUNDLED_FONTS, PictureView, ShopTweak, StickerLayer,
                                    TextLayer, auto_picture, crop_box, draw_layers,
                                    painted_skin, shop_tweaked, starting_layout,
                                    system_fonts, view_for)
from modtutor.core.scan import GAMES, scan_source
from modtutor.core.sources import LockedArchive, UnsupportedSource
from modtutor.ui.flow import Bubble, ChoiceDiamond, Diamond, FlowView
from modtutor.ui.livefile import LiveFile
from modtutor.ui.theme import settings
from modtutor.ui.tips import TIPS

GAME_LABELS = {"ats": "American Truck Simulator", "ets2": "Euro Truck Simulator 2"}
GAME_SHORT = {"ats": "ATS", "ets2": "ETS2"}


def start_folder(key: str) -> str:
    """The folder a file dialog opened in last time for this kind of file."""
    import os
    folder = settings().value(f"folders/{key}", "") or ""
    return folder if folder and os.path.isdir(folder) else ""


def remember_folder(key: str, path: str) -> None:
    import os
    if path:
        settings().setValue(f"folders/{key}", path if os.path.isdir(path)
                            else os.path.dirname(path))


def choose_file(parent, key: str, title: str, filters: str) -> str:
    """An Open dialog that starts in the folder used last time for this kind of file."""
    path, _ = QFileDialog.getOpenFileName(parent, title, start_folder(key), filters)
    remember_folder(key, path)
    return path


PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg)"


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
        self.spec = PaintJobSpec(truck="", cabins=[], skin_png="", id="", name="",
                                 author=settings().value("last_author", "") or "")
        self.path = ""                    # the .mtproj file, once saved or opened
        self.shelf_root = None            # sticker shelf folder (None = the data folder)
        self.build = {"dest": "game", "folder": "", "file": "", "handbuilt": False}
        self.problems = []                # things that couldn't be restored on open

    @classmethod
    def open(cls, path: str, profiles_root: Optional[str] = None, bundled_root="default"):
        """Load a .mtproj. Raises ProjectError if it isn't a readable project."""
        from modtutor.core.project import load_project
        meta, spec, problems = load_project(path)
        p = cls(profiles_root, bundled_root)
        game = meta.get("game", "")
        p.game = game if game in GAMES else ""
        p.source = "mod" if meta.get("source") == "mod" else "stock"
        p.finish = meta.get("finish", "") if meta.get("finish") in ("plain", "metallic",
                                                                     "colormask") else ""
        p.spec, p.path, p.problems = spec, path, list(problems)
        if isinstance(meta.get("build"), dict):
            p.build.update({k: v for k, v in meta["build"].items() if k in p.build})
        if p.game and spec.truck:
            if p.source == "stock":
                found = stock_profiles(p.game, p.profiles_root, p.bundled_root)
            else:
                found = [m for m in remembered_mods(p.game, p.profiles_root)
                         if m.get("mod_path") == meta.get("mod_path")]
            p.profile = next((f for f in found if f["truck"] == spec.truck), None)
            if p.profile is None:
                where = ("that mod: scan it again in stage 1" if p.source == "mod"
                         else "the stock list")
                p.problems.append(f"The truck {spec.truck} isn't in {where}.")
        return p

    def meta(self) -> dict:
        """The answers a project file keeps besides the spec."""
        out = {"game": self.game, "source": self.source, "finish": self.finish,
               "build": dict(self.build)}
        if self.source == "mod" and self.profile:
            out["mod_path"] = self.profile.get("mod_path", "")
        return out

    def save(self, path: str) -> None:
        from modtutor.core.project import save_project
        save_project(path, self.meta(), self.spec)
        self.path = path

    def snapshot(self) -> str:
        """Everything a save would write, to tell whether there are unsaved changes."""
        import json
        from modtutor.core.project import spec_to_dict
        return json.dumps([self.meta(), spec_to_dict(self.spec)], sort_keys=True, default=str)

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
        self.top = top
        self.current = ""
        self.build()
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.top_area())
        split.addWidget(self.live)
        split.setSizes([400, 220])
        self.split = split
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)
        self.flow.layout_flow()
        self.flow.focused.connect(self.on_focus)
        first = self.flow.nodes[0][0] if self.flow.nodes else ""
        self.refresh()
        self.restore()
        if first:
            self.on_focus(first)

    def build(self) -> None:
        raise NotImplementedError

    def top_area(self) -> QWidget:
        """What sits above the live file: the flowchart, unless a stage adds more."""
        return self.top

    def restore(self) -> None:
        """Show answers that came from an opened project (after the flow is built)."""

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
        (self.mod_radio if self.project.source == "mod" else self.stock_radio).setChecked(True)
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
        self.flow.add(Bubble("truck", "Truck", truck_box, "", TIPS["truck"]["flyout"], width=360))
        self.flow.add(Bubble("cabins", "Cabins", self.cabin_list,
                             "Tick every cab your template covers.",
                             TIPS["cabins"]["flyout"], width=340))
        self.fill_trucks()

    def restore(self) -> None:
        prof = self.project.profile
        if not prof:
            return
        for i in range(self.truck_list.count()):
            d = self.truck_list.item(i).data(Qt.UserRole)
            if d and d["truck"] == prof["truck"] and d.get("mod_path") == prof.get("mod_path"):
                self.truck_list.blockSignals(True)          # keep the saved cab ticks
                self.truck_list.setCurrentRow(i)
                self.truck_list.blockSignals(False)
                break
        self.fill_cabins()
        self.refresh()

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
            item.setToolTip(item.text().strip() + "\n" + prof["truck"] +
                            (f"\nRead from: {prof['mod_path']}"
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
            item.setToolTip(f"{cabin_label(cab)}\n{cab['unit']}")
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
    def mods_start(self) -> str:
        """Where to look for mods: last time's folder, or else the game's own mod folder
        (on Linux it's under the hidden .local folder, which file dialogs don't show)."""
        import os
        if start_folder("mods"):
            return start_folder("mods")
        from modtutor.core.preflight import game_mod_folders
        found = [f for f in game_mod_folders(self.project.game) if os.path.isdir(f)]
        return found[0] if found else ""

    def pick_mod_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Scan a truck mod", self.mods_start(),
                                              "Truck mods (*.scs *.zip);;All files (*)")
        remember_folder("mods", path)
        if path:
            self.load_mod(path)

    def pick_mod_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Scan a truck mod folder",
                                                self.mods_start())
        remember_folder("mods", path)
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
            node.set_error("No trucks in that file (nothing under /def/vehicle/truck/). Some "
                           "mods come as several files: pick the one with the truck in it.")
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

    def restore(self) -> None:
        if self.project.spec.skin_png:
            self.set_skin(self.project.spec.skin_png)

    def pick_skin(self) -> None:
        path = choose_file(self, "skins", "Choose your finished skin", "PNG images (*.png)")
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
    markers = {"id": "accessory_paint_job_data", "name": "\tname:", "author": "\tauthor:",
               "price": "\tprice:", "unlock": "\tunlock:"}

    def build(self) -> None:
        spec = self.project.spec
        self.author_edit = QLineEdit(spec.author)
        self.author_edit.setPlaceholderText("Nerdy Pappy")
        self.id_edit = QLineEdit(spec.id)
        self.id_edit.setPlaceholderText("widewhite")
        self.id_edit.setMaxLength(40)     # longer than allowed, so the rule can explain it
        self.name_edit = QLineEdit(spec.name)
        self.name_edit.setPlaceholderText("Wide White Stripe")
        self.flow.add(Bubble("id", "ID", self.id_edit, rule_text(ID_RULES, "ID: "),
                             TIPS["id"]["flyout"]))
        self.flow.add(Bubble("name", "Name", self.name_edit, rule_text(NAME_RULES, "Name: "),
                             TIPS["name"]["flyout"]))
        self.price_box = QSpinBox()
        self.price_box.setRange(0, 1_000_000)
        self.price_box.setSingleStep(100)
        self.price_box.setPrefix("$ ")
        self.price_box.setGroupSeparatorShown(True)
        self.price_box.setValue(spec.price)
        self.unlock_box = QSpinBox()
        self.unlock_box.setRange(0, 200)
        self.unlock_box.setValue(spec.unlock)
        self.flow.add(Bubble("price", "Shop price", self.price_box,
                             "What players pay in the paint shop.",
                             TIPS["price"]["flyout"], width=180))
        self.flow.add(Bubble("unlock", "Unlock level", self.unlock_box,
                             "0 = everyone can buy it.", TIPS["unlock"]["flyout"], width=180))
        self.price_box.valueChanged.connect(lambda _v: self._field_changed("price"))
        self.unlock_box.valueChanged.connect(lambda _v: self._field_changed("unlock"))
        self.flow.add(Bubble("author", "Author", self.author_edit,
                             "Shown in the Mod Manager. Remembered for your next project.",
                             TIPS["author"]["flyout"]))
        self.id_edit.textChanged.connect(self.refresh)
        self.name_edit.textChanged.connect(self.refresh)
        self.author_edit.textChanged.connect(self.author_changed)

    def _field_changed(self, key: str) -> None:
        if self.current != key:
            self.on_focus(key)
        self.refresh()

    def author_changed(self, text: str) -> None:
        settings().setValue("last_author", text.strip())
        if self.current != "author":
            self.on_focus("author")
        self.refresh()

    def on_focus(self, key: str) -> None:
        switched = (key == "author") != (self.current == "author")
        super().on_focus(key)
        if switched:
            self.refresh()          # the author lives in the manifest, so show that file

    def author_error(self) -> str:
        return ('The author can\'t contain double quotes (").'
                if '"' in self.author_edit.text() else "")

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
        spec.author = self.author_edit.text().strip()
        spec.price, spec.unlock = self.price_box.value(), self.unlock_box.value()
        self.flow.node("id").set_error(self.id_error())
        self.flow.node("name").set_error(self.name_error())
        self.flow.node("author").set_error(self.author_error())
        super().refresh()
        if self.current == "author":
            from modtutor.core.paintjob import manifest_text
            self.live.show_file("/manifest.sii", manifest_text(self.project.preview_spec()),
                                self.markers["author"])

    def check(self) -> str:
        problem = (self.id_error(force=True) or self.name_error(force=True)
                   or self.author_error())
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
                 parent=None, lockable: bool = True):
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
        self.lock.setVisible(lockable)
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


# --------------------------------------------------------------------------
# Stage 5: Icons
# --------------------------------------------------------------------------

def to_pixmap(img) -> QPixmap:
    rgba = img.convert("RGBA")
    qimg = QImage(rgba.tobytes("raw", "RGBA"), rgba.size[0], rgba.size[1],
                  QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


class PicturePreview(QLabel):
    """The Mod Manager picture, shown larger. Drag the picture to move what shows, scroll
    to zoom. Drag a text or sticker to move just that layer."""
    moved = Signal()
    layer_picked = Signal(int)            # -1 = clicked the background
    layer_dragged = Signal(int, float, float)   # index, dx and dy as fractions of the picture
    dropped = Signal(str, float, float)   # a picture dropped from the file manager, at x, y
    # Ctrl held: fine-tune the shop icon only
    shop_layer_dragged = Signal(int, float, float)
    shop_layer_scaled = Signal(int, float)
    shop_panned = Signal(float, float)    # fractions of the preview's width and height
    shop_zoomed = Signal(float)
    SCALE = 1.25

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.boxes = []                   # [(layer index, (l, t, r, b))] in picture pixels
        self._layer = -1
        self.view = PictureView()
        self.skin_size = 1024
        self.draggable = True
        self._last = None
        w, h = MOD_ICON_SIZE
        self.setFixedSize(int(w * self.SCALE), int(h * self.SCALE))
        self.setAlignment(Qt.AlignCenter)
        self.setObjectName("picturePreview")
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("Mod Manager picture preview")

    def _span(self) -> tuple:
        """How much of the skin (0..1) the picture covers, across and down."""
        l, t, r, b = crop_box(self.skin_size, MOD_ICON_SIZE, self.view)
        return (r - l) / self.skin_size, (b - t) / self.skin_size

    def drag_by(self, dx: float, dy: float) -> None:
        """Move the view as if the picture were dragged dx, dy screen pixels."""
        if not self.draggable:
            return
        sx, sy = self._span()
        v = self.view
        self.view = PictureView(v.cx - dx / self.width() * sx,
                                v.cy - dy / self.height() * sy, v.zoom).clamped()
        self.moved.emit()

    def zoom_by(self, steps: float) -> None:
        if not self.draggable:
            return
        v = self.view
        self.view = PictureView(v.cx, v.cy, v.zoom * (1.15 ** steps)).clamped()
        self.moved.emit()

    def layer_at(self, x: float, y: float) -> int:
        """The top layer under a point on screen, or -1."""
        k = MOD_ICON_SIZE[0] / max(1, self.width())
        px, py = x * k, y * k
        for index, (l, t, r, b) in reversed(self.boxes):
            if l - 3 <= px <= r + 3 and t - 3 <= py <= b + 3:
                return index
        return -1

    def mousePressEvent(self, event):
        self._last = event.position()
        self._layer = self.layer_at(self._last.x(), self._last.y())
        self.layer_picked.emit(self._layer)
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._last is not None:
            pos = event.position()
            dx, dy = pos.x() - self._last.x(), pos.y() - self._last.y()
            fx, fy = dx / self.width(), dy / self.height()
            shop = bool(event.modifiers() & Qt.ControlModifier)
            if self._layer >= 0:
                (self.shop_layer_dragged if shop else self.layer_dragged).emit(self._layer, fx, fy)
            elif shop:
                if self.draggable:
                    self.shop_panned.emit(fx, fy)
            else:
                self.drag_by(dx, dy)
            self._last = pos

    def mouseReleaseEvent(self, event):
        self._last = None
        self._layer = -1
        self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if event.modifiers() & Qt.ControlModifier:
            pos = event.position()
            layer = self.layer_at(pos.x(), pos.y())
            if layer >= 0:
                self.shop_layer_scaled.emit(layer, steps)
            elif self.draggable:
                self.shop_zoomed.emit(steps)
            return
        self.zoom_by(steps)

    @staticmethod
    def dropped_picture(mime) -> str:
        for url in mime.urls() if mime.hasUrls() else []:
            path = url.toLocalFile()
            if path.lower().endswith(STICKER_TYPES):
                return path
        return ""

    def dragEnterEvent(self, event):
        if self.dropped_picture(event.mimeData()):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if self.dropped_picture(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self.dropped_picture(event.mimeData())
        if path:
            pos = event.position()
            self.dropped.emit(path, pos.x() / self.width(), pos.y() / self.height())
            event.acceptProposedAction()


MORE_FONTS = "More fonts on this computer…"
ALIGNS = [("left", "Left edge"), ("center", "Centre"), ("right", "Right edge")]


class LayerEditor(QWidget):
    """Text and stickers on the automatic pictures: a list of layers and the settings of
    the selected one. Works on the spec's own layer list, so saving a project keeps it."""
    changed = Signal()

    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self.sel = -1
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.add_text_btn = QPushButton("Add text")
        self.add_sticker_btn = QPushButton("Add sticker…")
        self.start_btn = QPushButton("Starting layout")
        self.start_btn.setToolTip("The paint job name big at the bottom right, your author "
                                  "name small under it. Replaces the layers you have.")
        for b in (self.add_text_btn, self.add_sticker_btn, self.start_btn):
            row.addWidget(b)
        lay.addLayout(row)
        self.add_text_btn.clicked.connect(self.add_text)
        self.add_sticker_btn.clicked.connect(self.pick_sticker)
        self.start_btn.clicked.connect(self.use_starting_layout)

        shelf_head = QHBoxLayout()
        shelf_head.addWidget(QLabel("<b>Sticker shelf</b>"))
        shelf_head.addStretch(1)
        self.shelf_remove = QPushButton("Remove from shelf")
        self.shelf_remove.setToolTip("Takes the selected sticker off the shelf. Pictures "
                                     "already using it keep it until you build.")
        self.shelf_remove.clicked.connect(self.remove_shelved)
        shelf_head.addWidget(self.shelf_remove)
        lay.addLayout(shelf_head)
        self.shelf = QListWidget()
        self.shelf.setViewMode(QListWidget.IconMode)
        self.shelf.setFlow(QListWidget.LeftToRight)
        self.shelf.setWrapping(False)
        self.shelf.setIconSize(QSize(56, 56))
        self.shelf.setFixedHeight(84)
        self.shelf.setMovement(QListWidget.Static)
        self.shelf.setAccessibleName("Sticker shelf")
        self.shelf.itemClicked.connect(self.shelf_clicked)
        self.shelf_empty = QLabel("Every sticker you add lands here, ready for your next "
                                  "paint job. Logos, badges, holiday bits.")
        self.shelf_empty.setWordWrap(True)
        lay.addWidget(self.shelf)
        lay.addWidget(self.shelf_empty)

        lrow = QHBoxLayout()
        self.list = QListWidget()
        self.list.setFixedHeight(84)
        self.list.setAccessibleName("Layers")
        self.list.currentRowChanged.connect(self._row_changed)
        lrow.addWidget(self.list, 1)
        side = QVBoxLayout()
        self.up_btn, self.down_btn, self.del_btn = (QPushButton("Up"), QPushButton("Down"),
                                                    QPushButton("Delete"))
        self.up_btn.setToolTip("Draw it later, on top of the others")
        self.down_btn.setToolTip("Draw it earlier, under the others")
        self.up_btn.clicked.connect(lambda: self.move(+1))
        self.down_btn.clicked.connect(lambda: self.move(-1))
        self.del_btn.clicked.connect(self.delete)
        for b in (self.up_btn, self.down_btn, self.del_btn):
            side.addWidget(b)
        lrow.addLayout(side)
        lay.addLayout(lrow)

        self.panels = QStackedWidget()
        hint = QLabel("Add a text or a sticker, or click one on the picture.")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.panels.addWidget(hint)
        self.panels.addWidget(self._text_panel())
        self.panels.addWidget(self._sticker_panel())
        lay.addWidget(self.panels)
        self.fill()
        self.fill_shelf()

    # --- panels -------------------------------------------------------------
    def _text_panel(self) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setColumnStretch(1, 1)
        self.text_edit = QLineEdit()
        self.text_edit.textChanged.connect(lambda t: self._set("text", t))
        self.font_box = QComboBox()
        for name in BUNDLED_FONTS:
            self.font_box.addItem(name, name)
        self.font_box.addItem(MORE_FONTS, None)
        self.font_box.activated.connect(self._font_chosen)
        self.align_box = QComboBox()
        for value, label in ALIGNS:
            self.align_box.addItem(label, value)
        self.align_box.activated.connect(lambda i: self._set("align", self.align_box.itemData(i)))
        self.color_pick = ColorPick("Text color", (1.0, 1.0, 1.0), lockable=False)
        self.color_pick.changed.connect(lambda: self._set("color", self.color_pick.color))
        self.outline_pick = ColorPick("Outline color", (0.0, 0.0, 0.0), lockable=False)
        self.outline_pick.changed.connect(lambda: self._set("outline_color",
                                                            self.outline_pick.color))
        self.shadow_box = QCheckBox("Drop shadow")
        self.shadow_box.toggled.connect(lambda on: self._set("shadow", on))
        self.text_shop = QCheckBox("Show on shop icon")
        self.text_shop.toggled.connect(lambda on: self._set("on_shop", on))
        g.addWidget(QLabel("Text"), 0, 0)
        g.addWidget(self.text_edit, 0, 1, 1, 2)
        g.addWidget(QLabel("Font"), 1, 0)
        g.addWidget(self.font_box, 1, 1, 1, 2)
        g.addWidget(QLabel("Line up by"), 2, 0)
        g.addWidget(self.align_box, 2, 1, 1, 2)
        self.text_size = SliderRow(g, 3, "Size", 0.05, 0.6, 0.01, 0.2,
                                   lambda: self._set("size", self.text_size.value))
        g.addWidget(QLabel("Color"), 4, 0)
        g.addWidget(self.color_pick, 4, 1, 1, 2)
        self.outline_size = SliderRow(g, 5, "Outline", 0, 0.25, 0.01, 0.08,
                                      lambda: self._set("outline", self.outline_size.value))
        g.addWidget(QLabel("Outline color"), 6, 0)
        g.addWidget(self.outline_pick, 6, 1, 1, 2)
        g.addWidget(self.shadow_box, 7, 0, 1, 2)
        g.addWidget(self.text_shop, 8, 0, 1, 2)
        return w

    def _sticker_panel(self) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setColumnStretch(1, 1)
        self.sticker_btn = QPushButton("Change picture…")
        self.sticker_btn.clicked.connect(self.change_sticker)
        self.sticker_name = QLabel("")
        self.sticker_name.setWordWrap(True)
        self.sticker_shop = QCheckBox("Show on shop icon")
        self.sticker_shop.toggled.connect(lambda on: self._set("on_shop", on))
        g.addWidget(self.sticker_btn, 0, 0)
        g.addWidget(self.sticker_name, 0, 1, 1, 2)
        self.sticker_size = SliderRow(g, 1, "Size", 0.05, 1.0, 0.01, 0.35,
                                      lambda: self._set("size", self.sticker_size.value))
        g.addWidget(self.sticker_shop, 2, 0, 1, 2)
        return w

    # --- the layer list -----------------------------------------------------------
    @property
    def layers(self) -> list:
        return self.project.spec.layers

    @staticmethod
    def label(layer) -> str:
        if layer.kind == "sticker":
            name = layer.path.replace("\\", "/").rsplit("/", 1)[-1] or "no picture"
            text = f"Sticker: {name}"
        else:
            text = f"Text: {layer.text or '(empty)'}"
        return text + ("  (shop icon fine-tuned)" if shop_tweaked(layer) else "")

    def fill(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for layer in reversed(self.layers):          # top layer first, like paint programs
            self.list.addItem(self.label(layer))
        self.list.blockSignals(False)
        if 0 <= self.sel < len(self.layers):
            self.list.setCurrentRow(len(self.layers) - 1 - self.sel)
        else:
            self.sel = -1
        self._show_panel()

    def _row_changed(self, row: int) -> None:
        self.sel = len(self.layers) - 1 - row if row >= 0 else -1
        self._show_panel()
        self.changed.emit()

    def select(self, index: int) -> None:
        self.sel = index if 0 <= index < len(self.layers) else -1
        self.fill()
        self.changed.emit()

    def _show_panel(self) -> None:
        has = 0 <= self.sel < len(self.layers)
        for b in (self.up_btn, self.down_btn, self.del_btn):
            b.setEnabled(has)
        if not has:
            self.panels.setCurrentIndex(0)
            return
        layer = self.layers[self.sel]
        self._loading = True
        if layer.kind == "sticker":
            self.panels.setCurrentIndex(2)
            name = layer.path.replace("\\", "/").rsplit("/", 1)[-1]
            self.sticker_name.setText(name or "No picture chosen.")
            self.sticker_name.setToolTip(layer.path)
            self.sticker_size.set(layer.size)
            self.sticker_shop.setChecked(layer.on_shop)
        else:
            self.panels.setCurrentIndex(1)
            self.text_edit.setText(layer.text)
            i = self.font_box.findData(layer.font)
            if i < 0:                                # a font file from this computer
                name = layer.font.replace("\\", "/").rsplit("/", 1)[-1]
                self.font_box.insertItem(self.font_box.count() - 1, name, layer.font)
                i = self.font_box.findData(layer.font)
            self.font_box.setCurrentIndex(i)
            self.align_box.setCurrentIndex(self.align_box.findData(layer.align))
            self.text_size.set(layer.size)
            self.color_pick.set_color(layer.color)
            self.outline_size.set(layer.outline)
            self.outline_pick.set_color(layer.outline_color)
            self.shadow_box.setChecked(layer.shadow)
            self.text_shop.setChecked(layer.on_shop)
        self._loading = False

    def _set(self, attr: str, value) -> None:
        if self._loading or not (0 <= self.sel < len(self.layers)):
            return
        layer = self.layers[self.sel]
        if not hasattr(layer, attr):
            return
        setattr(layer, attr, value)
        if attr == "text":
            item = self.list.item(len(self.layers) - 1 - self.sel)
            if item:
                item.setText(self.label(layer))
        self.changed.emit()

    def _font_chosen(self, index: int) -> None:
        if self.font_box.itemData(index) is None:   # "More fonts on this computer…"
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                found = system_fonts()
            finally:
                QApplication.restoreOverrideCursor()
            self.font_box.removeItem(index)
            self.font_box.insertSeparator(self.font_box.count())
            for name, path in found:
                if self.font_box.findData(path) < 0:
                    self.font_box.addItem(name, path)
            current = self.layers[self.sel].font if 0 <= self.sel < len(self.layers) else ""
            self.font_box.setCurrentIndex(max(0, self.font_box.findData(current)))
            self.font_box.showPopup()
            return
        self._set("font", self.font_box.itemData(index))

    # --- adding and arranging ------------------------------------------------------
    def _add(self, layer) -> None:
        self.layers.append(layer)
        self.sel = len(self.layers) - 1
        self.fill()
        self.changed.emit()

    def add_text(self) -> None:
        self._add(TextLayer(text=self.project.spec.name or "Your text", font="Bebas Neue",
                            size=0.22))

    def pick_sticker(self) -> None:
        path = choose_file(self, "stickers", "Choose a sticker", PICTURE_FILTER)
        if path:
            self.add_sticker(path)

    def add_sticker(self, path: str, x: float = None, y: float = None) -> None:
        """Put a picture on the shelf and on the pictures (at x, y if given)."""
        try:
            shelved = add_to_shelf(path, self.project.shelf_root)
        except OSError:
            shelved = path
        layer = StickerLayer(path=shelved)
        if x is not None:
            layer.x, layer.y = x, y
        self._add(layer)
        self.fill_shelf()

    def change_sticker(self) -> None:
        path = choose_file(self, "stickers", "Choose a sticker", PICTURE_FILTER)
        if path:
            try:
                path = add_to_shelf(path, self.project.shelf_root)
            except OSError:
                pass
            self._set("path", path)
            self.fill()
            self.fill_shelf()

    # --- the shelf --------------------------------------------------------------
    def fill_shelf(self) -> None:
        self.shelf.clear()
        for path in shelf_stickers(self.project.shelf_root):
            pix = QPixmap(path)
            item = QListWidgetItem()
            if not pix.isNull():
                item.setIcon(QIcon(pix.scaled(56, 56, Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation)))
            item.setToolTip(path.replace("\\", "/").rsplit("/", 1)[-1] +
                            "\nClick to add it to the pictures.")
            item.setData(Qt.UserRole, path)
            self.shelf.addItem(item)
        empty = self.shelf.count() == 0
        self.shelf.setVisible(not empty)
        self.shelf_empty.setVisible(empty)
        self.shelf_remove.setEnabled(not empty)

    def shelf_clicked(self, item) -> None:
        self.add_sticker(item.data(Qt.UserRole))

    def remove_shelved(self) -> None:
        item = self.shelf.currentItem()
        if item is not None:
            remove_from_shelf(item.data(Qt.UserRole), self.project.shelf_root)
            self.fill_shelf()

    def use_starting_layout(self) -> None:
        spec = self.project.spec
        self.layers[:] = starting_layout(spec.name, spec.author)
        self.sel = 0
        self.fill()
        self.changed.emit()

    def move(self, step: int) -> None:
        i, j = self.sel, self.sel + step
        if 0 <= i < len(self.layers) and 0 <= j < len(self.layers):
            self.layers[i], self.layers[j] = self.layers[j], self.layers[i]
            self.sel = j
            self.fill()
            self.changed.emit()

    def delete(self) -> None:
        if 0 <= self.sel < len(self.layers):
            del self.layers[self.sel]
            self.sel = min(self.sel, len(self.layers) - 1)
            self.fill()
            self.changed.emit()

    def shop_drag(self, index: int, dx: float, dy: float) -> None:
        if 0 <= index < len(self.layers):
            layer = self.layers[index]
            layer.shop_dx = min(max(layer.shop_dx + dx, -1.0), 1.0)
            layer.shop_dy = min(max(layer.shop_dy + dy, -1.0), 1.0)
            self._relabel(index)
            self.changed.emit()

    def shop_scale(self, index: int, steps: float) -> None:
        if 0 <= index < len(self.layers):
            layer = self.layers[index]
            layer.shop_scale = min(max(layer.shop_scale * (1.1 ** steps), 0.2), 5.0)
            self._relabel(index)
            self.changed.emit()

    def _relabel(self, index: int) -> None:
        item = self.list.item(len(self.layers) - 1 - index)
        if item:
            item.setText(self.label(self.layers[index]))

    def drag(self, index: int, dx: float, dy: float) -> None:
        if 0 <= index < len(self.layers):
            layer = self.layers[index]
            layer.x = min(max(layer.x + dx, 0.0), 1.0)
            layer.y = min(max(layer.y + dy, 0.0), 1.0)
            self.changed.emit()


class IconsStage(Stage):
    title = "Icons"
    markers = {"own_shop": "\ticon:", "shop_file": "texture :", "own_mm": "",
               "mm_file": "", "pictures": "\ticon:", "layers": "\ticon:"}
    SLOTS = {"shop": ("icon_png", ICON_SIZE, "paint shop icon"),
             "mm": ("mod_icon", MOD_ICON_SIZE, "Mod Manager picture")}

    def build(self) -> None:
        spec = self.project.spec
        spec.picture_view = spec.picture_view or PictureView()
        self._painted, self._painted_key = None, None
        self.own_box, self.file_btn, self.file_info = {}, {}, {}
        for slot, question, title in (("shop", "Own shop icon?", "Your shop icon"),
                                      ("mm", "Own Mod Manager picture?", "Your Mod Manager picture")):
            field, size, label = self.SLOTS[slot]
            box = QCheckBox("Yes, I made one")
            box.setChecked(bool(getattr(spec, field)))
            box.toggled.connect(lambda on, sl=slot: self.own_changed(sl, on))
            self.own_box[slot] = box
            holder = QWidget()
            hl = QVBoxLayout(holder)
            hl.setContentsMargins(0, 0, 0, 0)
            btn = QPushButton("Choose PNG or JPG…")
            btn.clicked.connect(lambda _=False, sl=slot: self.pick_file(sl))
            info = QLabel(getattr(spec, field) or "None chosen yet.")
            info.setWordWrap(True)
            hl.addWidget(btn)
            hl.addWidget(info)
            self.file_btn[slot], self.file_info[slot] = btn, info
            self.flow.add(Diamond(f"own_{slot}", question, box, TIPS[f"own_{slot}"]["why"],
                                  TIPS[f"own_{slot}"]["flyout"]))
            self.flow.add(Bubble(f"{slot}_file", title, holder,
                                 f"Best at exactly {size[0]} x {size[1]}.",
                                 TIPS[f"{slot}_file"]["flyout"], width=240))

        pics = QWidget()
        pl = QVBoxLayout(pics)
        pl.setContentsMargins(0, 0, 0, 0)
        self.preview = PicturePreview()
        self.preview.view = spec.picture_view
        self.preview.moved.connect(self.view_moved)
        self.shop_preview = QLabel()
        self.shop_preview.setFixedSize(*ICON_SIZE)
        self.shop_preview.setObjectName("picturePreview")
        self.reset_btn = QPushButton("Back to the middle")
        self.reset_btn.clicked.connect(self.reset_view)
        self.match_btn = QPushButton("Match shop to Mod Manager")
        self.match_btn.setToolTip("Clears every Ctrl fine-tune, so the shop icon follows the "
                                  "Mod Manager picture again.")
        self.match_btn.clicked.connect(self.match_shop)
        pl.addWidget(QLabel(f"Mod Manager ({MOD_ICON_SIZE[0]} x {MOD_ICON_SIZE[1]}, shown larger)"))
        pl.addWidget(self.preview)
        pl.addWidget(QLabel(f"Paint shop ({ICON_SIZE[0]} x {ICON_SIZE[1]}, actual size)"))
        pl.addWidget(self.shop_preview)
        btns = QHBoxLayout()
        btns.addWidget(self.reset_btn)
        btns.addWidget(self.match_btn)
        btns.addStretch(1)
        pl.addLayout(btns)
        self.flow.add(Bubble("pictures", "Your pictures", pics, "",
                             TIPS["pictures"]["flyout"], width=450))
        self.editor = LayerEditor(self.project)
        self.editor.changed.connect(self.render)
        self.preview.layer_picked.connect(self.editor.select)
        self.preview.layer_dragged.connect(self.editor.drag)
        self.preview.dropped.connect(self.editor.add_sticker)
        self.preview.shop_layer_dragged.connect(self.editor.shop_drag)
        self.preview.shop_layer_scaled.connect(self.editor.shop_scale)
        self.preview.shop_panned.connect(self.shop_pan)
        self.preview.shop_zoomed.connect(self.shop_zoom)
        self.flow.add(Bubble("layers", "Text & stickers", self.editor,
                             "On the automatic pictures only. Drag them on the picture, "
                             "or drop a PNG from your file manager onto it.",
                             TIPS["layers"]["flyout"], width=380))
        for slot in self.SLOTS:
            self.flow.set_shown(f"{slot}_file", self.own_box[slot].isChecked())

    def restore(self) -> None:
        for slot in self.SLOTS:
            path = getattr(self.project.spec, self.SLOTS[slot][0])
            if path:
                self.set_file(slot, path)
        self.render()

    # --- own pictures ---------------------------------------------------------
    def own_changed(self, slot: str, on: bool) -> None:
        field = self.SLOTS[slot][0]
        if not on:
            setattr(self.project.spec, field, None)
            self.file_info[slot].setText("None chosen yet.")
            self.flow.node(f"{slot}_file").set_error("")
        self.flow.set_shown(f"{slot}_file", on)
        self.on_focus(f"own_{slot}")
        self.refresh()

    def pick_file(self, slot: str) -> None:
        path = choose_file(self, "pictures", "Choose your picture", PICTURE_FILTER)
        if path:
            self.set_file(slot, path)

    def set_file(self, slot: str, path: str) -> None:
        from PIL import Image
        field, size, label = self.SLOTS[slot]
        node = self.flow.node(f"{slot}_file")
        try:
            with Image.open(path) as img:
                got = img.size
        except OSError:
            setattr(self.project.spec, field, None)
            self.file_info[slot].setText("None chosen yet.")
            node.set_error("That file isn't a picture Mod Tutor can open.")
        else:
            setattr(self.project.spec, field, path)
            name = path.replace("\\", "/").rsplit("/", 1)[-1]
            if got == size:
                note = "Exact size."
            else:
                note = (f"It's {got[0]} x {got[1]}; Mod Tutor will fit it to {size[0]} x {size[1]}"
                        + (", trimming the edges to match the shape." if
                           abs(got[0] / got[1] - size[0] / size[1]) > 0.02 else "."))
            self.file_info[slot].setText(f"{name}\n{note}")
            node.set_error("")
        self.on_focus(f"{slot}_file")
        self.refresh()

    # --- automatic pictures -----------------------------------------------------
    def view_moved(self) -> None:
        self.project.spec.picture_view = self.preview.view
        self.render()

    def reset_view(self) -> None:
        self.preview.view = PictureView()
        self.view_moved()

    # --- shop icon fine-tuning (Ctrl) ---------------------------------------------
    def _tweak(self) -> ShopTweak:
        spec = self.project.spec
        if spec.shop_tweak is None:
            spec.shop_tweak = ShopTweak()
        return spec.shop_tweak

    def shop_pan(self, fx: float, fy: float) -> None:
        """Ctrl + drag on the background: move the skin behind the shop icon only."""
        size = 1000
        l, t, r, b = crop_box(size, ICON_SIZE, view_for(self.project.spec, shop=True))
        tw = self._tweak()
        tw.dx -= fx * (r - l) / size
        tw.dy -= fy * (b - t) / size
        self.render()

    def shop_zoom(self, steps: float) -> None:
        tw = self._tweak()
        tw.scale = min(max(tw.scale * (1.15 ** steps), 0.25), 8.0)
        self.render()

    def match_shop(self) -> None:
        self.project.spec.shop_tweak = None
        for layer in self.project.spec.layers:
            layer.shop_dx, layer.shop_dy, layer.shop_scale = 0.0, 0.0, 1.0
        self.editor.fill()
        self.render()

    def painted(self):
        """The skin as the game paints it, cached until the skin or colors change."""
        spec = self.project.spec
        if not spec.skin_png:
            return None
        mask = spec.mask or ColorMask()
        key = (spec.skin_png, spec.mode, spec.base_color, mask.red, mask.green, mask.blue)
        if key != self._painted_key:
            from PIL import Image
            try:
                with Image.open(spec.skin_png) as img:
                    self._painted = painted_skin(img, spec)
            except OSError:
                self._painted = None
            self._painted_key = key
        return self._painted

    def picture(self, slot: str):
        from PIL import Image
        spec = self.project.spec
        field, size, _label = self.SLOTS[slot]
        own = getattr(spec, field)
        if own:
            try:
                with Image.open(own) as img:
                    bg = tuple(int(v * 255) for v in spec.base_color) + (255,)
                    return _fit(img, size, bg)
            except OSError:
                return None
        painted = self.painted()
        if painted is None:
            return None
        pic = auto_picture(None, spec, size, view_for(spec, shop=(slot == "shop")), painted)
        boxes = draw_layers(pic, spec.layers, shop=(slot == "shop"))
        if slot == "mm":
            self.preview.boxes = boxes
        else:
            self.shop_boxes = boxes
        return pic

    def render(self) -> None:
        if not hasattr(self, "preview"):
            return
        spec = self.project.spec
        both_own = bool(spec.icon_png and spec.mod_icon)
        self.preview.draggable = not spec.mod_icon
        self.preview.setCursor(Qt.ArrowCursor if spec.mod_icon else Qt.OpenHandCursor)
        self.reset_btn.setEnabled(not both_own)
        self.match_btn.setEnabled(not (spec.icon_png or spec.mod_icon))
        self.preview.boxes = []
        self.shop_boxes = []
        if getattr(self, "_layers_shown", True) != (not both_own):
            self._layers_shown = not both_own
            self.flow.set_shown("layers", not both_own)
            self.flow.layout_flow()
        node = self.flow.node("pictures")
        if both_own:
            node.rule.setText("Both are your own pictures, so there's nothing to drag.")
        else:
            node.rule.setText("Drag to choose what shows. Scroll to zoom. Hold Ctrl while "
                              "dragging or scrolling to fine-tune the shop icon only.")
        node.rule.show()
        for slot, label in (("mm", self.preview), ("shop", self.shop_preview)):
            pic = self.picture(slot)
            if pic is None:
                label.setPixmap(QPixmap())
                label.setText("Choose a skin first (stage 2).")
            else:
                pix = to_pixmap(pic)
                if label is self.preview:
                    pix = pix.scaled(label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    self._mark_selected(pix, self.preview.boxes, MOD_ICON_SIZE)
                else:
                    self._mark_selected(pix, self.shop_boxes, ICON_SIZE)
                label.setPixmap(pix)

    def _mark_selected(self, pix: QPixmap, boxes: list, size: tuple) -> None:
        """A dashed box around the selected layer, on screen only (never in the mod)."""
        sel = self.editor.sel
        box = next((b for i, b in boxes if i == sel), None)
        own = self.project.spec.mod_icon if size == MOD_ICON_SIZE else self.project.spec.icon_png
        if box is None or own:
            return
        k = pix.width() / size[0]
        l, t, r, b = (v * k for v in box)
        painter = QPainter(pix)
        painter.setPen(QPen(QColor("#ffd54a"), 1.5, Qt.DashLine))
        painter.drawRect(int(l) - 3, int(t) - 3, int(r - l) + 6, int(b - t) + 6)
        painter.end()

    def shown(self) -> None:
        self.render()
        super().shown()

    def refresh(self) -> None:
        super().refresh()
        spec = self.project.preview_spec()
        text = self.project.live_text()
        text += (f"\n// ---- /material/ui/accessory/{spec.id}.mat "
                 f"(links icon: \"{spec.id}\" to the picture) ----\n{ui_mat_text(spec.id)}")
        self.live.show_file(self.project.paint_job_path(), text, self.markers.get(self.current, ""))
        self.render()

    def check(self) -> str:
        spec = self.project.spec
        for slot in self.SLOTS:
            field, _size, label = self.SLOTS[slot]
            if self.own_box[slot].isChecked() and not getattr(spec, field):
                return f"Choose your {label}, or untick \"Yes, I made one\"."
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

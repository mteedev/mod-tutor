"""Stage 5, Icons: own pictures or automatic ones, with drag and zoom. Headless."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PIL import Image
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication

from modtutor.core.paintjob import build_paintjob
from modtutor.ui.app import MainWindow
from modtutor.ui.stages import IconsStage, Project
from modtutor.ui.theme import apply_theme
from modtutor.ui.tips import TIPS


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a, "light", save=False)
    return a


@pytest.fixture(autouse=True)
def private_settings(tmp_path):
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "settings"))
    yield


@pytest.fixture
def skin(tmp_path):
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    img.paste((255, 0, 0, 255), (0, 0, 256, 128))           # red top, see-through bottom
    path = tmp_path / "skin.png"
    img.save(path)
    return str(path)


@pytest.fixture
def stage(app, skin):
    p = Project()
    s = p.spec
    s.truck, s.cabins = "example.hauler", ["a.example.hauler.cabin"]
    s.id, s.name, s.skin_png, s.base_color = "test", "Test", skin, (0.0, 0.0, 1.0)
    st = IconsStage(p)
    st.shown()
    return st


def shown(stage, key):
    return next(item for k, _n, item in stage.flow.nodes if k == key).isVisible()


def test_teaching_text_for_every_node():
    for key in IconsStage.markers:
        assert TIPS[key]["booster"] and TIPS[key]["flyout"]
    assert TIPS["own_shop"]["why"] and TIPS["own_mm"]["why"]


def test_automatic_by_default(stage):
    assert not shown(stage, "shop_file") and not shown(stage, "mm_file")
    assert not stage.preview.pixmap().isNull() and not stage.shop_preview.pixmap().isNull()
    assert stage.check() == ""


def test_live_file_shows_the_mat_link(stage):
    text = stage.live.text.toPlainText()
    assert 'icon: "test"' in text and 'texture : "test.tobj"' in text


def test_drag_and_zoom_change_the_view(stage):
    before = stage.project.spec.picture_view
    stage.preview.zoom_by(4)
    assert stage.project.spec.picture_view.zoom > before.zoom
    stage.preview.drag_by(0, 60)                         # drag down: see higher up the skin
    assert stage.project.spec.picture_view.cy < 0.5
    stage.reset_view()
    assert stage.project.spec.picture_view.zoom == 1 and stage.project.spec.picture_view.cy == 0.5


def test_own_icon_needs_a_file(stage, tmp_path):
    stage.own_box["shop"].setChecked(True)
    assert shown(stage, "shop_file")
    assert "Choose your paint shop icon" in stage.check()
    pic = tmp_path / "icon.png"
    Image.new("RGB", (512, 128), (0, 200, 0)).save(pic)
    stage.set_file("shop", str(pic))
    assert stage.project.spec.icon_png == str(pic)
    assert "512 x 128" in stage.file_info["shop"].text() and "trimming" not in stage.file_info["shop"].text()
    assert stage.check() == ""
    stage.own_box["shop"].setChecked(False)
    assert stage.project.spec.icon_png is None and not shown(stage, "shop_file")


def test_bad_file_is_explained(stage, tmp_path):
    stage.own_box["mm"].setChecked(True)
    bad = tmp_path / "nope.png"
    bad.write_text("not a picture")
    stage.set_file("mm", str(bad))
    assert "isn't a picture" in stage.flow.node("mm_file").error.text()
    assert stage.project.spec.mod_icon is None


def test_both_own_disables_dragging(stage, tmp_path):
    for slot, size in (("shop", (256, 64)), ("mm", (276, 162))):
        pic = tmp_path / f"{slot}.png"
        Image.new("RGB", size, (9, 9, 9)).save(pic)
        stage.own_box[slot].setChecked(True)
        stage.set_file(slot, str(pic))
    assert not stage.preview.draggable
    assert "nothing to drag" in stage.flow.node("pictures").rule.text()


def test_builder_uses_the_chosen_view(stage, tmp_path):
    spec = stage.project.spec
    stage.preview.zoom_by(10)
    stage.preview.drag_by(0, 400)                        # all the way to the red top
    r = build_paintjob(spec)
    jpg = next(f for f in r.files if f.path == "/mod_icon.jpg")
    from io import BytesIO
    img = Image.open(BytesIO(jpg.data)).convert("RGB")
    red, green, blue = img.getpixel((138, 81))
    assert red > 200 and blue < 60


def test_window_has_the_icons_stage(app):
    win = MainWindow(app, profiles_root=None, bundled_root=None)
    assert isinstance(win.stages[4], IconsStage)


# ---- project files in the window -------------------------------------------

def test_save_and_open_brings_every_answer_back(app, skin, tmp_path):
    from modtutor.ui.app import MainWindow
    win = MainWindow(app, profiles_root=None, bundled_root=None)
    win.ask = lambda: "discard"
    win.new_project()
    p = win.project
    p.game, p.spec.truck, p.spec.cabins = "ats", "example.hauler", ["a.example.hauler.cabin"]
    names = win.stages[2]
    names.id_edit.setText("test")
    names.name_edit.setText("Test Job")
    names.author_edit.setText("Nerdy Pappy")
    win.stages[1].set_skin(skin)
    win.stages[3].finish.buttons["metallic"].click()
    win.stages[3].sliders["flake_shininess"].slider.setValue(77)
    win.stages[4].preview.zoom_by(5)
    assert win.dirty()
    path = str(tmp_path / "test.mtproj")
    assert win.save_project(path) and not win.dirty()

    win2 = MainWindow(app, profiles_root=None, bundled_root=None)
    win2.ask = lambda: "discard"
    assert win2.open_project(path)
    q = win2.project
    assert q.spec.name == "Test Job" and q.spec.author == "Nerdy Pappy"
    assert win2.stages[2].author_edit.text() == "Nerdy Pappy"
    assert q.finish == "metallic" and win2.stages[3].sliders["flake_shininess"].value == 77
    assert win2.stages[3].finish.value == "metallic"
    assert q.spec.picture_view.zoom > 1
    assert "Hand-built" in win2.stages[1].live.path.text()
    assert not win2.dirty()
    from modtutor.ui.app import recent_projects
    assert recent_projects()[0] == path


def test_unsaved_changes_are_asked_about(app, tmp_path):
    from modtutor.ui.app import MainWindow
    win = MainWindow(app, profiles_root=None, bundled_root=None)
    win.new_project()
    win.stages[2].name_edit.setText("Changed")
    asked = []
    win.ask = lambda: asked.append(1) or "cancel"
    win.new_project()
    assert asked and win.project.spec.name == "Changed"        # cancel keeps the work
    win.ask = lambda: "discard"
    win.new_project()
    assert win.project.spec.name == ""


def test_author_shows_the_manifest(app):
    from modtutor.ui.stages import NameItStage, Project
    st = NameItStage(Project())
    st.id_edit.setText("test")
    st.name_edit.setText("Test")
    st.author_edit.setText("Nerdy Pappy")
    assert st.live.path.text().endswith("/manifest.sii")
    assert st.live.highlighted.strip() == 'author: "Nerdy Pappy"'
    st.on_focus("name")
    assert st.live.path.text().endswith(".sii") and "paint_job" in st.live.path.text()
    st.author_edit.setText('Say "hi"')
    assert "double quotes" in st.check()


# ---- the picture editor (step 17) -------------------------------------------

def test_starting_layout_draws_name_and_author(stage):
    stage.project.spec.name, stage.project.spec.author = "Wide White", "Nerdy Pappy"
    stage.editor.use_starting_layout()
    assert [l.text for l in stage.project.spec.layers] == ["Wide White", "by Nerdy Pappy"]
    assert stage.editor.list.count() == 2
    assert len(stage.preview.boxes) == 2                 # both drawn on the Mod Manager picture
    assert stage.editor.panels.currentIndex() == 1       # text settings showing


def test_editing_a_text_layer(stage):
    stage.editor.add_text()
    stage.editor.text_edit.setText("KW W900")
    stage.editor.text_size.slider.setValue(40)
    stage.editor.text_shop.setChecked(False)
    layer = stage.project.spec.layers[-1]
    assert layer.text == "KW W900" and layer.size == 0.4 and not layer.on_shop
    assert stage.editor.list.item(0).text() == "Text: KW W900"


def test_click_selects_and_drag_moves_a_layer(stage):
    stage.editor.add_text()
    stage.editor.select(-1)
    (_i, (l, t, r, b)), = stage.preview.boxes
    k = stage.preview.width() / 276
    cx, cy = (l + r) / 2 * k, (t + b) / 2 * k
    assert stage.preview.layer_at(cx, cy) == 0
    stage.preview.layer_picked.emit(stage.preview.layer_at(cx, cy))
    assert stage.editor.sel == 0
    x0 = stage.project.spec.layers[0].x
    stage.preview.layer_dragged.emit(0, -0.1, 0.0)
    assert abs(stage.project.spec.layers[0].x - (x0 - 0.1)) < 1e-9
    assert stage.preview.layer_at(1, 1) == -1            # background: pans instead


def test_layer_order_and_delete(stage, tmp_path):
    badge = tmp_path / "badge.png"
    Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(badge)
    stage.editor.add_text()
    stage.editor._add(__import__("modtutor.core.pictures", fromlist=["x"]).StickerLayer(path=str(badge)))
    kinds = lambda: [l.kind for l in stage.project.spec.layers]
    assert kinds() == ["text", "sticker"]
    assert stage.editor.panels.currentIndex() == 2       # sticker settings
    stage.editor.move(-1)
    assert kinds() == ["sticker", "text"] and stage.editor.sel == 0
    stage.editor.delete()
    assert kinds() == ["text"]


def test_font_list_offers_computer_fonts(stage, monkeypatch):
    import modtutor.ui.stages as S
    monkeypatch.setattr(S, "system_fonts", lambda: [("Fancy Sans", "/fonts/Fancy.ttf")])
    stage.editor.add_text()
    box = stage.editor.font_box
    assert [box.itemText(i) for i in range(3)] == ["Bebas Neue", "Pacifico", "Barlow Bold"]
    monkeypatch.setattr(box, "showPopup", lambda: None)
    stage.editor._font_chosen(box.count() - 1)           # "More fonts on this computer…"
    i = box.findData("/fonts/Fancy.ttf")
    assert i > 0
    box.setCurrentIndex(i)
    stage.editor._font_chosen(i)
    assert stage.project.spec.layers[-1].font == "/fonts/Fancy.ttf"


def test_editor_hidden_when_both_pictures_are_own(stage, tmp_path):
    for slot, size in (("shop", (256, 64)), ("mm", (276, 162))):
        pic = tmp_path / f"{slot}.png"
        Image.new("RGB", size).save(pic)
        stage.own_box[slot].setChecked(True)
        stage.set_file(slot, str(pic))
    assert not shown(stage, "layers")


# ---- sticker shelf, drag and drop, remembered folders (step 18) --------------

@pytest.fixture
def shelf_stage(app, skin, tmp_path):
    p = Project()
    p.shelf_root = str(tmp_path / "shelf")
    s = p.spec
    s.truck, s.cabins = "example.hauler", ["a.example.hauler.cabin"]
    s.id, s.name, s.skin_png = "test", "Test", skin
    st = IconsStage(p)
    st.shown()
    return st


def badge(tmp_path, name="logo.png", color=(0, 255, 0, 255)):
    path = tmp_path / name
    Image.new("RGBA", (40, 40), color).save(path)
    return str(path)


def test_shelf_starts_empty_with_a_hint(shelf_stage):
    ed = shelf_stage.editor
    assert ed.shelf.count() == 0 and not ed.shelf_empty.isHidden()


def test_added_sticker_goes_on_the_shelf(shelf_stage, tmp_path):
    ed = shelf_stage.editor
    ed.add_sticker(badge(tmp_path))
    assert ed.shelf.count() == 1
    shelved = ed.shelf.item(0).data(Qt.UserRole)
    assert shelved.startswith(shelf_stage.project.shelf_root)
    assert shelf_stage.project.spec.layers[-1].path == shelved     # layer uses the shelf copy
    ed.add_sticker(badge(tmp_path))                                 # same picture again
    assert ed.shelf.count() == 1


def test_click_on_shelf_adds_a_layer(shelf_stage, tmp_path):
    ed = shelf_stage.editor
    ed.add_sticker(badge(tmp_path))
    ed.shelf_clicked(ed.shelf.item(0))
    assert [l.kind for l in shelf_stage.project.spec.layers] == ["sticker", "sticker"]


def test_remove_from_shelf(shelf_stage, tmp_path):
    ed = shelf_stage.editor
    ed.add_sticker(badge(tmp_path, "a.png"))
    ed.add_sticker(badge(tmp_path, "b.png", (255, 0, 0, 255)))
    assert ed.shelf.count() == 2
    ed.shelf.setCurrentRow(0)
    ed.remove_shelved()
    assert ed.shelf.count() == 1
    assert os.path.isfile(badge(tmp_path, "a.png"))                # the original is untouched


def test_drop_a_picture_onto_the_preview(shelf_stage, tmp_path):
    shelf_stage.preview.dropped.emit(badge(tmp_path), 0.2, 0.3)
    layer = shelf_stage.project.spec.layers[-1]
    assert layer.kind == "sticker" and (layer.x, layer.y) == (0.2, 0.3)
    assert shelf_stage.editor.shelf.count() == 1


def test_only_pictures_are_accepted_as_drops(app):
    from PySide6.QtCore import QMimeData, QUrl
    from modtutor.ui.stages import PicturePreview
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile("/tmp/readme.txt"), QUrl.fromLocalFile("/tmp/logo.PNG")])
    assert PicturePreview.dropped_picture(mime) == "/tmp/logo.PNG"
    mime.setUrls([QUrl.fromLocalFile("/tmp/readme.txt")])
    assert PicturePreview.dropped_picture(mime) == ""


def test_dialogs_remember_their_folder(app, tmp_path):
    from modtutor.ui.stages import remember_folder, start_folder
    assert start_folder("skins") == ""
    remember_folder("skins", str(tmp_path / "skin.png"))
    assert start_folder("skins") == str(tmp_path)
    assert start_folder("stickers") == ""                          # each kind keeps its own


def test_library_shelf(tmp_path):
    from modtutor.core.library import add_to_shelf, remove_from_shelf, shelf_stickers
    root = str(tmp_path / "shelf")
    a = add_to_shelf(badge(tmp_path, "logo.png"), root)
    b = add_to_shelf(badge(tmp_path / ".." / tmp_path.name, "logo.png", (1, 2, 3, 255)), root)
    assert a != b and os.path.basename(b) == "logo-2.png"          # same name, other picture
    assert add_to_shelf(a, root) == a                              # already on the shelf
    remove_from_shelf(str(tmp_path / "logo.png"), root)            # not a shelf file: ignored
    assert os.path.isfile(tmp_path / "logo.png")
    remove_from_shelf(a, root)
    assert shelf_stickers(root) == [b]


# ---- Ctrl fine-tuning of the shop icon --------------------------------------

def test_ctrl_drag_moves_a_layer_on_the_shop_icon_only(stage):
    stage.editor.add_text()
    layer = stage.project.spec.layers[0]
    x0 = layer.x
    (_i, mm_before), = stage.preview.boxes
    (_i, shop_before), = stage.shop_boxes
    stage.preview.shop_layer_dragged.emit(0, -0.2, 0.0)
    (_i, mm_after), = stage.preview.boxes
    (_i, shop_after), = stage.shop_boxes
    assert layer.x == x0 and mm_after == mm_before              # Mod Manager untouched
    assert shop_after[0] < shop_before[0]                       # shop icon moved left
    assert "(shop icon fine-tuned)" in stage.editor.list.item(0).text()
    stage.preview.layer_dragged.emit(0, 0.1, 0.0)               # plain drag: both move,
    assert abs(layer.shop_dx + 0.2) < 1e-9                      # the tweak stays on top


def test_ctrl_scroll_sizes_a_layer_on_the_shop_icon_only(stage):
    stage.editor.add_text()
    layer = stage.project.spec.layers[0]
    stage.preview.shop_layer_scaled.emit(0, -3)
    assert layer.size == 0.22 and layer.shop_scale < 1


def test_ctrl_pan_and_zoom_the_shop_background_only(stage):
    view = stage.project.spec.picture_view
    stage.preview.shop_panned.emit(0.0, 0.3)
    stage.preview.shop_zoomed.emit(2)
    t = stage.project.spec.shop_tweak
    assert t.dy < 0 and t.scale > 1 and stage.project.spec.picture_view == view


def test_match_shop_clears_every_tweak(stage):
    stage.editor.add_text()
    stage.preview.shop_layer_dragged.emit(0, 0.1, 0.1)
    stage.preview.shop_zoomed.emit(2)
    stage.match_shop()
    layer = stage.project.spec.layers[0]
    assert stage.project.spec.shop_tweak is None
    assert (layer.shop_dx, layer.shop_dy, layer.shop_scale) == (0.0, 0.0, 1.0)
    assert "fine-tuned" not in stage.editor.list.item(0).text()


def test_tweaks_reach_the_built_shop_icon_and_project_file(stage, tmp_path):
    from io import BytesIO
    from modtutor.core.project import load_project, save_project
    from modtutor.core.textures import dds_bytes  # noqa: F401  (only to be sure it imports)
    stage.editor.add_text()
    stage.preview.shop_layer_dragged.emit(0, 0.1, 0.0)
    stage.preview.shop_zoomed.emit(1)
    path = str(tmp_path / "p.mtproj")
    save_project(path, {"game": "ats"}, stage.project.spec)
    _m, back, _p = load_project(path)
    assert back.layers[0].shop_dx == 0.1 and back.shop_tweak.scale > 1

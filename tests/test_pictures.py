"""Automatic pictures: painted the way the game shows the skin, cut to each size."""
from PIL import Image

from modtutor.core.paintjob import ColorMask, PaintJobSpec
from modtutor.core.pictures import (PictureView, auto_picture, crop_box,
                                    painted_skin)


def spec(**kw):
    base = dict(truck="example.hauler", cabins=["a.example.hauler.cabin"], skin_png="",
                id="test", name="Test")
    base.update(kw)
    return PaintJobSpec(**base)


def bands():
    """Top half red, bottom half fully see-through."""
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    img.paste((255, 0, 0, 255), (0, 0, 256, 128))
    return img


def test_plain_see_through_shows_base_color():
    out = painted_skin(bands(), spec(base_color=(0.0, 0.0, 1.0)), size=256)
    assert out.getpixel((10, 10)) == (255, 0, 0)
    assert out.getpixel((10, 200)) == (0, 0, 255)


def test_color_mask_shows_picked_colors_not_raw_mask():
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 255))
    img.paste((255, 0, 0, 255), (0, 0, 256, 64))
    img.paste((0, 255, 0, 255), (0, 64, 256, 128))
    img.paste((0, 0, 255, 255), (0, 128, 256, 192))
    s = spec(mode="colormask", base_color=(1.0, 1.0, 0.0),
             mask=ColorMask(red=(1.0, 0.0, 1.0), green=(1.0, 0.5, 0.0), blue=(0.0, 1.0, 1.0)))
    out = painted_skin(img, s, size=256)
    assert out.getpixel((5, 30)) == (255, 0, 255)       # red areas -> 2nd picker
    assert out.getpixel((5, 90)) == (255, 128, 0)       # green -> 3rd
    assert out.getpixel((5, 150)) == (0, 255, 255)      # blue -> 4th
    assert out.getpixel((5, 220)) == (255, 255, 0)      # black -> base


def test_crop_box_keeps_shape_and_stays_inside():
    l, t, r, b = crop_box(1024, (256, 64), PictureView())
    assert (r - l) / (b - t) == 4
    assert (l, r) == (0, 1024)
    l, t, r, b = crop_box(1024, (276, 162), PictureView(cx=0.0, cy=1.0, zoom=2))
    assert l == 0 and b == 1024 and abs((r - l) - 512) < 1e-9


def test_same_view_both_sizes():
    view = PictureView(cx=0.5, cy=0.25, zoom=1)
    shop = auto_picture(bands(), spec(), (256, 64), view)
    mm = auto_picture(bands(), spec(), (276, 162), view)
    assert shop.size == (256, 64) and mm.size == (276, 162)
    assert shop.getpixel((128, 32))[0] > 200 and mm.getpixel((138, 40))[0] > 200


def test_flat_picture_gets_a_backdrop():
    white = Image.new("RGBA", (256, 256), (255, 255, 255, 255))
    pic = auto_picture(white, spec(), (256, 64))
    assert pic.getpixel((128, 32)) == (255, 255, 255)   # middle untouched
    assert pic.getpixel((0, 0))[0] < 220                # edges shaded, so it reads as a tile


# ---- text and sticker layers ------------------------------------------------
import json                                                      # noqa: E402
import os                                                        # noqa: E402

from modtutor.core.pictures import (BUNDLED_FONTS, MIN_TEXT_PX, StickerLayer,  # noqa: E402
                                    TextLayer, draw_layers, font_path, starting_layout)
from modtutor.core.project import load_project, save_project      # noqa: E402


def test_bundled_fonts_ship_with_licenses():
    for name, fname in BUNDLED_FONTS.items():
        assert os.path.isfile(font_path(name)), name
    folder = os.path.dirname(font_path("Pacifico"))
    assert sorted(f for f in os.listdir(folder) if f.startswith("OFL-")) == [
        "OFL-Barlow.txt", "OFL-BebasNeue.txt", "OFL-Pacifico.txt"]


def test_missing_font_falls_back():
    assert font_path("/no/such/font.ttf").endswith("Barlow-Bold.ttf")


def test_text_lands_where_asked_on_both_sizes():
    layer = TextLayer(text="KW W900", font="Bebas Neue", size=0.3, x=0.96, y=0.8, align="right",
                      color=(1.0, 0.0, 0.0), shadow=False, outline=0)
    for size in ((276, 162), (256, 64)):
        pic = Image.new("RGB", size, (0, 0, 255))
        (_i, (l, t, r, b)), = draw_layers(pic, [layer], shop=size == (256, 64))
        W, H = size
        assert r <= W and r > W * 0.85 and b <= H and t > H * 0.4
        assert any(pic.getpixel((x, y))[0] > 200 for x in range(l, r) for y in range(t, b))


def test_long_text_shrinks_to_fit_but_not_below_minimum():
    layer = TextLayer(text="A very long paint job title that will not fit", size=0.5)
    pic = Image.new("RGB", (276, 162))
    (_i, (l, t, r, b)), = draw_layers(pic, [layer])
    assert r - l <= 276
    tiny = Image.new("RGB", (256, 64))
    (_i, (l, t, r, b)), = draw_layers(tiny, [TextLayer(text="Hi", size=0.01)])
    assert b - t >= MIN_TEXT_PX * 0.5            # cap height of a 10 px font


def test_layers_can_skip_the_shop_icon():
    layers = starting_layout("Wide White", "Nerdy Pappy")
    assert [l.on_shop for l in layers] == [True, False]
    assert draw_layers(Image.new("RGB", (256, 64)), layers, shop=True)[0][0] == 0
    assert len(draw_layers(Image.new("RGB", (256, 64)), layers, shop=True)) == 1
    assert len(draw_layers(Image.new("RGB", (276, 162)), layers)) == 2


def test_sticker(tmp_path):
    badge = tmp_path / "badge.png"
    Image.new("RGBA", (100, 100), (0, 255, 0, 255)).save(badge)
    pic = Image.new("RGB", (276, 162), (0, 0, 0))
    (_i, (l, t, r, b)), = draw_layers(pic, [StickerLayer(path=str(badge), size=0.5, x=0.5, y=0.5)])
    assert (r - l, b - t) == (81, 81)
    assert pic.getpixel((138, 81)) == (0, 255, 0)
    assert draw_layers(pic, [StickerLayer(path=str(tmp_path / "gone.png"))]) == []


def test_layers_survive_a_project_file_and_a_moved_folder(tmp_path):
    a = tmp_path / "a"
    a.mkdir()
    badge = a / "badge.png"
    Image.new("RGBA", (10, 10)).save(badge)
    s = spec(layers=starting_layout("Wide White", "Nerdy Pappy") +
             [StickerLayer(path=str(badge)), TextLayer(font="/elsewhere/Fancy.ttf")])
    save_project(str(a / "p.mtproj"), {"game": "ats"}, s)
    b = tmp_path / "b"
    a.rename(b)
    _meta, back, problems = load_project(str(b / "p.mtproj"))
    assert back.layers[0] == s.layers[0] and back.layers[2].path == str(b / "badge.png")
    assert isinstance(back.layers[2], StickerLayer) and isinstance(back.layers[0].color, tuple)
    assert any("Fancy.ttf" in p for p in problems)


def test_builder_draws_layers_on_automatic_pictures_only(tmp_path):
    from io import BytesIO
    from modtutor.core.paintjob import build_paintjob
    skin = tmp_path / "skin.png"
    Image.new("RGBA", (256, 256), (0, 0, 255, 255)).save(skin)
    layer = TextLayer(text="XX", size=0.6, color=(1.0, 0.0, 0.0), shadow=False, outline=0)
    r = build_paintjob(spec(skin_png=str(skin), layers=[layer]))
    jpg = next(f for f in r.files if f.path == "/mod_icon.jpg")
    img = Image.open(BytesIO(jpg.data)).convert("RGB")
    assert any(img.getpixel((x, 81))[0] > 180 for x in range(100, 176))


def test_shop_tweak_only_changes_the_shop_view():
    from modtutor.core.pictures import ShopTweak, view_for
    s = spec(picture_view=PictureView(0.5, 0.5, 2.0), shop_tweak=ShopTweak(0.1, -0.1, 1.5))
    assert view_for(s) == PictureView(0.5, 0.5, 2.0)
    v = view_for(s, shop=True)
    assert (round(v.cx, 6), round(v.cy, 6), v.zoom) == (0.6, 0.4, 3.0)

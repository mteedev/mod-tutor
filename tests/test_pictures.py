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

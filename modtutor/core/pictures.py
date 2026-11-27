"""
pictures.py - the automatic pictures: the paint shop icon and the Mod Manager picture.

Both come from one design: the part of the skin the user chose (centre and zoom),
shown the way the game would paint it, then cut to each picture's shape.

    view = PictureView(cx=0.5, cy=0.3, zoom=2.0)
    shop = auto_picture(skin, spec, (256, 64), view)
    mm = auto_picture(skin, spec, (276, 162), view)

"The way the game would paint it" means:
    Plain / Metallic  - the skin over the base color (see-through shows the base)
    Color mask        - red, green and blue areas take the picked mask colors,
                        black takes the base color; the raw mask never shows
"""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

PREVIEW_SIZE = 1024        # working copy of the skin; plenty for 276 x 162 pictures
FLAT_LIMIT = 6.0           # below this brightness spread, a picture reads as a blank tile


@dataclass
class PictureView:
    """Which part of the skin the pictures show. cx, cy: centre, 0..1 across the skin.
    zoom 1 = as much of the skin as fits; 2 = twice as close."""
    cx: float = 0.5
    cy: float = 0.5
    zoom: float = 1.0

    def clamped(self) -> "PictureView":
        return PictureView(min(max(self.cx, 0.0), 1.0), min(max(self.cy, 0.0), 1.0),
                           min(max(self.zoom, 1.0), 8.0))


def _rgb255(c) -> tuple:
    return tuple(int(round(v * 255)) for v in c)


def painted_skin(skin: Image.Image, spec, size: int = PREVIEW_SIZE) -> Image.Image:
    """The skin as the game would paint it, as an RGB image (size x size)."""
    img = skin.convert("RGBA")
    if img.size != (size, size):
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    base = Image.new("RGB", img.size, _rgb255(spec.base_color))
    if spec.mode != "colormask":
        return Image.alpha_composite(base.convert("RGBA"), img).convert("RGB")
    from .paintjob import ColorMask
    mask = spec.mask or ColorMask()
    r, g, b, a = img.split()
    out = base
    # One layer per channel, laid on in order: red, then green, then blue.
    for channel, color in ((r, mask.red), (g, mask.green), (b, mask.blue)):
        amount = ImageChops.multiply(channel, a)          # see-through counts as black
        out = Image.composite(Image.new("RGB", img.size, _rgb255(color)), out, amount)
    return out


def crop_box(skin_size: int, out_size: tuple, view: PictureView) -> tuple:
    """The part of a square skin to show for a picture of out_size, as (left, top, right, bottom)."""
    v = view.clamped()
    w, h = out_size
    if w >= h:
        cw = skin_size / v.zoom
        ch = cw * h / w
    else:
        ch = skin_size / v.zoom
        cw = ch * w / h
    left = min(max(v.cx * skin_size - cw / 2, 0), skin_size - cw)
    top = min(max(v.cy * skin_size - ch / 2, 0), skin_size - ch)
    return (left, top, left + cw, top + ch)


def is_flat(img: Image.Image) -> bool:
    """True when a picture is nearly one color (white stripe on white base, for example)."""
    return max(ImageStat.Stat(img.convert("L")).stddev) < FLAT_LIMIT


def add_backdrop(img: Image.Image) -> Image.Image:
    """Shade the edges so a flat picture still reads as a tile, not an empty box."""
    w, h = img.size
    shade = Image.new("L", (w, h), 0)
    border = max(2, min(w, h) // 5)
    ImageDraw.Draw(shade).rectangle((border, border, w - border - 1, h - border - 1), fill=255)
    shade = shade.filter(ImageFilter.GaussianBlur(border / 1.5))
    dark = Image.eval(img, lambda v: int(v * 0.72))
    return Image.composite(img, dark, shade)


def auto_picture(skin: Image.Image, spec, size: tuple, view: PictureView = None,
                 painted: Image.Image = None) -> Image.Image:
    """One automatic picture. Pass `painted` (from painted_skin) to skip repainting."""
    painted = painted or painted_skin(skin, spec)
    box = crop_box(painted.size[0], size, view or PictureView())
    pic = painted.resize(size, Image.Resampling.LANCZOS, box=box)
    return add_backdrop(pic) if is_flat(pic) else pic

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

from dataclasses import dataclass, fields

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


@dataclass
class ShopTweak:
    """Fine-tuning of the skin behind the shop icon only, on top of the shared view:
    dx, dy shift the centre (fractions of the skin), scale multiplies the zoom."""
    dx: float = 0.0
    dy: float = 0.0
    scale: float = 1.0

    def is_set(self) -> bool:
        return (self.dx, self.dy, self.scale) != (0.0, 0.0, 1.0)


def view_for(spec, shop: bool = False) -> PictureView:
    """The view a picture uses: the shared one, plus the shop tweak for the shop icon."""
    v = spec.picture_view or PictureView()
    t = getattr(spec, "shop_tweak", None)
    if shop and t is not None:
        v = PictureView(v.cx + t.dx, v.cy + t.dy, v.zoom * t.scale)
    return v.clamped()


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


# --------------------------------------------------------------------------
# Text and sticker layers (the picture editor)
# --------------------------------------------------------------------------
import os                                                     # noqa: E402

from PIL import ImageFont                                     # noqa: E402

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
BUNDLED_FONTS = {"Bebas Neue": "BebasNeue-Regular.ttf",       # bold block, for titles
                 "Pacifico": "Pacifico-Regular.ttf",          # script, for fancy skins
                 "Barlow Bold": "Barlow-Bold.ttf"}            # plain, for "by ..." lines
DEFAULT_FONT = "Barlow Bold"
MIN_TEXT_PX = 10          # text never drawn smaller than this, so it stays readable
EDGE = 0.03               # keep layers this far (fraction) inside the picture's edges


@dataclass
class TextLayer:
    """Text on the automatic pictures. Position and size are fractions of the picture,
    so one layout fits both the Mod Manager picture and the shop icon."""
    text: str = "Text"
    font: str = DEFAULT_FONT      # a bundled font's name, or a font file on this computer
    size: float = 0.2             # letter height, as a fraction of the picture's height
    color: tuple = (1.0, 1.0, 1.0)
    outline: float = 0.08         # outline thickness, as a fraction of the letter height
    outline_color: tuple = (0.0, 0.0, 0.0)
    shadow: bool = True
    x: float = 0.5                # where the text sits across (see align)
    y: float = 0.5                # middle of the text, down the picture
    align: str = "center"         # x is the text's left edge, centre or right edge
    on_shop: bool = True          # also on the 256 x 64 shop icon
    shop_dx: float = 0.0          # fine-tuning on the shop icon only (Ctrl + drag/scroll):
    shop_dy: float = 0.0          # added to x and y, and
    shop_scale: float = 1.0       # multiplying the size
    kind: str = "text"


@dataclass
class StickerLayer:
    """A picture (logo, badge) on the automatic pictures."""
    path: str = ""
    size: float = 0.35            # height, as a fraction of the picture's height
    x: float = 0.85
    y: float = 0.25
    align: str = "center"
    on_shop: bool = True
    shop_dx: float = 0.0          # fine-tuning on the shop icon only (Ctrl + drag/scroll):
    shop_dy: float = 0.0          # added to x and y, and
    shop_scale: float = 1.0       # multiplying the size
    kind: str = "sticker"


def shop_tweaked(layer) -> bool:
    return (layer.shop_dx, layer.shop_dy, layer.shop_scale) != (0.0, 0.0, 1.0)


def layer_from_dict(d: dict):
    cls = StickerLayer if d.get("kind") == "sticker" else TextLayer
    names = {f.name for f in fields(cls)}
    d = {k: (tuple(v) if isinstance(v, list) else v) for k, v in d.items() if k in names}
    return cls(**d)


def font_path(name: str) -> str:
    """The file for a font name: bundled fonts by name, others are already file paths.
    A font that's missing (a project from another computer) falls back to Barlow Bold."""
    if name in BUNDLED_FONTS:
        return os.path.join(FONT_DIR, BUNDLED_FONTS[name])
    if name and os.path.isfile(name):
        return name
    return os.path.join(FONT_DIR, BUNDLED_FONTS[DEFAULT_FONT])


def font_missing(name: str) -> bool:
    return bool(name) and name not in BUNDLED_FONTS and not os.path.isfile(name)


def _place(x: float, y: float, align: str, w: int, h: int, W: int, H: int) -> tuple:
    """Top-left corner for a box of w x h, kept inside the picture."""
    left = {"left": x * W, "right": x * W - w}.get(align, x * W - w / 2)
    top = y * H - h / 2
    margin = EDGE * min(W, H)
    left = min(max(left, margin), max(margin, W - w - margin))
    top = min(max(top, margin), max(margin, H - h - margin))
    return int(round(left)), int(round(top))


def _fit_font(layer: TextLayer, W: int, H: int):
    px = max(MIN_TEXT_PX, int(round(layer.size * H)))
    path = font_path(layer.font)
    while True:
        font = ImageFont.truetype(path, px)
        stroke = max(0, int(round(layer.outline * px)))
        l, t, r, b = font.getbbox(layer.text or " ", stroke_width=stroke)
        if r - l <= W * (1 - 2 * EDGE) or px <= MIN_TEXT_PX:
            return font, stroke, (l, t, r, b)
        px -= 1                                        # too wide: shrink to fit


def draw_text(pic: Image.Image, layer: TextLayer) -> tuple:
    """Draw one text layer; returns its box (left, top, right, bottom) in the picture."""
    W, H = pic.size
    font, stroke, (l, t, r, b) = _fit_font(layer, W, H)
    w, h = r - l, b - t
    left, top = _place(layer.x, layer.y, layer.align, w, h, W, H)
    origin = (left - l, top - t)
    if layer.shadow:
        shade = Image.new("L", pic.size, 0)
        off = max(1, int(round(h * 0.06)))
        ImageDraw.Draw(shade).text((origin[0] + off, origin[1] + off), layer.text, font=font,
                                   fill=150, stroke_width=stroke, stroke_fill=150)
        shade = shade.filter(ImageFilter.GaussianBlur(max(1, off)))
        pic.paste(Image.new("RGB", pic.size, (0, 0, 0)), (0, 0), shade)
    ImageDraw.Draw(pic).text(origin, layer.text, font=font, fill=_rgb255(layer.color),
                             stroke_width=stroke, stroke_fill=_rgb255(layer.outline_color))
    return (left, top, left + w, top + h)


def draw_sticker(pic: Image.Image, layer: StickerLayer) -> tuple:
    W, H = pic.size
    try:
        with Image.open(layer.path) as img:
            sticker = img.convert("RGBA")
    except (OSError, ValueError):
        return None
    h = max(4, int(round(layer.size * H)))
    w = max(1, int(round(sticker.size[0] * h / sticker.size[1])))
    if w > W:                                          # never wider than the picture
        h = max(1, int(round(h * W / w)))
        w = W
    sticker = sticker.resize((w, h), Image.Resampling.LANCZOS)
    left, top = _place(layer.x, layer.y, layer.align, w, h, W, H)
    pic.paste(sticker, (left, top), sticker)
    return (left, top, left + w, top + h)


def draw_layers(pic: Image.Image, layers, shop: bool = False) -> list:
    """Draw the layers in order (first = bottom). Returns [(index, box)] for the ones drawn,
    so an editor can tell which layer is under the mouse."""
    from dataclasses import replace
    boxes = []
    for i, layer in enumerate(layers or []):
        if shop and not layer.on_shop:
            continue
        if shop:
            layer = replace(layer, x=min(max(layer.x + layer.shop_dx, 0.0), 1.0),
                            y=min(max(layer.y + layer.shop_dy, 0.0), 1.0),
                            size=layer.size * layer.shop_scale)
        box = draw_sticker(pic, layer) if layer.kind == "sticker" else draw_text(pic, layer)
        if box:
            boxes.append((i, box))
    return boxes


def starting_layout(name: str, author: str) -> list:
    """The one-click layout: the paint job's name big at the bottom right, the author small
    under it. Only the name goes on the shop icon, where space is tight."""
    layers = [TextLayer(text=name or "Paint job name", font="Bebas Neue", size=0.26,
                        x=0.96, y=0.72, align="right")]
    if author:
        layers.append(TextLayer(text=f"by {author}", font="Barlow Bold", size=0.11,
                                x=0.96, y=0.9, align="right", on_shop=False))
    return layers


_SYSTEM_FONTS = None


def font_folders() -> list:
    home = os.path.expanduser("~")
    if os.name == "nt":
        return [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    return ["/usr/share/fonts", "/usr/local/share/fonts", os.path.join(home, ".local/share/fonts"),
            os.path.join(home, ".fonts"), "/Library/Fonts", os.path.join(home, "Library/Fonts")]


def system_fonts(folders=None) -> list:
    """[(display name, file)] for the fonts installed on this computer, found once and
    remembered. Fonts the picture library can't read are skipped."""
    global _SYSTEM_FONTS
    if _SYSTEM_FONTS is not None and folders is None:
        return _SYSTEM_FONTS
    found = {}
    for folder in folders or font_folders():
        for root, _dirs, files in os.walk(folder):
            for f in files:
                if not f.lower().endswith((".ttf", ".otf")):
                    continue
                path = os.path.join(root, f)
                try:
                    family, style = ImageFont.truetype(path, 12).getname()
                except (OSError, ValueError):
                    continue
                name = family if style in ("Regular", "Book", "Normal", "") else f"{family} {style}"
                found.setdefault(name, path)
    result = sorted(found.items(), key=lambda kv: kv[0].lower())
    if folders is None:
        _SYSTEM_FONTS = result
    return result

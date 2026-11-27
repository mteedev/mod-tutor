"""
paintjob.py - build a truck paint job mod from a finished skin PNG.

    spec = PaintJobSpec(truck="peterbilt.389", cabins=["legacy.peterbilt.389.cabin"],
                        skin_png="wide_white.png", id="widewhite",
                        name="Wide White Stripe", author="Nerdy Pappy")
    result = build_paintjob(spec)          # every file, each with a plain-English "why"
    result.write_folder("out/widewhite")   # the hand-built way, as folders and files
    result.write_scs("out/widewhite.scs")  # the packed mod, ready for the mod folder

Every file the builder makes comes back with a short explanation, which is what
the flowchart UI shows in its hand-built view.
"""
from __future__ import annotations

import io
import os
import re
import time
import zipfile
from dataclasses import dataclass, field
from typing import Optional

from PIL import Image, ImageOps

from .textures import dds_bytes, is_power_of_two, tobj_bytes

ID_RULES = ("ID: lowercase letters, numbers and _ only. No capitals, no spaces. "
            "1 to 12 characters.")
NAME_RULES = "Name: what players see in the paint shop. Capitals and spaces are fine."
ID_RE = re.compile(r"^[a-z0-9_]{1,12}$")
SKIN_SIZES = (512, 1024, 2048, 4096)
ICON_SIZE = (256, 64)          # paint shop icon
MOD_ICON_SIZE = (276, 162)     # Mod Manager picture
PAINT_MODES = ("airbrush", "colormask")
MODE_RULES = {
    "airbrush": "Artwork (airbrush): your skin's colors are painted on the truck. Transparent "
                "areas show the base color, which players can change unless it's locked.",
    "colormask": "Color-changing (color mask): paint pure red, green and blue areas on black. "
                 "Each area takes a color players pick in the paint shop; black areas show "
                 "the base color.",
}
METALLIC_RULE = ("Metallic flake can't be combined with color-changing (SCS's rule: flipflake "
                 "cannot be used with colormask). Pick one: Artwork + metallic, or "
                 "color-changing without metallic.")


class BuildError(ValueError):
    """A problem with the inputs, explained in plain English."""


@dataclass
class Metallic:
    """Metallic flake settings (SCS's flipflake). Defaults are SCS's own defaults.
    The *_locked boxes start unticked, so players can change those colors."""
    flip_color: tuple = (1.0, 0.0, 0.0)
    flip_strength: float = 0.27
    flake_color: tuple = (0.0, 1.0, 0.0)
    flake_uvscale: float = 32.0
    flake_density: float = 1.0
    flake_shininess: float = 50.0
    flake_clearcoat_rolloff: float = 2.2
    flip_color_locked: bool = False
    flake_color_locked: bool = False
    flake_noise: str = ""              # empty = the game's own flake texture

    def settings(self) -> dict:
        out = {"flipflake": True, "flip_color": self.flip_color,
               "flip_color_locked": self.flip_color_locked,
               "flip_strength": self.flip_strength, "flake_color": self.flake_color,
               "flake_color_locked": self.flake_color_locked,
               "flake_uvscale": self.flake_uvscale, "flake_density": self.flake_density,
               "flake_shininess": self.flake_shininess,
               "flake_clearcoat_rolloff": self.flake_clearcoat_rolloff}
        if self.flake_noise:
            out["flake_noise"] = self.flake_noise
        return out


# The flake numbers SCS uses on its own metallic paint jobs (its .sui files). Mod Tutor
# starts the Metallic sliders here; the Metallic() defaults above are the wiki's defaults.
SCS_METALLIC_PRESET = {"flip_strength": 0.93, "flake_uvscale": 20.0, "flake_density": 0.6,
                       "flake_shininess": 30.0, "flake_clearcoat_rolloff": 5.0}


@dataclass
class ColorMask:
    """Color-changing settings: the default color for each mask channel and its lock."""
    red: tuple = (1.0, 0.0, 0.0)
    green: tuple = (0.0, 1.0, 0.0)
    blue: tuple = (0.0, 0.0, 1.0)
    red_locked: bool = False
    green_locked: bool = False
    blue_locked: bool = False

    def settings(self) -> dict:
        return {"mask_r_color": self.red, "mask_r_locked": self.red_locked,
                "mask_g_color": self.green, "mask_g_locked": self.green_locked,
                "mask_b_color": self.blue, "mask_b_locked": self.blue_locked}


@dataclass
class PaintJobSpec:
    truck: str                         # truck token, from the profile (never typed by hand)
    cabins: list                       # cabin unit names this skin fits
    skin_png: str                      # path to the finished skin
    id: str                            # internal ID (see ID_RULES)
    name: str                          # paint shop name (see NAME_RULES)
    author: str = ""
    mod_name: str = ""                 # Mod Manager title; defaults to name
    description: str = ""
    version: str = "1.0"
    price: int = 100
    unlock: int = 0
    base_color: tuple = (1.0, 1.0, 1.0)  # white by default; player can change it unless locked
    base_color_locked: bool = False
    alternate_uvset: bool = False      # depends on the template the skin was painted on
    mode: str = "airbrush"             # "airbrush" (artwork) or "colormask" (color-changing)
    mask: Optional[ColorMask] = None   # colormask only; SCS's red/green/blue if missing
    metallic: Optional[Metallic] = None  # airbrush only; written to <id>_metallic.sui
    multiplayer_optional: bool = False
    icon_png: Optional[str] = None     # 256x64 paint shop icon; made from the skin if missing
    mod_icon: Optional[str] = None     # Mod Manager picture; made from the skin if missing
    picture_view: Optional[object] = None  # pictures.PictureView: the part of the skin the
                                           # automatic pictures show (middle if missing)
    shop_tweak: Optional[object] = None   # pictures.ShopTweak: the shop icon's own view tweak
    layers: list = field(default_factory=list)  # pictures.TextLayer / StickerLayer, drawn on
                                                # the automatic pictures, first = bottom


@dataclass
class BuiltFile:
    path: str                          # path inside the mod, e.g. /manifest.sii
    data: bytes
    why: str                           # one line for the teaching pane


@dataclass
class BuildResult:
    spec: PaintJobSpec
    files: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def add(self, path: str, data, why: str) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.files.append(BuiltFile(path, data, why))

    def write_folder(self, folder: str) -> None:
        for f in self.files:
            dest = os.path.join(folder, *f.path.lstrip("/").split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as fh:
                fh.write(f.data)

    def write_scs(self, scs_path: str) -> None:
        """Pack as a ZIP-style .scs (normal deflate compression, like working mods).

        Every entry is written DOS-style (made-by system 0, no file attributes),
        as MS2 and other tools do. The game's zip reader rejects Unix-style
        entries ("Failed to process incompatible zip entry"), which is what
        Python's zipfile writes by default on Linux.
        """
        os.makedirs(os.path.dirname(os.path.abspath(scs_path)), exist_ok=True)
        stamp = time.localtime()[:6]
        with zipfile.ZipFile(scs_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in self.files:
                info = zipfile.ZipInfo(f.path.lstrip("/"), date_time=stamp)
                info.create_system = 0          # MS-DOS / Windows
                info.create_version = 20
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, f.data)
                # Python adds Unix permissions while writing when this is 0; it is
                # only stored in the central directory (written on close), so clear
                # it again here.
                info.external_attr = 0

    def explain(self) -> str:
        lines = [f"{f.path}  ({len(f.data):,} bytes)\n    {f.why}" for f in self.files]
        return "\n".join(lines + [f"note: {n}" for n in self.notes])


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def check_id(id_: str) -> None:
    if not ID_RE.match(id_ or ""):
        bad = []
        if id_ and id_ != id_.lower():
            bad.append("it has capital letters")
        if id_ and " " in id_:
            bad.append("it has spaces")
        if id_ and len(id_) > 12:
            bad.append(f"it is {len(id_)} characters long")
        if id_ and re.search(r"[^a-zA-Z0-9_ ]", id_):
            bad.append("it has characters other than letters, numbers and _")
        reason = "; ".join(bad) or "it is empty"
        raise BuildError(f'The ID "{id_}" won\'t work: {reason}. {ID_RULES}')


def check_spec(spec: PaintJobSpec, profile: Optional[dict] = None) -> list:
    """Raise BuildError on anything that would break the mod; return softer notes."""
    notes = []
    check_id(spec.id)
    if not spec.name.strip():
        raise BuildError(f"Give the paint job a name. {NAME_RULES}")
    if '"' in spec.name:
        raise BuildError('The name can\'t contain double quotes (").')
    if '"' in spec.author:
        raise BuildError('The author can\'t contain double quotes (").')
    if not spec.cabins:
        raise BuildError("Pick at least one cabin this skin fits.")
    if profile is not None:
        if profile.get("truck") != spec.truck:
            raise BuildError(f"The profile is for {profile.get('truck')}, not {spec.truck}.")
        known = {c["unit"] for c in profile.get("cabins", [])}
        unknown = [c for c in spec.cabins if c not in known]
        if unknown:
            raise BuildError(f"Not cabins of {spec.truck}: {', '.join(unknown)}. "
                             f"Known cabins: {', '.join(sorted(known)) or 'none'}.")
    for c in spec.cabins:
        if not c.endswith(f".{spec.truck}.cabin"):
            raise BuildError(f"{c} isn't a cabin of {spec.truck}.")
    if len(spec.base_color) != 3 or not all(0.0 <= v <= 1.0 for v in spec.base_color):
        raise BuildError("Base color needs three values between 0 and 1 (red, green, blue).")
    if spec.price < 0 or spec.unlock < 0:
        raise BuildError("Price and unlock level can't be negative.")
    if spec.mode not in PAINT_MODES:
        raise BuildError(f"Paint mode must be one of: {', '.join(PAINT_MODES)}.")
    if spec.mode == "colormask" and spec.metallic:
        raise BuildError(METALLIC_RULE)
    if spec.mode == "airbrush" and spec.mask:
        notes.append("Mask colors on an artwork (airbrush) skin: SCS does this on some of its "
                     "own paint jobs, but what they change there hasn't been tested yet. "
                     "Check it in game.")
    colors = []
    if spec.mask:
        colors += [("Red mask color", spec.mask.red), ("Green mask color", spec.mask.green),
                   ("Blue mask color", spec.mask.blue)]
    if spec.metallic:
        m = spec.metallic
        colors += [("Flip color", m.flip_color), ("Flake color", m.flake_color)]
        if m.flake_uvscale <= 0:
            raise BuildError("Flake UV scale must be above 0 (SCS's default is 32).")
        for label, v in (("Flip strength", m.flip_strength), ("Flake density", m.flake_density),
                         ("Flake shininess", m.flake_shininess),
                         ("Flake clearcoat rolloff", m.flake_clearcoat_rolloff)):
            if v < 0:
                raise BuildError(f"{label} can't be negative.")
    for label, c in colors:
        if len(c) != 3 or not all(0.0 <= v <= 1.0 for v in c):
            raise BuildError(f"{label} needs three values between 0 and 1 (red, green, blue).")
    return notes


def load_skin(path: str, notes: list, mode: str = "airbrush") -> Image.Image:
    try:
        img = Image.open(path)
        img.load()
    except (OSError, ValueError) as exc:
        raise BuildError(f"Couldn't open the skin image {path}: {exc}") from None
    w, h = img.size
    if w != h or not is_power_of_two(w):
        raise BuildError(f"The skin is {w} x {h}. Templates are square with power-of-two sizes: "
                         f"{', '.join(f'{s} x {s}' for s in SKIN_SIZES)}.")
    if w not in SKIN_SIZES:
        notes.append(f"The skin is {w} x {w}; most templates are 2048 or 4096.")
    if mode == "airbrush" and img.mode not in ("RGBA", "LA", "PA") and "transparency" not in img.info:
        notes.append("The skin has no transparency, so it will cover the whole template area "
                     "and the in-game color picker won't show through.")
    return img.convert("RGBA")


# --------------------------------------------------------------------------
# File contents
# --------------------------------------------------------------------------

def _fmt_color(c) -> str:
    return "(" + ", ".join(f"{v:.6f}" for v in c) + ")"


def manifest_text(spec: PaintJobSpec) -> str:
    lines = ["SiiNunit", "{", "mod_package : .package_name", "{",
             f'\tpackage_version: "{spec.version}"',
             f'\tdisplay_name: "{spec.mod_name or spec.name}"']
    if spec.author:
        lines.append(f'\tauthor: "{spec.author}"')
    lines += ['\tcategory[]: "paint_job"', '\ticon: "mod_icon.jpg"',
              '\tdescription_file: "mod_description.txt"']
    if spec.multiplayer_optional:
        lines.append("\tmp_mod_optional: true")
    lines += ["}", "}", ""]
    return "\n".join(lines)


def paint_job_text(spec: PaintJobSpec) -> str:
    lines = ["SiiNunit", "{",
             f"accessory_paint_job_data : {spec.id}.{spec.truck}.paint_job", "{",
             f'\tname: "{spec.name}"',
             f"\tprice: {spec.price}",
             f"\tunlock: {spec.unlock}",
             f'\ticon: "{spec.id}"',
             "\tstock: false",
             f"\tairbrush: {'true' if spec.mode == 'airbrush' else 'false'}",
             f'\tpaint_job_mask: "/vehicle/truck/upgrade/paintjob/{spec.id}.tobj"',
             f"\tbase_color: {_fmt_color(spec.base_color)}",
             f"\tbase_color_locked: {'true' if spec.base_color_locked else 'false'}",
             f"\talternate_uvset: {'true' if spec.alternate_uvset else 'false'}"]
    if spec.mode == "colormask" or spec.mask:
        lines.append(f'@include "{spec.id}_mask.sui"')
    if spec.metallic:
        lines.append(f'@include "{spec.id}_metallic.sui"')
    lines += [f'\tsuitable_for[]: "{c}"' for c in spec.cabins]
    lines += ["}", "}", ""]
    return "\n".join(lines)


def sui_text(settings: dict) -> str:
    """Settings lines for an @include'd .sui file (metallic or mask)."""
    out = []
    for key, val in settings.items():
        if isinstance(val, bool):
            val = "true" if val else "false"
        elif isinstance(val, (tuple, list)):
            val = _fmt_color(val)
        elif isinstance(val, str):
            val = f'"{val}"'
        out.append(f"\t{key}: {val}")
    return "\n".join(out) + "\n"


def ui_mat_text(id_: str) -> str:
    return f'material : "ui"\n{{\n\ttexture : "{id_}.tobj"\n\ttexture_name : "texture"\n}}\n'


def _fit(img: Image.Image, size: tuple, background) -> Image.Image:
    """Crop-to-fill an image to size over a solid background (keeps the look of the skin)."""
    bg = Image.new("RGBA", size, background)
    fitted = ImageOps.fit(img.convert("RGBA"), size, Image.Resampling.LANCZOS)
    return Image.alpha_composite(bg, fitted)


def _picture(path: Optional[str], skin: Image.Image, size: tuple, spec: PaintJobSpec,
             label: str, notes: list, painted=None) -> Image.Image:
    from .pictures import auto_picture
    if path:
        background = tuple(int(v * 255) for v in spec.base_color) + (255,)
        try:
            return _fit(Image.open(path), size, background)
        except OSError as exc:
            raise BuildError(f"Couldn't open the {label} {path}: {exc}") from None
    from .pictures import draw_layers, view_for
    notes.append(f"No {label} given; made one from the skin, painted the way the game shows it.")
    pic = auto_picture(skin, spec, size, view_for(spec, shop=(size == ICON_SIZE)), painted)
    draw_layers(pic, spec.layers, shop=(size == ICON_SIZE))
    return pic.convert("RGBA")


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------

def build_paintjob(spec: PaintJobSpec, profile: Optional[dict] = None) -> BuildResult:
    notes = check_spec(spec, profile)
    skin = load_skin(spec.skin_png, notes, spec.mode)
    r = BuildResult(spec, notes=notes)
    pj_dir = f"/def/vehicle/truck/{spec.truck}/paint_job"
    livery_dds = f"/vehicle/truck/upgrade/paintjob/{spec.id}.dds"
    icon_dds = f"/material/ui/accessory/{spec.id}.dds"

    r.add("/manifest.sii", manifest_text(spec),
          "Tells the Mod Manager this mod's title, author, version and that it's a paint job.")
    r.add("/mod_description.txt", (spec.description or spec.name) + "\n",
          "The text shown in the Mod Manager's info panel.")
    from .pictures import painted_skin
    painted = None if (spec.mod_icon and spec.icon_png) else painted_skin(skin, spec)
    mod_icon = _picture(spec.mod_icon, skin, MOD_ICON_SIZE, spec, "Mod Manager picture", r.notes,
                        painted)
    buf = io.BytesIO()
    mod_icon.convert("RGB").save(buf, "JPEG", quality=92)
    r.add("/mod_icon.jpg", buf.getvalue(),
          f"The {MOD_ICON_SIZE[0]} x {MOD_ICON_SIZE[1]} picture shown in the Mod Manager.")

    r.add(f"{pj_dir}/{spec.id}.sii", paint_job_text(spec),
          f"The paint job itself. Its unit name {spec.id}.{spec.truck}.paint_job must be "
          f"unique; suitable_for lists the cabins it fits, by their unit names.")
    if spec.mode == "colormask" or spec.mask:
        r.add(f"{pj_dir}/{spec.id}_mask.sui", sui_text((spec.mask or ColorMask()).settings()),
              "The color-changing settings: the starting color for each of the red, green and "
              "blue areas of your skin, and whether players may change it. Pulled into the "
              "paint job by its @include line.")
    if spec.metallic:
        r.add(f"{pj_dir}/{spec.id}_metallic.sui", sui_text(spec.metallic.settings()),
              "Metallic flake settings (flipflake), pulled into the paint job by its @include "
              "line. Only works with artwork (airbrush) skins.")

    icon = _picture(spec.icon_png, skin, ICON_SIZE, spec, "paint shop icon", r.notes, painted)
    r.add(icon_dds, dds_bytes(icon, mipmaps=False),
          f"The {ICON_SIZE[0]} x {ICON_SIZE[1]} picture shown in the paint shop list.")
    r.add(f"/material/ui/accessory/{spec.id}.tobj", tobj_bytes(icon_dds, "icon"),
          "A tiny binary pointer telling the game where the icon picture is. Its byte at "
          "0x28 holds the path length; Mod Tutor counts it so you don't need a hex editor.")
    r.add(f"/material/ui/accessory/{spec.id}.mat", ui_mat_text(spec.id),
          f'Links the paint job\'s icon: "{spec.id}" to the icon picture through the .tobj.')

    r.add(livery_dds, dds_bytes(skin, mipmaps=True),
          f"Your skin, {skin.size[0]} x {skin.size[1]}, with smaller copies (mipmaps) the game "
          f"uses at a distance. " + ("Transparent areas show the player's base color."
          if spec.mode == "airbrush" else "Its red, green and blue areas take the mask colors; "
          "black shows the base color."))
    r.add(f"/vehicle/truck/upgrade/paintjob/{spec.id}.tobj", tobj_bytes(livery_dds, "livery"),
          "The pointer the paint job's paint_job_mask line uses to find your skin.")
    return r


metallic_text = sui_text  # older name

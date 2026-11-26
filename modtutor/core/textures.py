"""
textures.py - write the texture files a paint job needs.

DDS: uncompressed 32-bit, byte order B G R A, matching the liveries and shop
icons in working paint job mods (flags 0x2100F; caps 0x401008 with mipmaps,
0x1000 without). Transparency is kept: in an airbrush paint job, transparent
areas let the player's base color show through.

.tobj: a small binary "texture object" that points the game at a .dds. Two
layouts are used, one for shop icons and one for liveries; they differ only in
their texture settings (bytes 0x14-0x27). The path length goes at 0x28
(8 bytes) and the path itself starts at 0x30.
"""
from __future__ import annotations

import struct

from PIL import Image

# Header bytes 0x00-0x27 as found in working paint job mods.
TOBJ_HEADER_ICON = bytes.fromhex(
    "010ab170000000000000000000000000000000000100000002000303020002020001000000010000")
TOBJ_HEADER_LIVERY = bytes.fromhex(
    "010ab170000000000000000000000000000000000100020002000303030000000000000000010000")

DDSD_FLAGS = 0x1 | 0x2 | 0x4 | 0x8 | 0x1000 | 0x20000   # caps, height, width, pitch, pixelformat, mipmapcount
DDPF_RGB_ALPHA = 0x40 | 0x1
CAPS_TEXTURE, CAPS_COMPLEX, CAPS_MIPMAP = 0x1000, 0x8, 0x400000


def is_power_of_two(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def mip_chain(img: Image.Image) -> list:
    """The image and every half-size version down to 1x1 (alpha-aware resampling)."""
    levels = [img]
    w, h = img.size
    while w > 1 or h > 1:
        w, h = max(1, w // 2), max(1, h // 2)
        levels.append(levels[-1].resize((w, h), Image.Resampling.BOX))
    return levels


def dds_bytes(img: Image.Image, mipmaps: bool) -> bytes:
    """Encode an image as an uncompressed BGRA .dds, with or without mipmaps."""
    img = img.convert("RGBA")
    w, h = img.size
    levels = mip_chain(img) if mipmaps else [img]
    caps = CAPS_TEXTURE | (CAPS_COMPLEX | CAPS_MIPMAP if len(levels) > 1 else 0)
    header = struct.pack(
        "<4s7I44x8I2I12x",
        b"DDS ", 124, DDSD_FLAGS, h, w, w * 4, 1, len(levels),
        32, DDPF_RGB_ALPHA, 0, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000,
        caps, 0)
    body = b"".join(level.tobytes("raw", "BGRA") for level in levels)
    return header + body


def tobj_bytes(dds_path: str, kind: str) -> bytes:
    """A .tobj pointing at dds_path. kind is 'icon' or 'livery'."""
    if not dds_path.startswith("/"):
        raise ValueError(f"tobj paths must start with '/': {dds_path}")
    header = {"icon": TOBJ_HEADER_ICON, "livery": TOBJ_HEADER_LIVERY}[kind]
    path = dds_path.encode("ascii")
    return header + struct.pack("<Q", len(path)) + path

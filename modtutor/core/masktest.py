"""
masktest.py - make a test skin that shows, in game, what each color-mask picker controls.

    img = mask_test_skin(4096)
    img.save("mask_test.png")

The skin is horizontal bands repeated down the whole template, so every panel of
the truck gets a few of each, whatever the template's layout:

    red, green, blue, white, black, transparent

Build it as a color-changing (colormask) paint job, then in the paint shop change
one picker at a time and write down which bands change. That replaces MS2-style
slider guessing with a five-minute experiment.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

BANDS = (
    ("red", (255, 0, 0, 255)),
    ("green", (0, 255, 0, 255)),
    ("blue", (0, 0, 255, 255)),
    ("white", (255, 255, 255, 255)),
    ("black", (0, 0, 0, 255)),
    ("transparent", (0, 0, 0, 0)),
)

WHAT_TO_RECORD = (
    "In the paint shop, change one color at a time and note which bands change:\n"
    "  base color   -> which bands?\n"
    "  red picker   -> which bands?\n"
    "  green picker -> which bands?\n"
    "  blue picker  -> which bands?\n"
    "Expected (from SCS's docs, to be confirmed): each picker colors its own band, "
    "white takes all three mixed, black and transparent show the base color.")


def mask_test_skin(size: int = 4096, repeats: int = 4) -> Image.Image:
    """Square RGBA test skin: the six BANDS, repeated `repeats` times top to bottom."""
    if size < 64 or size & (size - 1):
        raise ValueError("Size must be a power of two, 64 or more (templates are 2048 or 4096).")
    if repeats < 1:
        raise ValueError("Repeats must be 1 or more.")
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    count = len(BANDS) * repeats
    for i in range(count):
        top = i * size // count
        bottom = (i + 1) * size // count
        draw.rectangle([0, top, size - 1, bottom - 1], fill=BANDS[i % len(BANDS)][1])
    return img

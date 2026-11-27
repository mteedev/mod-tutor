#!/usr/bin/env python3
"""make_icons.py - make the Windows .ico from modtutor/art/icon.png (run before building)."""
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = Image.open(os.path.join(ROOT, "modtutor", "art", "icon.png")).convert("RGBA")
dest = os.path.join(ROOT, "packaging", "windows", "modtutor.ico")
src.save(dest, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", dest)

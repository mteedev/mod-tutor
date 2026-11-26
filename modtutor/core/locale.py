"""
locale.py - read SCS's locale archive so names show the way the game shows them.

    names = load_locale("locale.scs")            # US English by default
    names.name("@@cabin_hi_rise_sleeper@@")      # -> "Hi Rise Sleeper"

locale.scs holds /locale/<language>/*.sii and *.sui files full of
    key[]: "cabin_day_cab"
    val[]: "Day Cab"
pairs. Mod Tutor only reads them; nothing is copied into the repo.
"""
from __future__ import annotations

import re
from typing import Optional

from .sources import open_source

DEFAULT_LANG = "en_us"
_PAIR_RE = re.compile(r'\b(key|val)\[\]\s*:\s*"((?:[^"\\]|\\.)*)"')
_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}


def _unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)), text)


def parse_pairs(text: str) -> dict:
    """key[]/val[] pairs from one locale file, in order (comments are skipped)."""
    out, key = {}, None
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#") or stripped.startswith("//"):
            continue
        for kind, value in _PAIR_RE.findall(line):
            if kind == "key":
                key = _unescape(value)
            elif key is not None:
                out[key] = _unescape(value)
                key = None
    return out


class Locale:
    def __init__(self, strings: dict, lang: str = DEFAULT_LANG):
        self.strings = strings
        self.lang = lang

    def __len__(self) -> int:
        return len(self.strings)

    def name(self, text: Optional[str]) -> Optional[str]:
        """'@@cabin_day_cab@@' -> 'Day Cab'; plain names and unknown keys pass through as None."""
        if text and text.startswith("@@") and text.endswith("@@"):
            return self.strings.get(text[2:-2])
        return None


def load_locale(path: str, lang: str = DEFAULT_LANG) -> Locale:
    """Read every locale file for one language. local.override.sii is applied last."""
    src = open_source(path)
    try:
        folder = f"/locale/{lang}"
        listing = src.list_dir(folder)
        if not listing:
            raise ValueError(f"No /locale/{lang} in {path}.")
        files = sorted(listing[1], key=lambda f: (f == "local.override.sii", f))
        strings = {}
        for name in ["/locale/common.sui"] + [f"{folder}/{f}" for f in files]:
            data = src.read(name)
            if data:
                strings.update(parse_pairs(data.decode("utf-8-sig", errors="replace")))
        return Locale(strings, lang)
    finally:
        close = getattr(src, "close", None)
        if close:
            close()

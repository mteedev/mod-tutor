"""
sii.py - reader for SCS .sii / .sui definition files (text format).

Turns a definition file into a list of Units. Every value remembers the file
and line it came from, so the UI can highlight it and the checker can point
at it. Problems never stop a read: they are collected and the read carries on.

Read-only. Binary, encrypted or scrambled files are reported, never decoded.

    from modtutor.core.sii import read_sii
    result = read_sii(data, "/def/vehicle/truck/x/cabin/a.sii", resolve=my_resolver)
    for unit in result.units:
        print(unit.cls, unit.name, unit.get("name"))
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Callable, Optional, Union

# Signatures of formats we refuse to decode (compiled, encrypted, scrambled).
LOCKED_SIGNATURES = {
    b"BSII": "compiled (binary) .sii",
    b"ScsC": "encrypted .sii",
    b"3nK": "scrambled .sii",
}

MAX_INCLUDE_DEPTH = 16

# A resolver takes an absolute archive path ("/def/...") and returns
# (bytes, source_name), or None when the file is not available.
Resolver = Callable[[str], Optional[tuple[bytes, str]]]


@dataclass
class Problem:
    file: str
    line: int
    message: str

    def __str__(self) -> str:
        where = f"{self.file}:{self.line}" if self.line else self.file
        return f"{where}: {self.message}"


@dataclass
class Value:
    """One value as written in the file, plus where it was written."""
    kind: str            # string | number | tuple | token | bool | null | ref
    value: object        # python value: str, int, float, tuple, bool, None
    raw: str             # the text exactly as written
    file: str
    line: int
    source: str = ""     # which layer served the file (filled by the scanner)

    def __repr__(self) -> str:
        return f"Value({self.kind}, {self.value!r} @ {self.file}:{self.line})"


AttrValue = Union[Value, list]


@dataclass
class Unit:
    cls: str
    name: str
    file: str
    line: int
    attrs: dict = field(default_factory=dict)   # key -> Value | list[Value|None]

    @property
    def is_local(self) -> bool:
        """Names starting with '.' are local to the file they're defined in."""
        return self.name.startswith(".")

    def get(self, key: str, default=None):
        """Plain python value(s) for an attribute."""
        v = self.attrs.get(key)
        if v is None:
            return default
        if isinstance(v, list):
            return [x.value if x is not None else None for x in v]
        return v.value

    def __repr__(self) -> str:
        return f"Unit({self.cls} : {self.name} @ {self.file}:{self.line}, {len(self.attrs)} attrs)"


@dataclass
class SiiResult:
    file: str
    units: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    includes: list = field(default_factory=list)   # (include path, resolved?, source)

    def unit(self, name: str) -> Optional[Unit]:
        for u in self.units:
            if u.name == name:
                return u
        return None

    def by_class(self, cls: str) -> list:
        return [u for u in self.units if u.cls == cls]


# --------------------------------------------------------------------------
# Step 1: decode bytes and expand @include, keeping file/line for every line.
# --------------------------------------------------------------------------

def detect_locked(data: bytes) -> Optional[str]:
    for sig, label in LOCKED_SIGNATURES.items():
        if data.startswith(sig):
            return label
    return None


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data.decode("utf-8", errors="replace")


def _strip_comments(text: str, file: str, problems: list) -> list:
    """Remove #, // and /* */ comments outside strings. Returns [(line_no, text)]."""
    out = []
    in_block = False
    for n, raw in enumerate(text.splitlines(), start=1):
        buf = []
        i = 0
        in_str = False
        while i < len(raw):
            c = raw[i]
            if in_block:
                if raw.startswith("*/", i):
                    in_block = False
                    i += 2
                else:
                    i += 1
                continue
            if in_str:
                buf.append(c)
                if c == "\\" and i + 1 < len(raw):
                    buf.append(raw[i + 1])
                    i += 2
                    continue
                if c == '"':
                    in_str = False
                i += 1
                continue
            if c == '"':
                in_str = True
                buf.append(c)
                i += 1
                continue
            if c == "#" or raw.startswith("//", i):
                break
            if raw.startswith("/*", i):
                in_block = True
                i += 2
                continue
            buf.append(c)
            i += 1
        out.append((n, "".join(buf)))
    if in_block:
        problems.append(Problem(file, len(out), "comment opened with /* is never closed"))
    return out


_INCLUDE_RE = re.compile(r'^\s*@include\s+"([^"]*)"\s*$')


def _resolve_include_path(including_file: str, inc: str) -> str:
    if inc.startswith("/"):
        return posixpath.normpath(inc)
    base = posixpath.dirname(including_file) or "/"
    return posixpath.normpath(posixpath.join(base, inc))


def _expand(data: bytes, file: str, resolve: Optional[Resolver], problems: list,
            includes: list, stack: tuple) -> list:
    """Return [(file, line_no, text)] with includes pasted in place."""
    lines = []
    for n, text in _strip_comments(_decode(data), file, problems):
        m = _INCLUDE_RE.match(text)
        if not m:
            lines.append((file, n, text))
            continue
        target = _resolve_include_path(file, m.group(1))
        if target in stack:
            problems.append(Problem(file, n, f"include loop: {target} includes itself"))
            continue
        if len(stack) >= MAX_INCLUDE_DEPTH:
            problems.append(Problem(file, n, f"includes nested too deep at {target}"))
            continue
        got = resolve(target) if resolve else None
        if got is None:
            includes.append((target, False, ""))
            problems.append(Problem(file, n, f'include not found: "{m.group(1)}" ({target})'))
            continue
        inc_data, inc_source = got
        includes.append((target, True, inc_source))
        locked = detect_locked(inc_data)
        if locked:
            problems.append(Problem(target, 0, f"not readable ({locked}); left as is"))
            continue
        lines.extend(_expand(inc_data, target, resolve, problems, includes, stack + (target,)))
    return lines


# --------------------------------------------------------------------------
# Step 2: parse the expanded lines into units.
# --------------------------------------------------------------------------

_UNIT_RE = re.compile(r'^\s*([A-Za-z_][\w]*)\s*:\s*([.\w]+)\s*(\{)?\s*$')
_ATTR_RE = re.compile(r'^\s*([A-Za-z_][\w]*)(\[(\d*)\])?\s*:\s*(.*?)\s*$')
_NUMBER_RE = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$')
_HEXFLOAT_RE = re.compile(r'^&[0-9a-fA-F]{8}$')


def _hexfloat(tok: str) -> float:
    import struct
    return struct.unpack(">f", bytes.fromhex(tok[1:]))[0]


def _scalar(tok: str):
    """Interpret one bare token. Returns (kind, value)."""
    if tok in ("true", "false"):
        return "bool", tok == "true"
    if tok == "null":
        return "null", None
    if _HEXFLOAT_RE.match(tok):
        return "number", _hexfloat(tok)
    if _NUMBER_RE.match(tok):
        if re.match(r'^[+-]?\d+$', tok):
            return "number", int(tok)
        return "number", float(tok)
    if tok.startswith("."):
        return "ref", tok
    return "token", tok


def _parse_value(raw: str, file: str, line: int, problems: list) -> Value:
    s = raw.strip()
    if s.startswith('"'):
        m = re.match(r'^"((?:[^"\\]|\\.)*)"$', s)
        if not m:
            problems.append(Problem(file, line, f"string is not closed properly: {s}"))
            return Value("string", s.strip('"'), raw, file, line)
        return Value("string", m.group(1).replace('\\"', '"'), raw, file, line)
    if s.startswith("("):
        # One or more tuples, e.g. (1, 2, 3) or placement (x, y, z) (w; x, y, z)
        groups = re.findall(r'\(([^)]*)\)', s)
        if not groups or re.sub(r'\([^)]*\)', '', s).strip():
            problems.append(Problem(file, line, f"could not read tuple: {s}"))
            return Value("tuple", s, raw, file, line)
        parsed = []
        for g in groups:
            parts = [p.strip() for p in re.split(r'[,;]', g) if p.strip()]
            parsed.append(tuple(_scalar(p)[1] for p in parts))
        val = parsed[0] if len(parsed) == 1 else tuple(parsed)
        return Value("tuple", val, raw, file, line)
    if not s:
        problems.append(Problem(file, line, "attribute has no value"))
        return Value("null", None, raw, file, line)
    kind, val = _scalar(s)
    return Value(kind, val, raw, file, line)


def _set_attr(unit: Unit, key: str, bracket: Optional[str], index: Optional[str],
              value: Value, problems: list) -> None:
    current = unit.attrs.get(key)
    if bracket is None:
        if key in unit.attrs:
            problems.append(Problem(value.file, value.line,
                                    f"'{key}' set twice in {unit.name}; last one wins"))
        unit.attrs[key] = value
        return
    if index == "":                       # key[]: value  -> append
        if isinstance(current, Value):    # earlier "key: N" count, then appends
            current = []
        lst = current if isinstance(current, list) else []
        lst.append(value)
        unit.attrs[key] = lst
        return
    i = int(index)                        # key[i]: value -> indexed
    if isinstance(current, Value):        # earlier "key: N" was the count
        size = current.value if isinstance(current.value, int) else 0
        current = [None] * size
    lst = current if isinstance(current, list) else []
    while len(lst) <= i:
        lst.append(None)
    lst[i] = value
    unit.attrs[key] = lst


def _parse(lines: list, file: str, problems: list) -> list:
    units = []
    unit: Optional[Unit] = None
    pending: Optional[Unit] = None        # unit header seen, waiting for "{"
    in_nunit = False
    pending_nunit = False

    for lf, ln, text in lines:
        s = text.strip()
        if not s:
            continue
        if not in_nunit:
            if s == "SiiNunit":
                pending_nunit = True
                continue
            if s in ("SiiNunit {", "SiiNunit{"):
                in_nunit = True
                continue
            if s == "{" and pending_nunit:
                in_nunit = True
                pending_nunit = False
                continue
            # .sui fragments (pasted in by @include) have no wrapper
        if unit is None and pending is None:
            if s == "}":
                if in_nunit:
                    in_nunit = False
                else:
                    problems.append(Problem(lf, ln, "unexpected '}'"))
                continue
            m = _UNIT_RE.match(s)
            if m:
                u = Unit(m.group(1), m.group(2), lf, ln)
                if m.group(3):
                    unit = u
                else:
                    pending = u
                continue
            if s.startswith("{"):
                problems.append(Problem(lf, ln, "'{' without a unit name before it"))
                continue
            problems.append(Problem(lf, ln, f"not inside a unit, ignored: {s}"))
            continue
        if pending is not None:
            if s == "{":
                unit, pending = pending, None
                continue
            problems.append(Problem(lf, ln, f"expected '{{' after unit {pending.name}"))
            pending = None
            continue
        # inside a unit
        if s == "}":
            units.append(unit)
            unit = None
            continue
        m = _ATTR_RE.match(s)
        if not m:
            problems.append(Problem(lf, ln, f"could not read line: {s}"))
            continue
        key, bracket, index, rawval = m.group(1), m.group(2), m.group(3), m.group(4)
        value = _parse_value(rawval, lf, ln, problems)
        _set_attr(unit, key, bracket, index, value, problems)

    if unit is not None:
        problems.append(Problem(unit.file, unit.line, f"unit {unit.name} is never closed with '}}'"))
        units.append(unit)
    if pending is not None:
        problems.append(Problem(pending.file, pending.line, f"unit {pending.name} has no body"))
    return units


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------

def read_sii(data: bytes, file: str, resolve: Optional[Resolver] = None) -> SiiResult:
    """Read one .sii/.sui file. `file` is its absolute archive path ("/def/...").

    `resolve` fetches included files; without it, includes are reported as
    not found. Never raises on bad content: see result.problems.
    """
    file = posixpath.normpath("/" + file.lstrip("/"))
    result = SiiResult(file=file)
    locked = detect_locked(data)
    if locked:
        result.problems.append(Problem(file, 0, f"not readable ({locked}); left as is"))
        return result
    lines = _expand(data, file, resolve, result.problems, result.includes, (file,))
    result.units = _parse(lines, file, result.problems)
    return result

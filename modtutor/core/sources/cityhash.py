"""
cityhash - CityHash64 (64-bit, unseeded) in pure Python, as used by SCS HashFS.

Part of Mod Tutor (GPL-2.0). Clean-room implementation written from
docs/clean-room/hashfs-spec.md (v1.0, 2026-11-26) without reference to any
other HashFS reader's source code.
CityHash64 follows Google's CityHash reference
(Copyright (c) 2011 Google, Inc., MIT licence).
"""

from __future__ import annotations

import struct

__all__ = ["cityhash64"]

_MASK = 0xFFFFFFFFFFFFFFFF

# Constants from Google's reference.
_K0 = 0xC3A5C85C97CB3127
_K1 = 0xB492B66FBE98F273
_K2 = 0x9AE16A3B2F90404F
_K3 = 0xC949D7C7509E6557
_KMUL = 0x9DDFEA08EB382D69

_U64 = struct.Struct("<Q")
_U32 = struct.Struct("<I")


def _fetch64(data: bytes, pos: int) -> int:
    return _U64.unpack_from(data, pos)[0]


def _fetch32(data: bytes, pos: int) -> int:
    return _U32.unpack_from(data, pos)[0]


def _rotate(value: int, shift: int) -> int:
    """Rotate a 64-bit value right by `shift` bits."""
    if shift == 0:
        return value
    return ((value >> shift) | (value << (64 - shift))) & _MASK


def _shift_mix(value: int) -> int:
    return value ^ (value >> 47)


def _hash_len16(u: int, v: int, mul: int = _KMUL) -> int:
    a = ((u ^ v) * mul) & _MASK
    a ^= a >> 47
    b = ((v ^ a) * mul) & _MASK
    b ^= b >> 47
    return (b * mul) & _MASK


def _hash_len_0_to_16(s: bytes) -> int:
    n = len(s)
    if n > 8:
        a = _fetch64(s, 0)
        b = _fetch64(s, n - 8)
        return _hash_len16(a, _rotate((b + n) & _MASK, n)) ^ b
    if n >= 4:
        a = _fetch32(s, 0)
        return _hash_len16((n + (a << 3)) & _MASK, _fetch32(s, n - 4))
    if n > 0:
        a = s[0]
        b = s[n >> 1]
        c = s[n - 1]
        y = a + (b << 8)
        z = n + (c << 2)
        return (_shift_mix(((y * _K2) ^ (z * _K3)) & _MASK) * _K2) & _MASK
    return _K2


def _hash_len_17_to_32(s: bytes) -> int:
    n = len(s)
    a = (_fetch64(s, 0) * _K1) & _MASK
    b = _fetch64(s, 8)
    c = (_fetch64(s, n - 8) * _K2) & _MASK
    d = (_fetch64(s, n - 16) * _K0) & _MASK
    return _hash_len16(
        (_rotate((a - b) & _MASK, 43) + _rotate(c, 30) + d) & _MASK,
        (a + _rotate(b ^ _K3, 20) - c + n) & _MASK,
    )


def _hash_len_33_to_64(s: bytes) -> int:
    n = len(s)
    z = _fetch64(s, 24)
    a = (_fetch64(s, 0) + (n + _fetch64(s, n - 16)) * _K0) & _MASK
    b = _rotate((a + z) & _MASK, 52)
    c = _rotate(a, 37)
    a = (a + _fetch64(s, 8)) & _MASK
    c = (c + _rotate(a, 7)) & _MASK
    a = (a + _fetch64(s, 16)) & _MASK
    vf = (a + z) & _MASK
    vs = (b + _rotate(a, 31) + c) & _MASK

    a = (_fetch64(s, 16) + _fetch64(s, n - 32)) & _MASK
    z = _fetch64(s, n - 8)
    b = _rotate((a + z) & _MASK, 52)
    c = _rotate(a, 37)
    a = (a + _fetch64(s, n - 24)) & _MASK
    c = (c + _rotate(a, 7)) & _MASK
    a = (a + _fetch64(s, n - 16)) & _MASK
    wf = (a + z) & _MASK
    ws = (b + _rotate(a, 31) + c) & _MASK

    r = _shift_mix(((vf + ws) * _K2 + (wf + vs) * _K0) & _MASK)
    return (_shift_mix((r * _K0 + vs) & _MASK) * _K2) & _MASK


def _weak_hash_len32_with_seeds(s: bytes, pos: int, a: int, b: int) -> tuple[int, int]:
    w = _fetch64(s, pos)
    x = _fetch64(s, pos + 8)
    y = _fetch64(s, pos + 16)
    z = _fetch64(s, pos + 24)
    a = (a + w) & _MASK
    b = _rotate((b + a + z) & _MASK, 21)
    c = a
    a = (a + x + y) & _MASK
    b = (b + _rotate(a, 44)) & _MASK
    return (a + z) & _MASK, (b + c) & _MASK


def cityhash64(data: bytes) -> int:
    """Return the unseeded 64-bit CityHash of `data` as an unsigned int.

    This is the CityHash 1.0.x form of CityHash64 (the 1.0.3 reference).
    CityHash 1.1 changed the results for inputs of 64 bytes or fewer, and
    only the 1.0.x form reproduces the values SCS archives use.
    """
    s = bytes(data)
    n = len(s)
    if n <= 16:
        return _hash_len_0_to_16(s)
    if n <= 32:
        return _hash_len_17_to_32(s)
    if n <= 64:
        return _hash_len_33_to_64(s)

    # Over 64 bytes: keep 56 bytes of state (v, w, x, y, z) and mix in
    # 64-byte blocks. The tail is folded in first, from the end of the input.
    x = _fetch64(s, n - 40)
    y = (_fetch64(s, n - 16) + _fetch64(s, n - 56)) & _MASK
    z = _hash_len16((_fetch64(s, n - 48) + n) & _MASK, _fetch64(s, n - 24))
    v = _weak_hash_len32_with_seeds(s, n - 64, n, z)
    w = _weak_hash_len32_with_seeds(s, n - 32, (y + _K1) & _MASK, x)
    x = (x * _K1 + _fetch64(s, 0)) & _MASK

    pos = 0
    remaining = (n - 1) & ~63
    while True:
        x = (_rotate((x + y + v[0] + _fetch64(s, pos + 8)) & _MASK, 37) * _K1) & _MASK
        y = (_rotate((y + v[1] + _fetch64(s, pos + 48)) & _MASK, 42) * _K1) & _MASK
        x ^= w[1]
        y = (y + v[0] + _fetch64(s, pos + 40)) & _MASK
        z = (_rotate((z + w[0]) & _MASK, 33) * _K1) & _MASK
        v = _weak_hash_len32_with_seeds(s, pos, (v[1] * _K1) & _MASK, (x + w[0]) & _MASK)
        w = _weak_hash_len32_with_seeds(
            s, pos + 32, (z + w[1]) & _MASK, (y + _fetch64(s, pos + 16)) & _MASK
        )
        z, x = x, z
        pos += 64
        remaining -= 64
        if remaining == 0:
            break

    return _hash_len16(
        (_hash_len16(v[0], w[0]) + _shift_mix(y) * _K1 + z) & _MASK,
        (_hash_len16(v[1], w[1]) + x) & _MASK,
    )

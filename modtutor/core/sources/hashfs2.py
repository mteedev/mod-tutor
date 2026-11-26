#!/usr/bin/env python3
"""
hashfs2.py - minimal pure-Python reader for SCS HashFS v2 (.scs) archives.

Ported from sk-zk/TruckLib.HashFs. Just enough to list folders and pull out
.sii / .pmd / .pmc / .pmg and other non-texture files from a HashFS v2 archive
(the format used by SCS base/DLC .scs files; "CITY" hash method).

NOT supported: texture entries (.tobj/.dds GDeflate/image entries) and writing.
Tested only against dlc_volvo_vnl2025.scs.

Usage:
    python3 hashfs2.py ARCHIVE list [/path/in/archive]
    python3 hashfs2.py ARCHIVE tree [/path/in/archive]
    python3 hashfs2.py ARCHIVE cat  /path/to/file.sii
    python3 hashfs2.py ARCHIVE extract /path/in/archive OUTPUT_DIR
        (extracts a single file, or a whole folder recursively)

As a library:
    from hashfs2 import HashFsV2
    hfs = HashFsV2("dlc_volvo_vnl2025.scs")
    subdirs, files = hfs.list_dir("/def/vehicle/truck")
    data = hfs.read_file("/def/vehicle/truck/volvo.vnl2025/cabin/dc.sii")
"""
import os
import struct
import sys
import zlib

K0 = 0xc3a5c85c97cb3127
K1 = 0xb492b66fbe98f273
K2 = 0x9ae16a3b2f90404f
K3 = 0xc949d7c7509e6557
MASK64 = (1 << 64) - 1


def rotate(val, shift):
    if shift == 0:
        return val
    return ((val >> shift) | (val << (64 - shift))) & MASK64


def rotate_atleast1(val, shift):
    return ((val >> shift) | (val << (64 - shift))) & MASK64


def shift_mix(val):
    return (val ^ (val >> 47)) & MASK64


def fetch32(data, pos=0):
    return struct.unpack_from('<I', data, pos)[0]


def fetch64(data, pos=0):
    return struct.unpack_from('<Q', data, pos)[0]


def hash128to64(first, second):
    k_mul = 0x9ddfea08eb382d69
    a = ((first ^ second) * k_mul) & MASK64
    a ^= a >> 47
    b = ((second ^ a) * k_mul) & MASK64
    b ^= b >> 47
    b = (b * k_mul) & MASK64
    return b


def hashlen16(u, v):
    return hash128to64(u, v)


def hashlen0to16(s, length):
    if length > 8:
        a = fetch64(s, 0)
        b = fetch64(s, length - 8)
        return (hashlen16(a, rotate_atleast1((b + length) & MASK64, length)) ^ b) & MASK64
    if length >= 4:
        a = fetch32(s, 0)
        return hashlen16((length + (a << 3)) & MASK64, fetch32(s, length - 4))
    if length > 0:
        a = s[0]
        b = s[length >> 1]
        c = s[length - 1]
        y = (a + (b << 8)) & MASK64
        z = (length + (c << 2)) & MASK64
        return (shift_mix((y * K2) & MASK64 ^ (z * K3) & MASK64) * K2) & MASK64
    return K2


def hashlen17to32(s, length):
    a = (fetch64(s, 0) * K1) & MASK64
    b = fetch64(s, 8)
    c = (fetch64(s, length - 8) * K2) & MASK64
    d = (fetch64(s, length - 16) * K0) & MASK64
    return hashlen16((rotate((a - b) & MASK64, 43) + rotate(c, 30) + d) & MASK64,
                     (a + rotate(b ^ K3, 20) - c + length) & MASK64)


def hashlen33to64(s, length):
    z = fetch64(s, 24)
    a = (fetch64(s, 0) + ((length + fetch64(s, length - 16)) * K0) % (1 << 64)) & MASK64
    b = rotate((a + z) & MASK64, 52)
    c = rotate(a, 37)
    a = (a + fetch64(s, 8)) & MASK64
    c = (c + rotate(a, 7)) & MASK64
    a = (a + fetch64(s, 16)) & MASK64
    vf = (a + z) & MASK64
    vs = (b + rotate(a, 31) + c) & MASK64
    a = (fetch64(s, 16) + fetch64(s, length - 32)) & MASK64
    z = fetch64(s, length - 8)
    b = rotate((a + z) & MASK64, 52)
    c = rotate(a, 37)
    a = (a + fetch64(s, length - 24)) & MASK64
    c = (c + rotate(a, 7)) & MASK64
    a = (a + fetch64(s, length - 16)) & MASK64
    wf = (a + z) & MASK64
    ws = (b + rotate(a, 31) + c) & MASK64
    r = shift_mix(((vf + ws) * K2 + (wf + vs) * K0) & MASK64)
    return (shift_mix((r * K0 + vs) & MASK64) * K2) & MASK64


def weak_hashlen32_seeds_vals(w, x, y, z, a, b):
    a = (a + w) & MASK64
    b = rotate((b + a + z) & MASK64, 21)
    c = a
    a = (a + x) & MASK64
    a = (a + y) & MASK64
    b = (b + rotate(a, 44)) & MASK64
    return ((a + z) & MASK64, (b + c) & MASK64)


def weak_hashlen32_seeds_raw(s, offset, a, b):
    w = fetch64(s, offset)
    x = fetch64(s, offset + 8)
    y = fetch64(s, offset + 16)
    z = fetch64(s, offset + 24)
    return weak_hashlen32_seeds_vals(w, x, y, z, a, b)


def cityhash64(s):
    length = len(s)
    if length <= 16:
        return hashlen0to16(s, length)
    if length <= 32:
        return hashlen17to32(s, length)
    if length <= 64:
        return hashlen33to64(s, length)

    x = fetch64(s, length - 40)
    y = (fetch64(s, length - 16) + fetch64(s, length - 56)) & MASK64
    z = hashlen16((fetch64(s, length - 48) + length) & MASK64, fetch64(s, length - 24))
    v = weak_hashlen32_seeds_raw(s, length - 64, length, z)
    w = weak_hashlen32_seeds_raw(s, length - 32, (y + K1) & MASK64, x)
    x = (x * K1 + fetch64(s, 0)) & MASK64

    pos = 0
    length2 = (length - 1) & ~63
    while True:
        x = (rotate((x + y + v[0] + fetch64(s, pos + 8)) & MASK64, 37) * K1) & MASK64
        y = (rotate((y + v[1] + fetch64(s, pos + 48)) & MASK64, 42) * K1) & MASK64
        x ^= w[1]
        y = (y + v[0] + fetch64(s, pos + 40)) & MASK64
        z = (rotate((z + w[0]) & MASK64, 33) * K1) & MASK64
        v = weak_hashlen32_seeds_raw(s, pos, (v[1] * K1) % (1 << 64), (x + w[0]) & MASK64)
        w = weak_hashlen32_seeds_raw(s, pos + 32, (z + w[1]) & MASK64,
                                     (y + fetch64(s, pos + 16)) & MASK64)
        z, x = x, z
        pos += 64
        length2 -= 64
        if length2 == 0:
            break

    return hashlen16((hashlen16(v[0], w[0]) + (shift_mix(y) * K1) % (1 << 64) + z) & MASK64,
                     (hashlen16(v[1], w[1]) + x) & MASK64)


def hash_path(path, salt=0):
    if path != "" and path.startswith('/'):
        path = path[1:]
    if salt != 0:
        path = str(salt) + path
    return cityhash64(path.encode('utf-8'))


class HashFsV2:
    def __init__(self, filepath):
        self.f = open(filepath, 'rb')
        self._read_header()
        self.entries = {}
        self._read_entry_table_and_metadata()

    def _read_header(self):
        f = self.f
        magic = f.read(4)
        if magic != b'SCS#':
            raise ValueError(f"not an SCS archive (magic {magic!r})")
        version = struct.unpack('<H', f.read(2))[0]
        if version != 2:
            raise ValueError(f"expected HashFS v2, got v{version}")
        self.salt = struct.unpack('<H', f.read(2))[0]
        self.hash_method = f.read(4).decode('ascii')
        self.num_entries = struct.unpack('<I', f.read(4))[0]
        self.entry_table_length = struct.unpack('<I', f.read(4))[0]
        self.num_metadata_entries = struct.unpack('<I', f.read(4))[0]
        self.metadata_table_length = struct.unpack('<I', f.read(4))[0]
        self.entry_table_start = struct.unpack('<Q', f.read(8))[0]
        self.metadata_table_start = struct.unpack('<Q', f.read(8))[0]
        self.security_descriptor_offset = struct.unpack('<I', f.read(4))[0]
        self.platform = f.read(1)[0]

    def _read_entry_table_and_metadata(self):
        f = self.f
        f.seek(self.entry_table_start)
        entry_table_buf = zlib.decompress(f.read(self.entry_table_length))
        n = len(entry_table_buf) // 16
        entry_table = []
        for i in range(n):
            chunk = entry_table_buf[i * 16:(i + 1) * 16]
            ehash, meta_index, meta_count, flags = struct.unpack('<QIHH', chunk)
            entry_table.append((ehash, meta_index, meta_count, flags))

        f.seek(self.metadata_table_start)
        meta_buf = zlib.decompress(f.read(self.metadata_table_length))

        for ehash, meta_index, meta_count, flags in entry_table:
            p = meta_index * 4
            chunk_types = []
            for _ in range(meta_count):
                chunk_types.append(meta_buf[p + 3])
                p += 4
            if not chunk_types:
                continue

            first = chunk_types[0]
            if first in (128, 129):  # Plain, Directory
                main = meta_buf[p:p + 16]
                csize_flags = main[3]
                compressed_size = (main[0] | (main[1] << 8) | (main[2] << 16) |
                                   ((csize_flags & 0x0F) << 24))
                is_compressed = bool(csize_flags & 0x10)
                size_flags = main[7]
                size = (main[4] | (main[5] << 8) | (main[6] << 16) |
                        ((size_flags & 0x0F) << 24))
                _unknown, offset_block = struct.unpack('<II', main[8:16])
                self.entries[ehash] = {
                    'offset': offset_block * 16,
                    'size': size,
                    'compressed_size': compressed_size,
                    'is_compressed': is_compressed,
                    'is_directory': (first == 129),
                }
            # other chunk types (image/sample/mip proxy) are textures: skipped

    def _get_entry_content(self, entry):
        self.f.seek(entry['offset'])
        if entry['is_compressed']:
            return zlib.decompress(self.f.read(entry['compressed_size']))
        return self.f.read(entry['size'])

    def get_entry(self, path):
        return self.entries.get(hash_path(path, self.salt))

    def list_dir(self, path):
        """Return (subdirs, files) for a directory, or None if not found."""
        entry = self.get_entry(path)
        if entry is None or not entry['is_directory']:
            return None
        content = self._get_entry_content(entry)
        count = struct.unpack_from('<I', content, 0)[0]
        lengths = content[4:4 + count]
        pos = 4 + count
        subdirs, files = [], []
        for i in range(count):
            length = lengths[i]
            s = content[pos:pos + length].decode('utf-8', errors='replace')
            pos += length
            if s.startswith('/'):
                subdirs.append(s[1:])
            else:
                files.append(s)
        return subdirs, files

    def read_file(self, path):
        """Return file bytes, or None if not found / not a plain file."""
        entry = self.get_entry(path)
        if entry is None or entry['is_directory']:
            return None
        return self._get_entry_content(entry)

    def walk(self, path="/"):
        """Yield (dirpath, subdirs, files), like os.walk, with absolute paths."""
        result = self.list_dir(path)
        if result is None:
            return
        subdirs, files = result
        yield (path, subdirs, files)
        for sd in subdirs:
            yield from self.walk(path.rstrip('/') + '/' + sd)


def _norm(path):
    return '/' + path.strip('/') if path.strip('/') else '/'


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    archive, cmd = argv[1], argv[2]
    rest = argv[3:]
    hfs = HashFsV2(archive)

    if cmd == 'list':
        path = _norm(rest[0]) if rest else '/'
        res = hfs.list_dir(path)
        if res is None:
            print(f"not found or not a directory: {path}", file=sys.stderr)
            return 2
        for d in res[0]:
            print(d + '/')
        for fn in res[1]:
            print(fn)
        return 0

    if cmd == 'tree':
        start = _norm(rest[0]) if rest else '/'
        found = False
        for dirpath, _subdirs, files in hfs.walk(start):
            found = True
            for fn in files:
                print(dirpath.rstrip('/') + '/' + fn)
        if not found:
            print(f"not found or not a directory: {start}", file=sys.stderr)
            return 2
        return 0

    if cmd == 'cat':
        data = hfs.read_file(_norm(rest[0]))
        if data is None:
            print("file not found", file=sys.stderr)
            return 2
        sys.stdout.buffer.write(data)
        return 0

    if cmd == 'extract':
        if len(rest) < 2:
            print("usage: extract /path/in/archive OUTPUT_DIR", file=sys.stderr)
            return 1
        src, outdir = _norm(rest[0]), rest[1]
        targets = []
        if hfs.list_dir(src) is not None:
            for dirpath, _subdirs, files in hfs.walk(src):
                for fn in files:
                    targets.append(dirpath.rstrip('/') + '/' + fn)
        else:
            targets.append(src)
        count = 0
        for t in targets:
            data = hfs.read_file(t)
            if data is None:
                print(f"skipped (not readable): {t}", file=sys.stderr)
                continue
            outpath = os.path.join(outdir, t.lstrip('/'))
            os.makedirs(os.path.dirname(outpath), exist_ok=True)
            with open(outpath, 'wb') as fh:
                fh.write(data)
            count += 1
        print(f"extracted {count} file(s) to {outdir}")
        return 0 if count else 2

    print(f"unknown command: {cmd}", file=sys.stderr)
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))

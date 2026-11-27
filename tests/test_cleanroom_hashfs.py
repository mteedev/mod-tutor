"""
Tests for Mod Tutor's clean-room HashFS readers (cityhash, hashfs1, hashfs2).

Archives are built in memory from docs/clean-room/hashfs-spec.md (v1.0) and
read back. These check that the readers match the spec as understood; the
real-archive stock-scan diff is what checks that understanding.
"""

from __future__ import annotations

import builtins
import struct
import zlib

import pytest

from modtutor.core.sources import hashfs1, hashfs2
from modtutor.core.sources.cityhash import cityhash64
from modtutor.core.sources.hashfs1 import HashFsLocked, HashFsV1, hash_path_v1
from modtutor.core.sources.hashfs2 import HashFsV2, hash_path


# ---------------------------------------------------------------------------
# Part 2 / Part 3 test values
# ---------------------------------------------------------------------------

CITYHASH_VECTORS = [
    (b"", 0x9AE16A3B2F90404F),
    (b"a", 0x2420662CD003ACFA),
    (b"def", 0x2C6F469EFB31C45A),
    (b"manifest.sii", 0xB97FFF7CE7377C95),
    (b"def/vehicle/truck", 0x8E71097578BCA5E6),
    (b"x" * 16, 0x2774BFFA7B3FC4FC),
    (b"y" * 17, 0x9F5A797E2EA1CC9B),
    (b"z" * 33, 0x17F876FC9F78359D),
    (b"w" * 64, 0xDAED4AD0DBD9514B),
    (b"v" * 65, 0x301F672187D99040),
    (b"u" * 200, 0xEB1FCE705177C43C),
]

PATH_VECTORS = [
    ("/", 0, 0x9AE16A3B2F90404F),
    ("/def", 0, 0x2C6F469EFB31C45A),
    ("/def/", 0, 0x2C6F469EFB31C45A),
    ("/def", 58554, 0x0C005BFC5825A2F8),
    ("/", 58554, 0x393D2109607A350D),
]


@pytest.mark.parametrize("data,expected", CITYHASH_VECTORS)
def test_cityhash64_vectors(data, expected):
    assert cityhash64(data) == expected


def test_cityhash64_reexported_from_hashfs2():
    assert hashfs2.cityhash64 is cityhash64


@pytest.mark.parametrize("path,salt,expected", PATH_VECTORS)
def test_path_hash_vectors(path, salt, expected):
    assert hash_path(path, salt) == expected
    assert hash_path_v1(path, salt) == expected


def test_hash_path_default_salt_is_zero():
    assert hash_path("/def") == 0x2C6F469EFB31C45A


@pytest.mark.parametrize(
    "messy,clean",
    [
        ("def", "/def"),
        ("def/", "/def"),
        ("//def", "/def"),
        ("/def//vehicle///truck/", "/def/vehicle/truck"),
        ("", "/"),
        ("//", "/"),
    ],
)
def test_path_cleanup(messy, clean):
    for salt in (0, 58554):
        assert hash_path(messy, salt) == hash_path(clean, salt)
        assert hash_path_v1(messy, salt) == hash_path_v1(clean, salt)


# ---------------------------------------------------------------------------
# Version 1 archive builder
# ---------------------------------------------------------------------------

F_DIR = hashfs1.FLAG_DIRECTORY
F_ZIP = hashfs1.FLAG_COMPRESSED
F_ENC = hashfs1.FLAG_ENCRYPTED


class V1Builder:
    """Lays out: 20-byte header, entry data, then the entry table."""

    def __init__(self, salt: int = 0):
        self.salt = salt
        self.items: list[dict] = []

    def add(self, path, data: bytes, flags: int = 0, *, hash_override=None):
        self.items.append(
            dict(
                hash=hash_override
                if hash_override is not None
                else hash_path_v1(path, self.salt),
                data=data,
                flags=flags,
            )
        )
        return self

    def file(self, path, data: bytes, compress=True, flags=0):
        return self.add(path, data, flags | (F_ZIP if compress else 0))

    def folder(self, path, folders=(), files=(), compress=True, newline="\n", flags=0):
        lines = ["*" + d for d in folders] + list(files)
        text = newline.join(lines).encode("utf-8")
        return self.add(path, text, flags | F_DIR | (F_ZIP if compress else 0))

    def build(self, *, table_offset=None, count=None, method=b"CITY", version=1,
              magic=b"SCS#", truncate_table=0) -> bytes:
        body = bytearray()
        records = []
        data_start = 20
        for item in self.items:
            raw = item["data"]
            stored = zlib.compress(raw) if item["flags"] & F_ZIP else raw
            offset = data_start + len(body)
            body += stored
            records.append(
                struct.pack(
                    "<QQIIII",
                    item["hash"],
                    item.get("offset_override", offset),
                    item["flags"],
                    zlib.crc32(raw),
                    len(raw),
                    len(stored),
                )
            )
        table = b"".join(records)
        real_offset = data_start + len(body)
        header = struct.pack(
            "<4sHH4sII",
            magic,
            version,
            self.salt,
            method,
            len(records) if count is None else count,
            real_offset if table_offset is None else table_offset,
        )
        out = header + bytes(body) + table
        if truncate_table:
            out = out[:-truncate_table]
        return out


def write(tmp_path, data: bytes, name="test.scs") -> str:
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


@pytest.fixture
def v1_basic(tmp_path):
    b = V1Builder()
    b.folder("/", folders=["def"], files=["manifest.sii"])
    b.folder("/def", folders=["vehicle"], files=["readme.txt"], compress=False)
    b.folder("/def/vehicle", folders=[], files=["data.sii"])
    b.file("/manifest.sii", b"SiiNunit\n{ mod_package : .package_name {} }\n")
    b.file("/def/readme.txt", b"plain text, not compressed", compress=False)
    b.file("/def/vehicle/data.sii", b"x" * 5000)
    return write(tmp_path, b.build())


def test_v1_header_attributes(v1_basic):
    with HashFsV1(v1_basic) as fs:
        assert fs.salt == 0
        assert fs.hash_method == "CITY"
        assert fs.num_entries == 6
        assert fs.start_offset > 20
        assert fs.bad_entries == 0
        assert fs.encrypted_entries == 0


def test_v1_read_files(v1_basic):
    with HashFsV1(v1_basic) as fs:
        assert fs.read_file("/manifest.sii").startswith(b"SiiNunit")
        assert fs.read_file("/def/readme.txt") == b"plain text, not compressed"
        assert fs.read_file("/def/vehicle/data.sii") == b"x" * 5000
        assert fs.read_file("def/vehicle//data.sii") == b"x" * 5000


def test_v1_missing_and_folder_paths_return_none(v1_basic):
    with HashFsV1(v1_basic) as fs:
        assert fs.read_file("/nope.sii") is None
        assert fs.read_file("/def") is None
        assert fs.list_dir("/nope") is None
        assert fs.list_dir("/manifest.sii") is None


def test_v1_list_dir(v1_basic):
    with HashFsV1(v1_basic) as fs:
        assert fs.list_dir("/") == (["def"], ["manifest.sii"])
        assert fs.list_dir("/def") == (["vehicle"], ["readme.txt"])
        assert fs.list_dir("/def/") == (["vehicle"], ["readme.txt"])
        assert fs.list_dir("/def/vehicle") == ([], ["data.sii"])


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_v1_listing_line_endings_and_blank_lines(tmp_path, newline):
    b = V1Builder()
    text = newline.join(["*a", "", "b.txt", "*c", "", "d.dds", ""]).encode()
    b.add("/x", text, F_DIR | F_ZIP)
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.list_dir("/x") == (["a", "c"], ["b.txt", "d.dds"])


def test_v1_salted_archive(tmp_path):
    b = V1Builder(salt=58554)
    b.folder("/def", files=["a.sii"])
    b.file("/def/a.sii", b"salted")
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.salt == 58554
        assert fs.read_file("/def/a.sii") == b"salted"
        assert fs.list_dir("/def") == ([], ["a.sii"])


def test_v1_no_root_listing(tmp_path):
    b = V1Builder()
    b.folder("/def", files=["a.sii"])
    b.file("/def/a.sii", b"hi")
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.list_dir("/") is None
        assert fs.list_dir("/def") == ([], ["a.sii"])
        assert fs.read_file("/def/a.sii") == b"hi"


def test_v1_split_folder_parts_are_merged(tmp_path):
    b = V1Builder()
    b.folder("/def", folders=["vehicle"], files=["a.sii"])
    b.file("/def/a.sii", b"a")
    b.folder("/def", folders=["material"], files=["b.sii", "a.sii"])
    b.folder("/def", files=["c.sii"], compress=False)
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.list_dir("/def") == (["vehicle", "material"], ["a.sii", "b.sii", "c.sii"])


def test_v1_duplicate_file_first_wins(tmp_path):
    b = V1Builder()
    b.file("/a.sii", b"first")
    b.file("/a.sii", b"second")
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.read_file("/a.sii") == b"first"


def test_v1_type_clash_first_entry_wins(tmp_path):
    b = V1Builder()
    b.file("/thing", b"a file")
    b.folder("/thing", files=["x"])
    b.folder("/other", files=["y"])
    b.file("/other", b"ignored")
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.read_file("/thing") == b"a file"
        assert fs.list_dir("/thing") is None
        assert fs.list_dir("/other") == ([], ["y"])
        assert fs.read_file("/other") is None


def test_v1_encrypted_entry(tmp_path):
    b = V1Builder()
    b.file("/secret.sii", b"nope", flags=F_ENC)
    b.file("/open.sii", b"yes")
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.encrypted_entries == 1
        with pytest.raises(HashFsLocked, match="entry is marked encrypted"):
            fs.read_file("/secret.sii")
        assert fs.read_file("/open.sii") == b"yes"


def test_v1_encrypted_folder_part_locks_listing(tmp_path):
    b = V1Builder()
    b.folder("/def", files=["a.sii"])
    b.folder("/def", files=["b.sii"], flags=F_ENC)
    with HashFsV1(write(tmp_path, b.build())) as fs:
        assert fs.encrypted_entries == 1
        with pytest.raises(HashFsLocked, match="encrypted"):
            fs.list_dir("/def")


def test_v1_entry_past_end_is_skipped_and_counted(tmp_path):
    b = V1Builder()
    b.file("/good.sii", b"good")
    b.file("/bad.sii", b"bad data")
    b.folder("/def", files=["good.sii"])
    b.folder("/def", files=["lost.sii"])
    data = bytearray(b.build())
    # Point the 2nd and 4th records' data offsets past the end of the file.
    table_offset = struct.unpack_from("<I", data, 16)[0]
    for index in (1, 3):
        struct.pack_into("<Q", data, table_offset + index * 32 + 8, len(data) + 100)
    with HashFsV1(write(tmp_path, bytes(data))) as fs:
        assert fs.bad_entries == 2
        assert fs.read_file("/good.sii") == b"good"
        assert fs.read_file("/bad.sii") is None
        assert fs.list_dir("/def") == ([], ["good.sii"])


def test_v1_size_running_past_end_is_bad(tmp_path):
    b = V1Builder()
    b.file("/big.sii", b"abc", compress=False)
    data = bytearray(b.build())
    table_offset = struct.unpack_from("<I", data, 16)[0]
    # Uncompressed size far bigger than the file.
    struct.pack_into("<I", data, table_offset + 24, 10_000_000)
    with HashFsV1(write(tmp_path, bytes(data))) as fs:
        assert fs.bad_entries == 1
        assert fs.read_file("/big.sii") is None


def test_v1_undecompressable_data_is_locked(tmp_path):
    b = V1Builder()
    b.add("/junk.sii", b"this is not a zlib stream at all", F_ZIP)
    data = bytearray(b.build())
    # Builder compressed it; overwrite the stored bytes with garbage of same length.
    table_offset = struct.unpack_from("<I", data, 16)[0]
    offset, = struct.unpack_from("<Q", data, table_offset + 8)
    stored, = struct.unpack_from("<I", data, table_offset + 28)
    data[offset:offset + stored] = b"\xff" * stored
    with HashFsV1(write(tmp_path, bytes(data))) as fs:
        with pytest.raises(HashFsLocked, match="decompress"):
            fs.read_file("/junk.sii")


@pytest.mark.parametrize("kind", ["offset_too_small", "past_end", "count_too_big"])
def test_v1_table_that_does_not_fit_is_locked(tmp_path, kind):
    b = V1Builder().file("/a.sii", b"a")
    if kind == "offset_too_small":
        data = b.build(table_offset=8)
    elif kind == "past_end":
        data = b.build(table_offset=10_000)
    else:
        data = b.build(count=50)
    with pytest.raises(HashFsLocked, match="doesn't fit"):
        HashFsV1(write(tmp_path, data))


def test_v1_truncated_table_is_locked(tmp_path):
    data = V1Builder().file("/a.sii", b"a").file("/b.sii", b"b").build(truncate_table=5)
    with pytest.raises(HashFsLocked):
        HashFsV1(write(tmp_path, data))


@pytest.mark.parametrize(
    "data",
    [
        b"PK\x03\x04" + b"\x00" * 40,
        V1Builder().build(magic=b"ZZZ#"),
        V1Builder().build(version=2),
        V1Builder().build(method=b"FNV1"),
        b"SCS#",
        b"",
    ],
    ids=["zip", "magic", "version", "method", "short", "empty"],
)
def test_v1_rejects_non_v1_files(tmp_path, data):
    with pytest.raises(ValueError):
        HashFsV1(write(tmp_path, data))


def _track_opened_files(monkeypatch):
    opened = []
    real_open = builtins.open

    def tracking_open(*args, **kwargs):
        fh = real_open(*args, **kwargs)
        opened.append(fh)
        return fh

    monkeypatch.setattr(builtins, "open", tracking_open)
    return opened


def test_v1_constructor_failure_closes_file(tmp_path, monkeypatch):
    bad_value = write(tmp_path, V1Builder().build(version=7), "v.scs")
    bad_lock = write(tmp_path, V1Builder().file("/a", b"a").build(table_offset=3), "l.scs")
    opened = _track_opened_files(monkeypatch)
    with pytest.raises(ValueError):
        HashFsV1(bad_value)
    with pytest.raises(HashFsLocked):
        HashFsV1(bad_lock)
    assert len(opened) == 2
    assert all(fh.closed for fh in opened)


def test_v1_close_via_f_and_close(v1_basic):
    fs = HashFsV1(v1_basic)
    fs.f.close()
    assert fs.f.closed
    fs2 = HashFsV1(v1_basic)
    fs2.close()
    assert fs2.f.closed


def test_v1_constants():
    assert hashfs1.MAGIC == b"SCS#"
    assert hashfs1.ENTRY_SIZE == 32
    assert (hashfs1.FLAG_DIRECTORY, hashfs1.FLAG_COMPRESSED,
            hashfs1.FLAG_VERIFY, hashfs1.FLAG_ENCRYPTED) == (1, 2, 4, 8)


# ---------------------------------------------------------------------------
# Version 2 archive builder
# ---------------------------------------------------------------------------


class V2Builder:
    """Lays out: 49-byte header, padding, 16-byte-aligned data, then both tables."""

    def __init__(self, salt: int = 0):
        self.salt = salt
        self.items: list[dict] = []

    def file(self, path, data: bytes, compress=True, flags=0, chunk=128, gap_words=0):
        self.items.append(dict(path=path, data=data, compress=compress, flags=flags,
                               chunk=chunk, gap_words=gap_words))
        return self

    def folder(self, path, folders=(), files=(), compress=True, flags=1, gap_words=0):
        names = ["/" + d for d in folders] + list(files)
        encoded = [n.encode("utf-8") for n in names]
        data = (struct.pack("<I", len(encoded)) + bytes(len(n) for n in encoded)
                + b"".join(encoded))
        self.items.append(dict(path=path, data=data, compress=compress, flags=flags,
                               chunk=129, gap_words=gap_words))
        return self

    def texture(self, path, flags=0):
        self.items.append(dict(path=path, data=b"\x00" * 32, compress=False,
                               flags=flags, chunk=2, gap_words=0))
        return self

    def build(self, *, magic=b"SCS#", version=2, method=b"CITY",
              count=None, entry_table_override=None, corrupt_data_for=None) -> bytes:
        out = bytearray(49)
        metadata = bytearray()
        entries = []
        for item in self.items:
            while len(out) % 16:
                out.append(0)
            raw = item["data"]
            stored = zlib.compress(raw) if item["compress"] else raw
            if corrupt_data_for == item["path"]:
                stored = b"\xff" * len(stored)
            data_offset = len(out)
            out += stored

            meta_index = len(metadata) // 4
            # One chunk word, then optional unused words, then the payload.
            payload_word = meta_index + 1 + item["gap_words"]
            metadata += struct.pack("<I", (item["chunk"] << 24) | payload_word)
            metadata += b"\xee\xee\xee\xee" * item["gap_words"]
            comp = 1 if item["compress"] else 0
            metadata += struct.pack(
                "<IIII",
                (len(stored) & 0x0FFFFFFF) | (comp << 28),
                len(raw) & 0x0FFFFFFF,
                0,
                data_offset // 16,
            )
            entries.append(
                (hash_path(item["path"], self.salt), meta_index, 1, item["flags"])
            )

        entries.sort()
        entry_table = b"".join(struct.pack("<QIHH", *e) for e in entries)
        if entry_table_override is not None:
            entry_table = entry_table_override
        entries_z = zlib.compress(entry_table)
        meta_z = zlib.compress(bytes(metadata))

        entries_offset = len(out)
        out += entries_z
        meta_offset = len(out)
        out += meta_z

        out[0:49] = struct.pack(
            "<4sHH4sIIIIQQIB",
            magic, version, self.salt, method,
            len(entries) if count is None else count,
            len(entries_z), len(metadata) // 4, len(meta_z),
            entries_offset, meta_offset, 128, 0,
        )
        return bytes(out)


@pytest.fixture
def v2_basic(tmp_path):
    b = V2Builder()
    b.folder("/", folders=["def", "material"], files=["manifest.sii", "version.sii"])
    b.folder("/def", folders=["vehicle"], files=["city.sii"], compress=False)
    b.folder("/def/vehicle", folders=["truck"])
    b.folder("/def/vehicle/truck", folders=["peterbilt.579"])
    b.folder("/def/vehicle/truck/peterbilt.579", files=["data.sii"], gap_words=3)
    b.folder("/material", files=["logo.tobj", "logo.dds"])
    b.file("/manifest.sii", b"SiiNunit {}")
    b.file("/version.sii", b"1.53", compress=False)
    b.file("/def/city.sii", b"city " * 1000, gap_words=5)
    b.file("/def/vehicle/truck/peterbilt.579/data.sii", "accessory: é".encode())
    b.file("/material/logo.tobj", b"tobj")
    b.texture("/material/logo.dds")
    return write(tmp_path, b.build())


def test_v2_header_attributes(v2_basic):
    with HashFsV2(v2_basic) as fs:
        assert fs.salt == 0
        assert fs.hash_method == "CITY"
        assert fs.num_entries == 12


def test_v2_read_files(v2_basic):
    with HashFsV2(v2_basic) as fs:
        assert fs.read_file("/manifest.sii") == b"SiiNunit {}"
        assert fs.read_file("/version.sii") == b"1.53"
        assert fs.read_file("/def/city.sii") == b"city " * 1000
        assert fs.read_file("/def/vehicle/truck/peterbilt.579/data.sii") == \
            "accessory: é".encode()
        assert fs.read_file("def//city.sii") == b"city " * 1000


def test_v2_none_for_missing_folder_and_texture(v2_basic):
    with HashFsV2(v2_basic) as fs:
        assert fs.read_file("/nope") is None
        assert fs.read_file("/def") is None
        assert fs.read_file("/material/logo.dds") is None
        assert fs.list_dir("/material/logo.dds") is None
        assert fs.list_dir("/manifest.sii") is None
        assert fs.list_dir("/nope") is None


def test_v2_list_dir(v2_basic):
    with HashFsV2(v2_basic) as fs:
        assert fs.list_dir("/") == (["def", "material"], ["manifest.sii", "version.sii"])
        assert fs.list_dir("/def/") == (["vehicle"], ["city.sii"])
        assert fs.list_dir("/def/vehicle/truck/peterbilt.579") == ([], ["data.sii"])
        assert fs.list_dir("/material") == ([], ["logo.tobj", "logo.dds"])


def test_v2_walk_from_root(v2_basic):
    with HashFsV2(v2_basic) as fs:
        result = list(fs.walk())
    assert result == [
        ("/", ["def", "material"], ["manifest.sii", "version.sii"]),
        ("/def", ["vehicle"], ["city.sii"]),
        ("/def/vehicle", ["truck"], []),
        ("/def/vehicle/truck", ["peterbilt.579"], []),
        ("/def/vehicle/truck/peterbilt.579", [], ["data.sii"]),
        ("/material", [], ["logo.tobj", "logo.dds"]),
    ]


def test_v2_walk_from_subfolder_and_missing(v2_basic):
    with HashFsV2(v2_basic) as fs:
        assert [p for p, _, _ in fs.walk("def/vehicle/")] == [
            "/def/vehicle",
            "/def/vehicle/truck",
            "/def/vehicle/truck/peterbilt.579",
        ]
        assert list(fs.walk("/nope")) == []


def test_v2_walk_can_be_pruned_like_os_walk(v2_basic):
    with HashFsV2(v2_basic) as fs:
        seen = []
        for path, subfolders, _ in fs.walk():
            seen.append(path)
            if path == "/def":
                subfolders.clear()
    assert seen == ["/", "/def", "/material"]


def test_v2_walk_skips_unlisted_subfolder(tmp_path):
    b = V2Builder()
    b.folder("/", folders=["def", "ghost"])
    b.folder("/def", files=["a.sii"])
    with HashFsV2(write(tmp_path, b.build())) as fs:
        assert [p for p, _, _ in fs.walk()] == ["/", "/def"]


def test_v2_chunk_type_decides_not_flags(tmp_path):
    b = V2Builder()
    b.folder("/def", files=["a.sii"], flags=0)   # folder without bit 0
    b.file("/def/a.sii", b"a file", flags=5)     # file with bit 0 set
    with HashFsV2(write(tmp_path, b.build())) as fs:
        assert fs.list_dir("/def") == ([], ["a.sii"])
        assert fs.read_file("/def/a.sii") == b"a file"


@pytest.mark.parametrize("chunk", [1, 2, 5, 6, 132])
def test_v2_texture_chunk_types_skipped(tmp_path, chunk):
    b = V2Builder().file("/t.dds", b"pixels", chunk=chunk)
    with HashFsV2(write(tmp_path, b.build())) as fs:
        assert fs.read_file("/t.dds") is None
        assert fs.list_dir("/t.dds") is None


def test_v2_salted_archive(tmp_path):
    b = V2Builder(salt=58554)
    b.folder("/", folders=["def"])
    b.folder("/def", files=["a.sii"])
    b.file("/def/a.sii", b"salted")
    with HashFsV2(write(tmp_path, b.build())) as fs:
        assert fs.salt == 58554
        assert fs.read_file("/def/a.sii") == b"salted"
        assert [p for p, _, _ in fs.walk()] == ["/", "/def"]


def test_v2_duplicate_hash_first_wins(tmp_path):
    b = V2Builder().file("/a.sii", b"first").file("/b.sii", b"second")
    entry_a = struct.pack("<QIHH", hash_path("/a.sii"), 0, 1, 0)
    entry_dup = struct.pack("<QIHH", hash_path("/a.sii"), 5, 1, 0)  # points at b's metadata
    data = b.build(entry_table_override=entry_a + entry_dup, count=2)
    with HashFsV2(write(tmp_path, data)) as fs:
        assert fs.read_file("/a.sii") == b"first"


def test_v2_short_entry_table(tmp_path):
    data = V2Builder().file("/a", b"a").build(count=3)
    with pytest.raises(ValueError, match="entry table shorter than header says"):
        HashFsV2(write(tmp_path, data))


def test_v2_bad_zlib_data_propagates(tmp_path):
    b = V2Builder().file("/junk.sii", b"some data here" * 10).file("/ok.sii", b"ok")
    with HashFsV2(write(tmp_path, b.build(corrupt_data_for="/junk.sii"))) as fs:
        with pytest.raises(zlib.error):
            fs.read_file("/junk.sii")
        assert fs.read_file("/ok.sii") == b"ok"


def test_v2_truncated_folder_listing_raises_struct_error(tmp_path):
    b = V2Builder()
    bad_listing = struct.pack("<I", 3) + bytes([5, 5, 5]) + b"abcde"
    b.items.append(dict(path="/def", data=bad_listing, compress=True, flags=1,
                        chunk=129, gap_words=0))
    with HashFsV2(write(tmp_path, b.build())) as fs:
        with pytest.raises(struct.error):
            fs.list_dir("/def")


@pytest.mark.parametrize(
    "data",
    [
        b"PK\x03\x04" + b"\x00" * 60,
        V2Builder().build(magic=b"ZZZ#"),
        V2Builder().build(version=1),
        V2Builder().build(method=b"FNV1"),
        b"SCS#\x02\x00",
    ],
    ids=["zip", "magic", "version", "method", "short"],
)
def test_v2_rejects_non_v2_files(tmp_path, data):
    with pytest.raises(ValueError):
        HashFsV2(write(tmp_path, data))


def test_v2_constructor_failure_closes_file(tmp_path, monkeypatch):
    path = write(tmp_path, V2Builder().build(version=9))
    opened = _track_opened_files(monkeypatch)
    with pytest.raises(ValueError):
        HashFsV2(path)
    assert len(opened) == 1 and opened[0].closed


def test_v2_close(v2_basic):
    fs = HashFsV2(v2_basic)
    fs.f.close()
    assert fs.f.closed
    with HashFsV2(v2_basic) as fs2:
        pass
    assert fs2.f.closed


def test_each_reader_rejects_the_other_version(tmp_path):
    v1 = write(tmp_path, V1Builder().file("/a", b"a").build(), "v1.scs")
    v2 = write(tmp_path, V2Builder().file("/a", b"a").build(), "v2.scs")
    with pytest.raises(ValueError):
        HashFsV2(v1)
    with pytest.raises(ValueError):
        HashFsV1(v2)

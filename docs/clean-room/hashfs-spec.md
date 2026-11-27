# HashFS reader: clean-room specification and brief

Version 1.1, 2026-11-26. (1.1: names the CityHash version, from the implementer's notes.) Written for Mod Tutor (GPL-2.0), project owner Nerdy Pappy (GitHub: mteedev).

This document is the **only** source the implementer works from. It describes facts about the SCS HashFS archive format, in its author's own words, plus the exact interface Mod Tutor needs. It contains no code from any existing HashFS implementation.

---

## Part 1: Brief for the implementer

You are writing three small Python modules that read SCS Software's `.scs` archives (HashFS version 1 and version 2), for Mod Tutor, an open-source tool that teaches people to make paint-job mods for American Truck Simulator and Euro Truck Simulator 2.

### Clean-room rules (please follow strictly)

1. Work **only** from this document and the general knowledge in your head about Python, `struct` and `zlib`.
2. **Do not** look at, search for, or recall the source code of any existing HashFS reader. That includes TruckLib / TruckLib.HashFs (sk-zk), SCS Extractor, ConverterPIX, or any GitHub project that reads `.scs` files. If you know how one of them is written, set it aside and write your own structure from this spec.
3. For the CityHash64 algorithm (Part 3), you **may** use Google's original CityHash reference (MIT licence), because Mod Tutor credits it. Do not copy any other port of it.
4. Python 3.10+, **standard library only** (`struct`, `zlib`, `os`, `typing`). No third-party packages.
5. At the top of each file, put the provenance header from Part 7.
6. When you're done, write a short note listing anything in this spec you found unclear and how you decided it.

### What to deliver

Three files, to go in `modtutor/core/sources/`:

| File | Contains |
|---|---|
| `cityhash.py` | `cityhash64(data: bytes) -> int` |
| `hashfs1.py` | HashFS version 1 reader (Part 5) |
| `hashfs2.py` | HashFS version 2 reader (Part 6), plus `cityhash64` re-exported from `cityhash.py` |

Also deliver your own unit tests in a file named `test_cleanroom_hashfs.py` that build small archives in memory according to this spec and read them back.

The exact names, attributes and behaviors Mod Tutor relies on are listed in Part 4. Match them exactly; the rest of Mod Tutor and its existing tests use them.

---

## Part 2: Shared facts

### Byte order and compression

* Every multi-byte number in both versions is **little-endian**.
* "zlib" below means a standard zlib stream **with** its 2-byte header (what Python's `zlib.decompress()` accepts directly).

### Telling the versions apart

Both versions start with the same 6 bytes:

| Offset | Size | Meaning |
|---|---|---|
| 0 | 4 | Magic bytes: ASCII `SCS#` |
| 4 | 2 | Version number: `1` or `2` (unsigned) |

Some `.scs` files are ordinary ZIP archives instead (they start with `PK`). Those are handled elsewhere in Mod Tutor; your readers only need to reject them with `ValueError`.

### Paths and path hashing

Archives don't store file names in a table. Every file and folder is found by a 64-bit **hash of its path**. Paths inside Mod Tutor always look like `/def/vehicle/truck/peterbilt.579/data.sii`: forward slashes, starting with `/`.

To turn a path into the lookup hash:

1. If the path ends with `/` and is longer than one character, remove that trailing `/`.
2. Remove the leading `/`. The root folder `/` therefore becomes the **empty string**.
3. If the archive's **salt** (a 16-bit number in the header) is not zero, write the salt as **decimal text** in front of the path. Example: salt 58554 and path `def` gives the text `58554def`. Salt 0 means nothing is added.
4. Encode the text as UTF-8 and take **CityHash64** of the bytes (Part 3).

This is the same for version 1 and version 2.

Test values (from real archives):

| Path | Salt | Hash |
|---|---|---|
| `/` (root) | 0 | `0x9ae16a3b2f90404f` |
| `/def` | 0 | `0x2c6f469efb31c45a` |
| `/def/` (trailing slash) | 0 | `0x2c6f469efb31c45a` (same as `/def`) |
| `/def` | 58554 | `0x0c005bfc5825a2f8` |
| `/` (root) | 58554 | `0x393d2109607a350d` |

---

## Part 3: CityHash64

SCS uses Google's **CityHash64** (64-bit, no seed) **as in CityHash 1.0.x (1.0.3)**. CityHash 1.1 gives different results for inputs of 64 bytes or fewer. Implement it in `cityhash.py` from Google's reference description (MIT licence). Your result **must** reproduce these values exactly, or nothing in a real archive will be found:

| Input bytes | CityHash64 |
|---|---|
| empty | `0x9ae16a3b2f90404f` |
| `a` | `0x2420662cd003acfa` |
| `def` | `0x2c6f469efb31c45a` |
| `manifest.sii` | `0xb97fff7ce7377c95` |
| `def/vehicle/truck` | `0x8e71097578bca5e6` |
| `x` × 16 | `0x2774bffa7b3fc4fc` |
| `y` × 17 | `0x9f5a797e2ea1cc9b` |
| `z` × 33 | `0x17f876fc9f78359d` |
| `w` × 64 | `0xdaed4ad0dbd9514b` |
| `v` × 65 | `0x301f672187d99040` |
| `u` × 200 | `0xeb1fce705177c43c` |

The lengths are chosen to exercise every length branch of the algorithm (0–16, 17–32, 33–64, over 64, and the loop for long inputs). All arithmetic is on unsigned 64-bit values; in Python, mask with `0xFFFFFFFFFFFFFFFF` after multiplications and additions.

---

## Part 4: The interface Mod Tutor needs

### `cityhash.py`

* `cityhash64(data: bytes) -> int`

### `hashfs1.py`

Constants:

| Name | Value |
|---|---|
| `MAGIC` | `b"SCS#"` |
| `ENTRY_SIZE` | `32` |
| `FLAG_DIRECTORY` | `1` (bit 0) |
| `FLAG_COMPRESSED` | `2` (bit 1) |
| `FLAG_VERIFY` | `4` (bit 2) |
| `FLAG_ENCRYPTED` | `8` (bit 3) |

Names:

* `class HashFsLocked(Exception)`: raised when something can only be read by bypassing the archive's lock (see Part 5, "Mod Tutor's rules").
* `hash_path_v1(path: str, salt: int) -> int`: the path hash from Part 2.
* `class HashFsV1(filepath: str)`: opens and reads the header and entry table immediately.
  * Attributes: `f` (the open binary file object; Mod Tutor closes it with `f.close()`), `salt`, `hash_method` (string), `num_entries`, `start_offset` (entry-table offset), `bad_entries` (int), `encrypted_entries` (int).
  * `read_file(path) -> bytes | None`: the file's bytes, decompressed if needed; `None` if no such path or the path is a folder. Raises `HashFsLocked` for encrypted entries or data that won't decompress.
  * `list_dir(path) -> tuple[list[str], list[str]] | None`: `(subfolder names, file names)`, names only, no slashes; `None` if the folder isn't listed. Raises `HashFsLocked` as `read_file` does.
  * `close()`.
  * If the constructor fails partway, close the file before raising.

### `hashfs2.py`

* `cityhash64`, re-exported from `cityhash.py` (Mod Tutor's tests import it from here).
* `hash_path(path: str, salt: int = 0) -> int`: same hash as Part 2.
* `class HashFsV2(filepath: str)`: opens and reads the header and both tables immediately.
  * Attributes: `f`, `salt`, `hash_method`, `num_entries`.
  * `read_file(path) -> bytes | None` (as in v1; texture entries return `None`, see Part 6).
  * `list_dir(path) -> tuple[list, list] | None` (as in v1).
  * `walk(path="/")`: yields `(folder_path, subfolders, files)` for that folder and everything below it, like `os.walk`, with absolute paths such as `/def/vehicle`.
  * `close()`.

### Errors, both versions

| Situation | Raise |
|---|---|
| Wrong magic, wrong version, or hash method other than `CITY` | `ValueError` with a short plain-English message |
| v1 only: the lock-related cases in Part 5 | `HashFsLocked` |
| Truncated or corrupt data while reading one file | let `zlib.error` / `struct.error` propagate; Mod Tutor records those as "not readable" |

---

## Part 5: HashFS version 1

Version 1 is used by older mods, including some locked (protected) mods.

### Header (20 bytes)

| Offset | Size | Meaning |
|---|---|---|
| 0 | 4 | `SCS#` |
| 4 | 2 | Version = 1 |
| 6 | 2 | Salt (unsigned 16-bit) |
| 8 | 4 | Hash method, 4 ASCII characters; must be `CITY` |
| 12 | 4 | Number of entries (unsigned 32-bit) |
| 16 | 4 | Offset of the entry table from the start of the file (unsigned 32-bit) |

### Entry table

`number of entries` records of **32 bytes** each, back to back, starting at the entry-table offset:

| Offset in record | Size | Meaning |
|---|---|---|
| 0 | 8 | Path hash (unsigned 64-bit) |
| 8 | 8 | Offset of this entry's data from the start of the file |
| 16 | 4 | Flags (bits listed in Part 4) |
| 20 | 4 | CRC-32 of the uncompressed data (only meaningful when the "verify" bit is set; Mod Tutor doesn't need to check it) |
| 24 | 4 | Uncompressed size in bytes |
| 28 | 4 | Stored size in bytes (the zlib stream's length when compressed) |

### Entry data

* If the "compressed" bit is set: read *stored size* bytes at the data offset and zlib-decompress them.
* Otherwise: read *uncompressed size* bytes at the data offset.

### Folder listings (v1)

A folder entry (directory bit set) holds plain UTF-8 text: one name per line, lines separated by `\n` (tolerate `\r\n` and `\r` too; skip empty lines).

* A line starting with `*` is a **subfolder**; the name is the rest of the line.
* Any other line is a **file** name.

Observed in a real locked mod: **one folder can be split across several entries with the same hash**, each holding part of the listing. When that happens, the folder's contents are all of those parts together.

Also observed: a locked mod may have **no listing for the root folder** (`/`) while deeper folders like `/def` are listed. That's fine: `list_dir("/")` returns `None`, and Mod Tutor looks up known paths directly.

### Mod Tutor's rules for locked mods (must follow)

Mod Tutor reads only what an archive openly exposes. It never decrypts, repairs, or works around a lock. So:

1. **Use the header exactly as written.** If the entry table doesn't fit inside the file (offset under 20, or offset + entries × 32 past the end of the file), raise `HashFsLocked` with a message that says the table position doesn't fit and that Mod Tutor won't search for it elsewhere. Never scan the file for a table, and never try other salts.
2. **Entries whose data would run past the end of the file:** skip them, and count them in `bad_entries`.
3. **Entries with the encrypted bit:** count them in `encrypted_entries`. Reading one raises `HashFsLocked("entry is marked encrypted")`. Never attempt to decrypt.
4. **Data that won't decompress:** raise `HashFsLocked` saying so. Don't attempt repair.
5. **Duplicate hashes:** the first entry wins for files. For folders, extra entries with the same hash are extra parts of the listing (see above).

---

## Part 6: HashFS version 2

Version 2 is used by the base game and DLC archives (SCS's own files since about game version 1.50) and by some newer mods.

### Header (49 bytes)

| Offset | Size | Meaning |
|---|---|---|
| 0 | 4 | `SCS#` |
| 4 | 2 | Version = 2 |
| 6 | 2 | Salt (unsigned 16-bit; 0 in every SCS archive examined) |
| 8 | 4 | Hash method, `CITY` |
| 12 | 4 | Number of entries |
| 16 | 4 | Entry table: stored (compressed) length in bytes |
| 20 | 4 | Number of metadata words |
| 24 | 4 | Metadata table: stored (compressed) length in bytes |
| 28 | 8 | Entry table: offset from start of file (unsigned 64-bit) |
| 36 | 8 | Metadata table: offset from start of file (unsigned 64-bit) |
| 44 | 4 | Security descriptor offset (observed value 128; not needed) |
| 48 | 1 | Platform (observed value 0; not needed) |

### Entry table

Read *stored length* bytes at the entry-table offset and zlib-decompress them. The result is a run of **16-byte** records:

| Offset in record | Size | Meaning |
|---|---|---|
| 0 | 8 | Path hash |
| 8 | 4 | Metadata index: where this entry's metadata starts, counted in **4-byte words** from the start of the decompressed metadata table |
| 12 | 2 | Metadata word count: how many chunk words this entry has |
| 14 | 2 | Flags. Observed values 0, 4 and 5; bit 0 is set on every folder entry. The other bits aren't needed. |

The records are sorted by hash, ascending, in every archive examined. Don't rely on that; a dictionary keyed by hash is fine.

### Metadata table

Read *stored length* bytes at the metadata-table offset and zlib-decompress them.

For each entry, go to byte position *metadata index × 4*. There are *word count* 4-byte words (little-endian) there, one per chunk:

* **Top 8 bits** of the word: the **chunk type**.
* **Low 24 bits**: the chunk's **payload position**, counted in 4-byte words from the start of the decompressed metadata table. Verified for the first chunk word of every entry in three real archives (38,699 entries): the payload begins right after the entry's chunk words.

Chunk types observed:

| Type | Meaning | Mod Tutor needs it? |
|---|---|---|
| 128 | Plain file | Yes |
| 129 | Folder | Yes |
| 1, 2, 5, 6, 132 | Texture-related (packed images and their parts) | **No**: skip these entries; `read_file` returns `None` for them |

Use the **first** chunk word to decide: if its type is 128 or 129, the entry is a plain file or a folder; otherwise skip the entry.

### Plain-file and folder payload (16 bytes)

At the first chunk's payload position:

| Bytes | Meaning |
|---|---|
| 0–2, plus low 4 bits of byte 3 | Stored size (28-bit unsigned: byte 0 is lowest; the low nibble of byte 3 holds bits 24–27) |
| High 4 bits of byte 3 | Compression: 0 = stored as-is, 1 = zlib |
| 4–6, plus low 4 bits of byte 7 | Uncompressed size (28-bit unsigned, same layout) |
| High 4 bits of byte 7 | Observed 0; not needed |
| 8–11 | Observed 0; not needed |
| 12–15 | Data offset in **16-byte units** (multiply by 16 for the byte offset from the start of the file) |

Reading the data: seek to the byte offset. If the compression nibble is 1, read *stored size* bytes and zlib-decompress them; if it's 0, read *uncompressed size* bytes. In a real DLC archive, all 1,393 plain files read this way came back exactly the uncompressed size.

### Folder listings (v2)

A folder's data (after decompression) is binary:

| Part | Meaning |
|---|---|
| 4 bytes | Count of names (unsigned 32-bit) |
| *count* bytes | Length of each name in bytes, one byte per name, in order |
| the rest | The names' UTF-8 bytes, back to back, in the same order |

A name starting with `/` is a **subfolder** (drop the `/`); anything else is a **file**.

---

## Part 7: Provenance header for each file

Put this at the top of `cityhash.py`, `hashfs1.py` and `hashfs2.py`:

```
"""
<module name> - <one line on what it does>

Part of Mod Tutor (GPL-2.0). Clean-room implementation written from
docs/clean-room/hashfs-spec.md (v1.0, 2026-11-26) without reference to any
other HashFS reader's source code.
<For cityhash.py only: CityHash64 follows Google's CityHash reference
(Copyright (c) 2011 Google, Inc., MIT licence).>
"""
```

---

## Part 8: Acceptance (for Nerdy Pappy, on the laptop)

1. Put the three new files in `modtutor/core/sources/`, replacing the old `hashfs1.py` and `hashfs2.py`. Add the new `cityhash.py`. Put `test_cleanroom_hashfs.py` in `tests/`.
2. Run `python3 -m pytest -q`. Everything must pass, including the existing `tests/test_hashfs1.py` and `tests/test_vfs.py`, which use the interface in Part 4.
3. Real-archive check: re-run the ATS and ETS2 stock scans and `export-stock`. Then `git diff modtutor/stock` should show **no changes**. Identical output on all 45 trucks means the new reader reads the real archives exactly as the old one did.
4. Locked-mod check: scan Prof. Brower's locked 389 Legacy. Expect the same 3 cabins (Legacy Sleeper, Legacy Sleeper Drop, Legacy Expediter).
5. Update `NOTICE`: remove the TruckLib credit, and add the CityHash (Google, MIT) credit.

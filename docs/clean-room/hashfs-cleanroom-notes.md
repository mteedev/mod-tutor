# HashFS clean-room implementation: notes

Implementer's notes for `docs/clean-room/hashfs-spec.md` v1.0 (2026-11-26).

## How this was written

The code was written only from the spec, plus general knowledge of Python, `struct`, `zlib` and Google's CityHash reference algorithm. I did not look at, search for or fetch any HashFS reader, and I was not given the Mod Tutor repository or its old readers.

One limit: the implementer is an AI model trained on a large body of public code. I can't rule out that some existing HashFS reader was in that training data. I did not consult or recall one, and the code is structured from the spec.

## CityHash version (for spec v1.1)

**SCS uses CityHash64 from CityHash 1.0.x (the 1.0.3 reference), not 1.1.**

The first build used the 1.1 functions. It matched the 65- and 200-byte vectors and failed all the shorter ones. CityHash 1.1 changed the results for inputs of 64 bytes or fewer, but not for longer inputs. With the 1.0.x short-input functions, all 11 vectors in Part 3 match, and so do all 5 path-hash vectors in Part 2.

Suggested spec wording: "CityHash64 as in Google's CityHash 1.0.x (1.0.3). CityHash 1.1 gives different results for inputs of 64 bytes or fewer."

## Points that were unclear, and how they were decided

The project owner approved items 1–9 before the build.

1. **v1 compressed folder entries:** decompressed first, then parsed as text.
2. **v1, a file and a folder with the same hash:** the first entry's type wins. Later entries of the other type are ignored.
3. **v1 split folders:** if any part is encrypted, `list_dir` raises `HashFsLocked`. A part whose data runs past the end of the file is skipped and counted in `bad_entries`.
4. **v2 entry kind:** decided by the first chunk word's type (128/129). Flags bit 0 is ignored.
5. **v2 payload position:** taken from the chunk word's low 24 bits. The reader doesn't assume the payload sits right after the chunk words.
6. **v2 entry table shorter than `num_entries` records:** `ValueError("entry table shorter than header says")`.
7. **v2 errors:** v2 has no `HashFsLocked`. Bad zlib data raises `zlib.error`.
8. **Path input:** a missing leading `/` is accepted and `//` is folded to `/`, in both versions.
9. **`with` support:** both readers support `with`. The `f` attribute is kept.

Decided during the build (not covered by the spec):

10. **v1, encrypted entry that also runs past the end of the file:** counted in `bad_entries` only, not in `encrypted_entries`. The bounds check comes first because a skipped entry can't be read anyway.
11. **v1 line splitting:** only `\n`, `\r\n` and `\r` end a line. Python's `str.splitlines()` would also split on form feeds and Unicode line separators, so it isn't used.
12. **v1 merged listings:** a name that appears in more than one part is listed once, in the order first seen. Each part is split into lines on its own, so the end of one part never joins the start of the next.
13. **v2 duplicate hashes:** the spec doesn't say. The first entry wins, as in v1.
14. **v2 entries with metadata word count 0:** treated like texture entries (`read_file`/`list_dir` return `None`).
15. **v2 lazy decoding:** chunk words and payloads are decoded when a path is used, not when the archive opens. A corrupt entry then raises `struct.error` / `zlib.error` only on the read that touches it, as the error table asks. This also keeps opening a 38,000-entry archive fast.
16. **v2 compression nibble other than 0 or 1:** never observed. It raises `zlib.error("unsupported compression type N")` so Mod Tutor treats it as "not readable" rather than crashing a scan. Change it to `ValueError` if you'd rather it be loud.
17. **v2 `walk`:** top-down and depth-first, in listing order, like `os.walk`. Clearing or editing the `subfolders` list during the loop prunes the walk, as with `os.walk`. A subfolder with no listing of its own is not descended into. A start path that isn't a listed folder yields nothing. A folder hash seen twice is not walked again (cycle guard).
18. **Text decoding:** names and v1 listings are decoded as strict UTF-8. Invalid bytes raise `UnicodeDecodeError` (a `ValueError` subclass). The spec doesn't list this case. If real locked mods turn out to have non-UTF-8 names, switch to `errors="replace"`.
19. **v1 header too short / v2 header too short:** `ValueError("file is too short to be a HashFS archive")`.
20. **Imports:** the readers use `from .cityhash import cityhash64`, with a fallback to a plain `from cityhash import cityhash64` if a module is loaded outside the package.

## Test coverage

`tests/test_cleanroom_hashfs.py` (81 tests) covers:

- All CityHash and path-hash vectors, and path clean-up.
- v1: plain and compressed files and folders, line endings, salt, no root listing, split folders, duplicates, type clashes, encrypted files and folder parts, entries running past the end of the file, data that won't decompress, every table-doesn't-fit case, rejected files, closing the file when the constructor fails, constants.
- v2: files, folders, textures, `walk` (including pruning and unlisted subfolders), chunk type over flags, all texture chunk types, a payload that isn't right after the chunk words, salt, duplicates, short entry table, bad zlib data, a truncated listing, rejected files, closing the file when the constructor fails.

These tests share the implementer's reading of the spec, so they can't catch a misreading. The stock-scan diff in Part 8 step 3 is the real check.

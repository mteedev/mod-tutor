# Mod Tutor

Build American Truck Simulator and Euro Truck Simulator 2 mods, and learn how
they're made by hand while you do it. By Nerdy Pappy.

## Status

Build step 1: the `.sii` reader (`modtutor/core/sii.py`) and the layered file
tree (`modtutor/core/vfs.py`, sources in `modtutor/core/sources/`).

## Rule: no game or mod files in this repo

Never commit `.scs`, models, textures, or any definition files taken from the
game or from a mod (locked or unlocked). Tests use small synthetic fixtures
under `tests/fixtures/` with a fake truck, `example.hauler`, and every fixture
file starts with `# MODTUTOR-FIXTURE: synthetic`.

Enable the guard once per clone:

    git config core.hooksPath .githooks

## Running tests

    python3 -m pytest

## License

Free and open source under the GNU General Public License, version 2. See
`LICENSE` and `NOTICE`.

## Credits

The HashFS readers (`modtutor/core/sources/hashfs1.py`, `hashfs2.py`) are a
clean-room implementation written from the facts-only format spec in
`docs/clean-room/`. CityHash64 follows Google's CityHash 1.0.x reference (MIT).
By design the readers never bypass a mod's lock: no relocated entry tables,
no substituted salts, no decryption.

## Probing an archive

    python3 tools/probe_archive.py /path/to/mod.scs

Read-only. Shows the format, what's listed and readable, and any problems.

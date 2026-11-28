# Building and contributing to Mod Tutor

Everything for people who want to run Mod Tutor from the source, test it, cut a
release or help out. Just want to make paint jobs? Grab it from
[modtutor.net](https://modtutor.net) and see the [README](README.md).

## Running it from the source

    python3 -m venv .venv && source .venv/bin/activate
    pip install PySide6-Essentials pillow pytest
    python3 -m modtutor gui

## Running the tests

    python3 -m pytest

## Rule: no game or mod files in this repo

Never commit `.scs`, models, textures, or any definition files taken from the
game or from a mod (locked or unlocked). Tests use small synthetic fixtures
under `tests/fixtures/` with a fake truck, `example.hauler`, and every fixture
file starts with `# MODTUTOR-FIXTURE: synthetic`.

Turn on the guard once per clone:

    git config core.hooksPath .githooks

## Making a release

Releases are built by GitHub Actions (`.github/workflows/release.yml`): a Linux
AppImage and a Windows installer, each smoke-tested before it's published.

1. Set the version in `modtutor/__init__.py` and `pyproject.toml`, and add a
   section for it to `CHANGELOG.md` (the release notes come from there).
2. Commit and push, then tag:

       git tag v<version>
       git push origin v<version>

3. When the workflow finishes, the files are on the repo's Releases page.

"Run workflow" on the Actions tab builds both without publishing a release (the
files are under the run's Artifacts). To build the Linux app locally:

    pip install pyinstaller
    pyinstaller --noconfirm packaging/modtutor.spec
    dist/ModTutor/ModTutor --smoke
    APPIMAGETOOL=/path/to/appimagetool ./packaging/build_appimage.sh <version>

## Probing an archive

    python3 tools/probe_archive.py /path/to/mod.scs

Read-only. Shows the format, what's listed and readable, and any problems.

## How the archive readers work

The HashFS readers (`modtutor/core/sources/hashfs1.py`, `hashfs2.py`) are a
clean-room implementation written from the facts-only format spec in
`docs/clean-room/`. CityHash64 follows Google's CityHash 1.0.x reference (MIT).
By design the readers never bypass a mod's lock: no relocated entry tables,
no substituted salts, no decryption.

## License and credits

Mod Tutor is free and open source under the GNU General Public License,
version 2. See `LICENSE`.

- Professor Brower's artwork is © Mark Brower, used with permission. It is
  **not** covered by the GPL; see `NOTICE`.
- The bundled fonts (Bebas Neue, Pacifico, Barlow) are under the SIL Open Font
  License; see `NOTICE` and `modtutor/fonts/`.

Mod Tutor is not an official SCS Software product. American Truck Simulator
and Euro Truck Simulator 2 are trademarks of SCS Software.

<p align="center">
  <img src="modtutor/art/logo.png" alt="Mod Tutor" width="420">
</p>

<h3 align="center">Make truck mods the easy way, and learn how they're made while you do it.</h3>

<p align="center">
  Paint job mods for <b>American Truck Simulator</b> and <b>Euro Truck Simulator 2</b><br>
  <b>Linux & Windows</b> · Free & open source · By Nerdy Pappy
</p>

<p align="center">
  <a href="https://modtutor.net"><b>Download at modtutor.net</b></a> ·
  <a href="https://docs.modtutor.net">Docs</a> ·
  <a href="../../releases">Releases</a>
</p>

---

<p align="center">
  <img src="docs/images/in-game-mod-tutor-pete.jpg" alt="A Peterbilt 389 in game wearing the Mod Tutor Pete paint job" width="900"><br>
  <i>This paint job? Built in Mod Tutor, start to finish.</i>
</p>

## The easy way, and Under the Hood

Mod Tutor is two things at once.

**The easy way.** Pick a truck, drop in your skin, answer a few plain questions,
and press Build. You get a finished `.scs` mod, already sitting in your game's
mod folder. **No XML files to hunt down, no definition files to write, no
config to fiddle with.** Stock trucks are built in, and mod trucks are read
straight out of the mod you already have, then remembered for next time.

**Under the Hood.** Every answer you give writes a real line in the game's own
files, and Mod Tutor shows you that line, live, as you go. Each step is a
little flowchart with a *Why* under every decision. Use it for a week and
you'll know how a paint job mod is put together by hand. That's the point:
it's a **tutor**, not a black box.

## Six steps. Every one teaches.

| Step | What you do | What you learn |
|---|---|---|
| **1. Truck** | Pick a stock truck, or point at a truck mod you own | How the game finds a truck, and why every paint job is tied to one |
| **2. Skin** | Drop in your painted template | What the game does with your picture, and what to watch for |
| **3. Name it** | Name, price, unlock level, author | Which line goes in the paint job and which goes in the manifest |
| **4. Paint** | Plain, Metallic, or Color mask | What "airbrush" really means, and how a color mask maps to the color pickers |
| **5. Icons** | Make the shop icon and Mod Manager picture | The two sizes the game wants, and where each one shows up |
| **6. Build** | Pre-flight, then build | How it all gets packed, and why the game is fussy about the zip |

<p align="center">
  <img src="docs/images/stage-1-truck.jpg" alt="Step 1: choosing a truck" width="49%">
  <img src="docs/images/stage-4-paint.jpg" alt="Step 4: choosing a finish, with the hand-built file below" width="49%">
</p>

The bottom half of every screen is the **hand-built file**: the exact text the
game will read, with the line you just changed lit up.

## A picture editor, right on board

<p align="center">
  <img src="docs/images/stage-5-icons.jpg" alt="Step 5: the icon editor with text, stickers and both pictures" width="900">
</p>

No trip to a paint program for the little pictures. Mod Tutor makes the
**paint shop icon** and the **Mod Manager picture** for you, painted the way
the game will show your truck.

- One design, sized right for both pictures automatically, fonts and all
- **Text layers** with outline and shadow, three free fonts included
- **Stickers**: your own logos on a sticker shelf, ready for every mod
- Drag to place, scroll to zoom, hold **Ctrl** to fine-tune the shop icon on its own
- Already made your own pictures? Use those instead

## Pre-flight check. It never fails silently.

<p align="center">
  <img src="docs/images/preflight-ready.jpg" alt="The pre-flight dashboard showing all checks GO and READY TO SHIP" width="900">
</p>

Before anything is built, Mod Tutor runs a **pre-flight check** and lights up
every item GO, CAUTION or FAIL, each with a plain-English reason. No guessing
why a mod didn't show up in game.

There's no "save, then export, then find the file" dance either. Mod Tutor
builds straight from your answers and puts the mod right where the game looks.

## Meet Professor Brower

<p align="center">
  <img src="docs/images/teaching-moment.jpg" alt="Professor Brower slides up with his chalkboard to explain a problem" width="900">
</p>

When something needs fixing, Professor Brower slides up with his chalkboard and
explains it: what went wrong, why the game cares, and which step fixes it.
That's a **Teaching Moment**.

The Professor is Mark Brower, a longtime ATS modder and teacher, who lent his
likeness to Mod Tutor.

## Features at a glance

- **Linux and Windows**: an AppImage for Linux, an installer for Windows
- **No XML or definition files needed**: stock trucks built in, mod trucks read for you
- **Builds straight into your mod folder**, or a hand-built copy if you want to study it
- **On-board picture editor** for the shop icon and Mod Manager picture
- **Plain, Metallic and Color mask** finishes, with SCS's own metallic settings to start from
- **Lock any color**, or leave it open for players to change
- **Pre-flight check** with reasons, and Professor Brower's Teaching Moments
- **Project files** (`.mtproj`) so you can reopen a mod and change it later
- **Learn as you go**: live hand-built files, a *Why* on every decision, Knowledge boosters
- **Respects locked mods**: it reads only what a mod openly shares, never more
- **Free and open source**, GPL v2

## Learn more

- **Download:** [modtutor.net](https://modtutor.net)
- **Docs and guides:** [docs.modtutor.net](https://docs.modtutor.net)
- **Changes in each version:** [CHANGELOG.md](CHANGELOG.md)

---

# For developers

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

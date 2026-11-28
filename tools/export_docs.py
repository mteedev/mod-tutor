#!/usr/bin/env python3
"""
export_docs.py - everything Mod Tutor teaches, in one Markdown file, for writing the
website docs and wiki.

    python3 tools/export_docs.py                 -> dist/mod-tutor-docs-<version>.md
    python3 tools/export_docs.py --out FILE.md

It opens each stage off-screen and walks its flowchart in order, so the bubbles,
decisions, rules and teaching text are exactly what the app shows. Nothing is
copied by hand, so the docs can't drift from the app: run it again for each release
(the release workflow does, and attaches the file to the release).
"""
import argparse
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def md(text: str) -> str:
    """The app's little bits of HTML, as Markdown."""
    if not text:
        return ""
    t = text
    t = re.sub(r"<br\s*/?>", "\n", t)
    t = re.sub(r"</?b>", "**", t)
    t = re.sub(r"</?i>", "*", t)
    t = re.sub(r"</?code>", "`", t)
    t = re.sub(r'<a href="([^"]+)">([^<]+)</a>', r"[\2](\1)", t)
    t = re.sub(r"<li>", "\n- ", t)
    t = re.sub(r"</(p|h\d|div|ol|ul)>", "\n\n", t)
    t = re.sub(r"<h(\d)[^>]*>", lambda m: "\n" + "#" * (int(m.group(1)) + 1) + " ", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def quote(text: str) -> str:
    return "\n".join("> " + line if line else ">" for line in md(text).splitlines())


def clean(label: str) -> str:
    """A widget label without its keyboard-shortcut ampersand."""
    return label.replace("&&", "\0").replace("&", "").replace("\0", "&")


def choice_lines(choice) -> list:
    """How a decision is answered, and what it starts on. A tick box is described as a
    tick box, so its label can't be mistaken for the answer."""
    from PySide6.QtWidgets import QAbstractButton, QCheckBox, QRadioButton
    if isinstance(choice, QAbstractButton):
        widgets = [choice]
    else:
        widgets = [w for w in choice.findChildren(QAbstractButton) if w.text()]
    boxes = [w for w in widgets if isinstance(w, QCheckBox)]
    radios = [w for w in widgets if isinstance(w, QRadioButton)]
    out = []
    for box in boxes:
        state = "ticked" if box.isChecked() else "unticked"
        out += [f"Tick box: **{clean(box.text())}** ({state} to start).", ""]
    if radios:
        roads = ", ".join(f"**{clean(r.text())}**" for r in radios)
        start = [clean(r.text()) for r in radios if r.isChecked()]
        tail = f" (starts on **{start[0]}**)" if start else " (nothing picked to start)"
        out += [f"Choose one: {roads}{tail}.", ""]
    return out


def settings_section(menu) -> list:
    """The Settings menu, read from the real menu bar, with each option's own tooltip.
    Every option must have one: a new setting without a description fails the export."""
    out = ["## Settings", "",
           "The Settings menu holds Mod Tutor's own preferences. They're saved for you and "
           "are the same in every project. A change shows right away; no restart.", ""]
    for action in menu.actions():
        if action.isSeparator():
            continue
        sub = action.menu()
        name = clean(action.text())
        if sub is not None:
            options = [a for a in sub.actions() if not a.isSeparator()]
            out += [f"### {name}", "",
                    "Choose one: " + ", ".join(f"**{clean(a.text())}**" for a in options)
                    + ".", ""]
            for a in options:
                if not a.toolTip() or a.toolTip() == a.text().replace("&", ""):
                    raise SystemExit(f"Settings → {name} → {clean(a.text())} has no tooltip")
                out.append(f"- **{clean(a.text())}**: {a.toolTip()}")
            out.append("")
        else:
            if not action.toolTip() or action.toolTip() == action.text().replace("&", ""):
                raise SystemExit(f"Settings → {name} has no tooltip")
            out += [f"### {name}", "", action.toolTip(), ""]
    return out


def stage_section(number: int, title: str, stage, tips: dict) -> list:
    from PySide6.QtWidgets import QPushButton
    from modtutor.ui.flow import Bubble, ChoiceDiamond, Diamond
    out = [f"## Stage {number}: {title}", ""]
    for key, node, _item in stage.flow.nodes:
        tip = tips.get(key, {})
        marker = (stage.markers.get(key) or "").strip()
        if isinstance(node, ChoiceDiamond):
            roads = ", ".join(f"**{b.text()}**" for b in node.buttons.values())
            out += [f"### Decision: {node.question}", "", f"Choose one: {roads}.", ""]
        elif isinstance(node, Diamond):
            out += [f"### Decision: {node.question}", ""] + choice_lines(node.choice)
        elif isinstance(node, Bubble):
            out += [f"### {node.title.text()}", ""]
            rule = md(node.rule.text())
            if rule:
                out += [f"On screen: {rule}", ""]
            buttons = [b.text() for b in node.findChildren(QPushButton)
                       if b.text().strip() and not b.text().startswith("#")]   # not color swatches
            if buttons:
                out += ["Buttons: " + ", ".join(f"**{clean(b)}**" for b in buttons) + ".", ""]
        else:
            continue
        if tip.get("why"):
            out += [f"**Why:** {md(tip['why'])}", ""]
        if tip.get("booster"):
            out += ["**Knowledge booster:**", "", quote(tip["booster"]), ""]
        if tip.get("flyout"):
            out += ["**More (the ⓘ fly-out):**", "", quote(tip["flyout"]), ""]
        if marker:
            out += [f"*In the hand-built file, this is the line starting with `{marker}`.*", ""]
    return out


def build_markdown() -> str:
    from PySide6.QtWidgets import QApplication, QMenuBar
    from modtutor import __version__
    from modtutor.core import preflight
    from modtutor.core.paintjob import ID_RULES, NAME_RULES, SKIN_SIZES
    from modtutor.core.pictures import BUNDLED_FONTS
    from modtutor.ui.app import STAGES, add_settings_menu
    from modtutor.ui.theme import THEMES, settings_file_hint
    from modtutor.ui.buildstage import BuildStage
    from modtutor.ui.splash import ABOUT_HTML, DISCLAIMER, GUIDE_HTML, LONG_NAME, TAGLINE
    from modtutor.ui.stages import (IconsStage, NameItStage, PaintStage, Project, SkinStage,
                                    TruckStage)
    from modtutor.ui.tips import TIPS

    app = QApplication.instance() or QApplication([])
    _ = app
    lines = [
        f"# Mod Tutor {__version__}: everything the app teaches",
        "",
        f"*{LONG_NAME}. {TAGLINE}*",
        "",
        "This file is made from Mod Tutor itself by `tools/export_docs.py`, so every rule,",
        "tip and lesson below is word for word what the app shows. It's source material",
        "for the website docs and wiki. Text in quotes (>) is the app's own wording.",
        "",
        f"{DISCLAIMER}",
        "",
        "## Getting started (Help menu, F1)",
        "",
        re.sub(r"^#+ Getting started\s*", "", md(GUIDE_HTML)),
        "",
        "## How the screen works",
        "",
        "- Six stages along the top: " + ", ".join(f"{i + 1} {s}" for i, s in enumerate(STAGES))
        + ". Back and Next move between them; on the last stage, Next becomes **Done**.",
        "- Each stage is a small flowchart: **bubbles** are things you fill in, **diamonds** are "
        "decisions, and every decision shows **Why**. A choice diamond with three or more "
        "roads lights up the road you pick and dims the others.",
        "- The **Knowledge booster** line under the flowchart teaches as you click. The "
        "**ⓘ** badges open a fly-out with more.",
        "- The **hand-built file** at the bottom shows the exact file Mod Tutor will write, "
        "with the line for the thing you're on highlighted.",
        "- The start screen has **New paint job**, **Open project…** and recent projects. "
        "Projects are `.mtproj` files (plain JSON) that remember every answer.",
        "",
        "## The rules (as the app states them)",
        "",
        f"- {ID_RULES}",
        f"- {NAME_RULES}",
        f"- Skin: a square PNG; sizes {', '.join(f'{s} x {s}' for s in SKIN_SIZES)} "
        "(most templates are 2048 or 4096).",
        "- Mod Manager picture: 276 x 162. Paint shop icon: 256 x 64.",
        f"- Bundled fonts for the picture editor: {', '.join(BUNDLED_FONTS)}.",
        "",
    ]
    project = Project(profiles_root=None, bundled_root=None)
    classes = [TruckStage, SkinStage, NameItStage, PaintStage, IconsStage, BuildStage]
    for i, (title, cls) in enumerate(zip(STAGES, classes)):
        lines += stage_section(i + 1, title, cls(project), TIPS)

    lines += ["## The pre-flight check (Build stage)", "",
              "Before every build, Mod Tutor runs these checks one by one on its dashboard. Each "
              "lights **GO** (green), **CAUTION** (amber: worth knowing, the build still goes "
              "ahead) or **FAIL** (red: must be fixed). When everything passes: **READY TO "
              "SHIP!** On a failure, Professor Brower slides up with his board and teaches the "
              "lesson below, and each problem has a button to the stage that fixes it.", ""]
    for n, check in enumerate(preflight.CHECKS, 1):
        lines += [f"### {n:02d} {check.title}", "",
                  f"Fixed on stage {check.stage + 1} ({STAGES[check.stage]}).", "",
                  "**Professor Brower's lesson:**", "", quote(check.lesson), ""]

    bar = QMenuBar()
    menu, _group = add_settings_menu(bar, lambda _theme: None)
    lines += settings_section(menu)
    hint = settings_file_hint()
    lines += [f"The theme starts on **{THEMES[0].capitalize()}**. Settings are saved in "
              f"`{hint['linux']}` (Linux) or `{hint['windows']}` (Windows). Deleting that "
              "file puts every setting back to its default.", ""]

    lines += [
        "## Where things live",
        "",
        "| What | Linux | Windows |",
        "|---|---|---|",
        "| Game mod folder (ATS) | `~/.local/share/American Truck Simulator/mod` "
        "(hidden folder: Ctrl+H in file dialogs) | `Documents\\American Truck Simulator\\mod` |",
        "| Game mod folder (ETS2) | `~/.local/share/Euro Truck Simulator 2/mod` | "
        "`Documents\\Euro Truck Simulator 2\\mod` |",
        "| Mod Tutor's own folder (remembered mods, sticker shelf) | "
        "`~/.local/share/Mod Tutor` | `%APPDATA%\\Mod Tutor` |",
        f"| Settings (theme, recent projects) | `{hint['linux']}` | `{hint['windows']}` |",
        "| Projects (default) | `~/Documents/Mod Tutor` | `Documents\\Mod Tutor` |",
        "| Hand-built folder (optional copy) | `~/Documents/Mod Tutor/hand-built/<id>` | "
        "`Documents\\Mod Tutor\\hand-built\\<id>` |",
        "",
        "Help → Open my Mod Tutor folder opens Mod Tutor's own folder. It survives updates "
        "and uninstalls.",
        "",
        "## Installing",
        "",
        "**Linux (AppImage):** download `ModTutor-<version>-x86_64.AppImage`, make it runnable "
        "(right-click → Properties → Allow executing, or `chmod +x`), double-click. Some "
        "distros need `libfuse2` first (`sudo apt install libfuse2`). On first start it offers "
        "to add itself to the app menu (or Help → Add Mod Tutor to the app menu); then it "
        "has its own icon in the dock and shows up in search. Moving the AppImage or "
        "downloading a newer one updates the menu entry automatically.",
        "",
        "**Windows (installer):** run `ModTutor-Setup-<version>.exe`. It installs for your "
        "user account without an admin prompt (\"all users\" is optional), adds a Start menu "
        "entry and, if you like, a desktop icon. Mod Tutor isn't code-signed yet, so Windows "
        "may show \"Windows protected your PC\": click **More info → Run anyway**.",
        "",
        "## Frequently asked",
        "",
        "**I can't see my mod folder in the file dialog (Linux).** It's under `.local`, which "
        "is hidden. Press Ctrl+H to show hidden folders, or Ctrl+L and type the path. Scan a "
        "mod file… opens in the game's mod folder by itself until you've picked another.",
        "",
        "**It says \"No trucks in that file\".** Some truck mods come as several files; only "
        "one of them holds the truck. Pick that one. Mod Tutor remembers a scanned mod, so "
        "you only scan it once.",
        "",
        "**Can I use a locked mod?** Yes, as far as the mod openly allows: Mod Tutor reads "
        "what a locked mod exposes (its trucks and cabs) and never unlocks or decrypts "
        "anything.",
        "",
        "**My skin has no see-through areas. Is that wrong?** No. A solid skin covers the "
        "whole truck by design; the base color just won't show anywhere.",
        "",
        "**Do I have to save before building?** No. Mod Tutor builds straight from the "
        "answers on screen. Saving the project is only for coming back to change it later.",
        "",
        "**An amber caution came up. Can I still build?** Yes. Cautions are worth knowing "
        "(for example, an older copy of your mod will be replaced); only a FAIL stops the "
        "build.",
        "",
        "**Where's the hand-built version of my mod?** Tick \"Also save the hand-built "
        "folder\" on the Build stage. It's the same mod as plain folders and files, saved "
        "under Documents/Mod Tutor/hand-built, not in the mod folder, so the game doesn't "
        "load it twice.",
        "",
        "**What does the shop icon fine-tuning do?** On the Icons stage, holding Ctrl while "
        "dragging or scrolling changes the 256 x 64 shop icon only; the Mod Manager picture "
        "stays put. \"Match shop to Mod Manager\" undoes it.",
        "",
        "## About, credits and licenses",
        "",
        md(ABOUT_HTML),
        "",
    ]
    changelog = os.path.join(ROOT, "CHANGELOG.md")
    if os.path.isfile(changelog):
        text = open(changelog, encoding="utf-8").read()
        text = re.sub(r"^# Changelog\s*", "", text).replace("\n## ", "\n### ")
        lines += ["## Changelog", "", text.strip(), ""]
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    from modtutor import __version__
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=os.path.join(ROOT, "dist",
                                                      f"mod-tutor-docs-{__version__}.md"))
    args = parser.parse_args()
    text = build_markdown()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {args.out} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

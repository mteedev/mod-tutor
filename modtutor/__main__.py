"""
Mod Tutor command line.

    python3 -m modtutor scan MOD [--game ats|ets2] [--out FOLDER]
    python3 -m modtutor paintjob --profile P.json --cabin UNIT --skin S.png \\
        --id ID --name "Name" [--folder DIR] [--scs FILE.scs] [options]

scan: profiles every truck in a mod (folder, ZIP-style .scs/.zip, or HashFS
.scs). If --game is left off, you're asked once.
paintjob: builds a paint job mod from a finished skin and explains every file.
masktest: makes a test skin for learning what each color-mask picker controls.
gui: opens the Mod Tutor window (needs PySide6: pip install PySide6-Essentials).
"""
import argparse
import json
import os
import re
import sys

from modtutor.core.scan import GAMES, scan_source
from modtutor.core.sources import LockedArchive, UnsupportedSource


def ask_game() -> str:
    if not sys.stdin.isatty():
        raise SystemExit("Which game is this mod for? Add --game ats or --game ets2.")
    while True:
        answer = input("Which game is this mod for? [ats/ets2]: ").strip().lower()
        if answer in GAMES:
            return answer
        print("Please type ats or ets2.")


def cmd_scan(args) -> int:
    game = args.game or ask_game()
    locale = None
    if args.locale:
        from modtutor.core.locale import load_locale
        try:
            locale = load_locale(args.locale, args.lang)
        except (OSError, ValueError, LockedArchive, UnsupportedSource) as exc:
            print(f"Stopped: couldn't read the locale file: {exc}")
            return 2
    try:
        profiles = scan_source(args.mod, game=game, under=tuple(args.with_ or ()),
                               locale=locale)
    except (LockedArchive, UnsupportedSource) as exc:
        print(f"Stopped: {exc}")
        return 2
    if not profiles:
        print("No trucks found under /def/vehicle/truck/.")
        return 1
    for prof in profiles:
        if args.out and not prof.cabins:
            print(f"skipped {prof.truck}: no cabs in this archive (paint jobs or parts for a "
                  f"truck defined elsewhere), so nothing saved")
            continue
        print(prof.summary())
        if args.out:
            os.makedirs(args.out, exist_ok=True)
            dest = os.path.join(args.out, f"{prof.truck}.json")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(prof.to_json())
            print(f"  saved {dest}")
    return 0


def parse_color(text: str, label: str = "Base color") -> tuple:
    t = text.strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", t):
        raise SystemExit(f"{label} must look like #ffffff, not {text!r}.")
    return tuple(round(int(t[i:i + 2], 16) / 255, 6) for i in (0, 2, 4))


def cmd_paintjob(args) -> int:
    from modtutor.core.paintjob import (BuildError, ColorMask, ID_RULES, MODE_RULES, Metallic,
                                        NAME_RULES, PaintJobSpec, build_paintjob)
    profile = None
    if args.profile:
        with open(args.profile, encoding="utf-8") as fh:
            profile = json.load(fh)
    truck = args.truck or (profile or {}).get("truck")
    if not truck:
        raise SystemExit("Give --profile (from 'modtutor scan') or --truck.")
    mask = None
    if args.mode == "colormask":
        mask = ColorMask(red=parse_color(args.mask_red, "Red mask color"),
                         green=parse_color(args.mask_green, "Green mask color"),
                         blue=parse_color(args.mask_blue, "Blue mask color"),
                         red_locked=args.lock_mask_red, green_locked=args.lock_mask_green,
                         blue_locked=args.lock_mask_blue)
    metallic = None
    if args.metallic:
        metallic = Metallic(flip_color=parse_color(args.flip_color, "Flip color"),
                            flip_strength=args.flip_strength,
                            flake_color=parse_color(args.flake_color, "Flake color"),
                            flake_uvscale=args.flake_uvscale, flake_density=args.flake_density,
                            flake_shininess=args.flake_shininess,
                            flake_clearcoat_rolloff=args.flake_clearcoat_rolloff,
                            flip_color_locked=args.lock_flip_color,
                            flake_color_locked=args.lock_flake_color)
    spec = PaintJobSpec(
        truck=truck, cabins=args.cabin, skin_png=args.skin, id=args.id, name=args.name,
        author=args.author, mod_name=args.mod_name or "", description=args.description or "",
        version=args.version, price=args.price, unlock=args.unlock,
        base_color=parse_color(args.base_color), base_color_locked=args.lock_base_color,
        alternate_uvset=args.altuv, multiplayer_optional=args.mp_optional,
        icon_png=args.icon, mod_icon=args.mod_icon, mode=args.mode, mask=mask,
        metallic=metallic)
    try:
        result = build_paintjob(spec, profile)
    except BuildError as exc:
        print(f"Can't build yet: {exc}")
        return 2
    print(result.explain())
    if args.folder:
        result.write_folder(args.folder)
        print(f"\nHand-built version written to {args.folder}")
    if args.scs:
        result.write_scs(args.scs)
        print(f"Packed mod written to {args.scs}")
    if not (args.folder or args.scs):
        print("\n(Nothing written: add --folder and/or --scs.)")
    print(f"\n{ID_RULES}\n{NAME_RULES}\n{MODE_RULES[args.mode]}")
    return 0


def cmd_masktest(args) -> int:
    from modtutor.core.masktest import BANDS, WHAT_TO_RECORD, mask_test_skin
    try:
        img = mask_test_skin(args.size, args.repeats)
    except ValueError as exc:
        print(f"Can't make it: {exc}")
        return 2
    img.save(args.out)
    print(f"Mask test skin written to {args.out} ({args.size} x {args.size}).")
    print("Bands, top to bottom, repeated: " + ", ".join(name for name, _ in BANDS))
    print("Build it with:  modtutor paintjob --mode colormask --skin " + args.out + " ...")
    print(WHAT_TO_RECORD)
    return 0


def cmd_export_stock(args) -> int:
    """Trim scanned stock profiles to what a skinner needs and write them for shipping."""
    import json
    from modtutor.core.library import BUNDLED_ROOT, profiles_dir, trim_for_stock
    src = args.source or profiles_dir(args.game)
    dest = args.to or os.path.join(BUNDLED_ROOT, args.game)
    if not os.path.isdir(src):
        print(f"Nothing to export: {src} doesn't exist. Scan the game's trucks first.")
        return 2
    os.makedirs(dest, exist_ok=True)
    count = 0
    for name in sorted(os.listdir(src)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(src, name), encoding="utf-8") as fh:
            prof = json.load(fh)
        if not prof.get("cabins") or prof.get("mod_name"):
            continue                     # not a stock truck, or a remembered mod
        trimmed = trim_for_stock(prof)
        with open(os.path.join(dest, name), "w", encoding="utf-8") as fh:
            json.dump(trimmed, fh, indent=1, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
        count += 1
        print(f"  {trimmed['truck']}: {len(trimmed['cabins'])} cabs, "
              f"{len(trimmed['accessories'])} paintable parts")
    print(f"Exported {count} stock trucks to {dest}")
    return 0


def cmd_gui(args) -> int:
    try:
        from modtutor.ui.app import run
    except ImportError:
        print("The window needs PySide6. Install it with:  pip install PySide6-Essentials")
        return 2
    return run([sys.argv[0]])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="modtutor", description="Mod Tutor")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan the trucks in a mod")
    scan.add_argument("mod", help="mod folder, .zip or .scs")
    scan.add_argument("--game", choices=GAMES, help="which game the mod is for")
    scan.add_argument("--out", help="folder to write profile JSON files into")
    scan.add_argument("--locale", help="SCS locale.scs, for the names players see (e.g. Day Cab)")
    scan.add_argument("--lang", default="en_us", help="locale language folder (default en_us)")
    scan.add_argument("--with", dest="with_", action="append", metavar="ARCHIVE",
                      help="base-game archive to lay underneath, e.g. def.scs (repeatable)")
    scan.set_defaults(func=cmd_scan)

    pj = sub.add_parser("paintjob", help="build a paint job mod from a finished skin PNG")
    pj.add_argument("--profile", help="truck profile JSON from 'modtutor scan'")
    pj.add_argument("--truck", help="truck token, if not using --profile")
    pj.add_argument("--cabin", action="append", required=True,
                    help="cabin unit name the skin fits (repeat for more cabins)")
    pj.add_argument("--skin", required=True, help="finished skin PNG")
    pj.add_argument("--id", required=True, help="internal ID: lowercase, numbers, _; max 12")
    pj.add_argument("--name", required=True, help="paint shop name players see")
    pj.add_argument("--author", default="")
    pj.add_argument("--mod-name", help="Mod Manager title (defaults to --name)")
    pj.add_argument("--description")
    pj.add_argument("--version", default="1.0")
    pj.add_argument("--price", type=int, default=100)
    pj.add_argument("--unlock", type=int, default=0)
    pj.add_argument("--base-color", default="#ffffff", help="default paint color, e.g. #ffffff")
    pj.add_argument("--lock-base-color", action="store_true",
                    help="stop players changing the base color (some company skins need this)")
    pj.add_argument("--altuv", action="store_true", help="the template uses the alternate UV set")
    pj.add_argument("--mp-optional", action="store_true", help="mark the mod optional in multiplayer")
    pj.add_argument("--icon", help="256 x 64 paint shop icon (made from the skin if missing)")
    pj.add_argument("--mod-icon", help="Mod Manager picture (made from the skin if missing)")
    pj.add_argument("--mode", choices=("airbrush", "colormask"), default="airbrush",
                    help="airbrush = artwork skin; colormask = color-changing skin")
    pj.add_argument("--mask-red", default="#ff0000", help="colormask: red area's starting color")
    pj.add_argument("--mask-green", default="#00ff00", help="colormask: green area's starting color")
    pj.add_argument("--mask-blue", default="#0000ff", help="colormask: blue area's starting color")
    pj.add_argument("--lock-mask-red", action="store_true", help="colormask: players can't change red")
    pj.add_argument("--lock-mask-green", action="store_true", help="colormask: players can't change green")
    pj.add_argument("--lock-mask-blue", action="store_true", help="colormask: players can't change blue")
    pj.add_argument("--metallic", action="store_true", help="metallic flake (airbrush mode only)")
    pj.add_argument("--flip-color", default="#ff0000")
    pj.add_argument("--flip-strength", type=float, default=0.27)
    pj.add_argument("--flake-color", default="#00ff00")
    pj.add_argument("--flake-uvscale", type=float, default=32.0,
                    help="how many times the flake pattern repeats (bigger = finer flakes)")
    pj.add_argument("--flake-density", type=float, default=1.0)
    pj.add_argument("--flake-shininess", type=float, default=50.0)
    pj.add_argument("--flake-clearcoat-rolloff", type=float, default=2.2)
    pj.add_argument("--lock-flip-color", action="store_true")
    pj.add_argument("--lock-flake-color", action="store_true")
    pj.add_argument("--folder", help="write the hand-built folders and files here")
    pj.add_argument("--scs", help="write the packed .scs mod here")
    pj.set_defaults(func=cmd_paintjob)

    mt = sub.add_parser("masktest", help="make a test skin to learn the color-mask pickers")
    mt.add_argument("--out", required=True, help="PNG to write")
    mt.add_argument("--size", type=int, default=4096)
    mt.add_argument("--repeats", type=int, default=4, help="how many times the bands repeat")
    mt.set_defaults(func=cmd_masktest)

    ex = sub.add_parser("export-stock", help="trim scanned stock trucks for shipping")
    ex.add_argument("--game", required=True, choices=("ats", "ets2"))
    ex.add_argument("--from", dest="source", help="profiles folder (default: your data folder)")
    ex.add_argument("--to", help="where to write (default: modtutor/stock/<game>)")
    ex.set_defaults(func=cmd_export_stock)

    gui = sub.add_parser("gui", help="open the Mod Tutor window")
    gui.set_defaults(func=cmd_gui)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

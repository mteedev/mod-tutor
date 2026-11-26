"""
Mod Tutor command line.

    python3 -m modtutor scan MOD [--game ats|ets2] [--out FOLDER]

Scans every truck in a mod (folder, ZIP-style .scs/.zip, or HashFS .scs) and
prints a summary. With --out, writes one profile JSON per truck. If --game is
left off, you're asked once.
"""
import argparse
import os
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
    try:
        profiles = scan_source(args.mod, game=game)
    except (LockedArchive, UnsupportedSource) as exc:
        print(f"Stopped: {exc}")
        return 2
    if not profiles:
        print("No trucks found under /def/vehicle/truck/.")
        return 1
    for prof in profiles:
        print(prof.summary())
        if args.out:
            os.makedirs(args.out, exist_ok=True)
            dest = os.path.join(args.out, f"{prof.truck}.json")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(prof.to_json())
            print(f"  saved {dest}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="modtutor", description="Mod Tutor")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan the trucks in a mod")
    scan.add_argument("mod", help="mod folder, .zip or .scs")
    scan.add_argument("--game", choices=GAMES, help="which game the mod is for")
    scan.add_argument("--out", help="folder to write profile JSON files into")
    scan.set_defaults(func=cmd_scan)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

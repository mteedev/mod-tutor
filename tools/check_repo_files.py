#!/usr/bin/env python3
"""
check_repo_files.py - refuse commits that contain game or mod files.

Run by .githooks/pre-commit on the files being committed, or by hand:
    python3 tools/check_repo_files.py            # checks every tracked file
    python3 tools/check_repo_files.py FILE ...   # checks just these

Rules:
  1. Asset and archive types are never allowed anywhere.
  2. .sii/.sui files are only allowed under tests/fixtures/, and each one must
     carry the synthetic-fixture marker on its first line.
  3. JSON under modtutor/stock/ must be a trimmed stock profile (made by
     `modtutor export-stock`): names and codes only, never a scanned mod.
"""
import json
import os
import subprocess
import sys

BLOCKED_EXT = {".scs", ".zip", ".7z", ".rar", ".pmd", ".pmg", ".pmc", ".pma",
               ".pia", ".tobj", ".dds", ".mat"}
DEF_EXT = {".sii", ".sui"}
MARKER = "# MODTUTOR-FIXTURE: synthetic"


def problems_for(path):
    ext = os.path.splitext(path)[1].lower()
    norm = path.replace("\\", "/")
    if ext in BLOCKED_EXT:
        return [f"{path}: {ext} files are game/mod assets and are never committed"]
    if ext in DEF_EXT:
        if not norm.startswith("tests/fixtures/"):
            return [f"{path}: definition files may only live under tests/fixtures/"]
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                first = fh.readline()
        except FileNotFoundError:
            return []          # being deleted
        if not first.startswith(MARKER):
            return [f"{path}: missing the synthetic-fixture marker on line 1"]
    if ext == ".json" and norm.startswith("modtutor/stock/"):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            return []
        except ValueError:
            return [f"{path}: not valid JSON"]
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from modtutor.core.library import is_trimmed_stock
        if not is_trimmed_stock(data):
            return [f"{path}: only trimmed stock profiles (modtutor export-stock) may ship"]
    return []


def main(argv):
    files = argv[1:] or subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    errors = [e for f in files for e in problems_for(f)]
    for e in errors:
        print("BLOCKED:", e, file=sys.stderr)
    if errors:
        print("\nNo truck, game or mod files go in this repo. Keep real files outside it.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
"""release_notes.py VERSION - print that version's section of CHANGELOG.md for the release page."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
version = sys.argv[1] if len(sys.argv) > 1 else ""
text = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
match = re.search(rf"^## {re.escape(version)}\b.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
body = match.group(1).strip() if match else f"Mod Tutor {version}."
print(body + "\n\nNot an official SCS Software product.")

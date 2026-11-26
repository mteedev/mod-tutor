"""
tips.py - the teaching text for the flowchart: one place for all of it.

Each field gets:
    booster  - one line for the "Knowledge booster" bar under the flowchart
    flyout   - a few lines for the (i) badge's hover fly-out
Decision diamonds also get:
    why      - the note that always shows under the diamond

All wording is Mod Tutor's own.
"""

TIPS = {
    "id": {
        "booster": "The ID ends up in the unit name and in every file name, so the game "
                   "reads it in many places. That's why its rules are strict.",
        "flyout": "<b>Why so picky?</b><br>The game builds names like "
                  "<code>widewhite.peterbilt.389.paint_job</code> from your ID.<br><br>"
                  "<b>Keep it unique.</b> If two mods use the same ID on the same truck, "
                  "only one of them shows up in the paint shop.",
    },
    "name": {
        "booster": "Players see the Name in the paint shop. The ID stays behind the scenes.",
        "flyout": "<b>Free text.</b> Capitals, spaces and numbers are all fine.<br><br>"
                  "The only thing it can't hold is a double quote (\"), because the "
                  "name sits inside quotes in the file.",
    },
    "base_color": {
        "booster": "The base color shows wherever your skin is transparent (artwork skins) "
                   "or black (color-changing skins).",
        "flyout": "<b>How the file stores it:</b> three numbers from 0 to 1 for red, "
                  "green and blue. White is (1, 1, 1).<br><br>"
                  "Mod Tutor converts the picker's #hex color for you, so no "
                  "calculator needed.",
    },
    "lock_base": {
        "booster": "The game's own default is locked. Mod Tutor always writes this line "
                   "out, so nothing is left to chance.",
        "flyout": "<b>Locked:</b> players get your color, no picker.<br>"
                  "<b>Unlocked:</b> players pick any color in the paint shop.",
        "why": "Company skins keep their brand color. Most other skins let players choose.",
    },
}

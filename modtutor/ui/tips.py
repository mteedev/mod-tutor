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

TIPS.update({
    "game": {
        "booster": "Pick the game first. ATS and ETS2 have different trucks, folders and "
                   "settings, so everything after this depends on it.",
        "flyout": "<b>Why first?</b> The truck list, the folder paths and the mod's "
                  "settings all change with the game.<br><br>Mod Tutor remembers your last "
                  "choice. Changing it clears the truck and cabins.",
    },
    "source": {
        "booster": "Most skinners paint the trucks that come with the game. Mod trucks "
                   "work too: Mod Tutor reads them without unpacking anything.",
        "flyout": "<b>Stock:</b> trucks from the game and its DLCs, ready to pick.<br>"
                  "<b>Mod:</b> scan a truck mod's .scs, .zip or folder. Locked mods work "
                  "too, as far as they openly allow.",
        "why": "Most skinners paint stock trucks. No game install needed.",
    },
    "truck": {
        "booster": "Behind every truck is a short code like peterbilt.579. The paint job's "
                   "name and folder are built from it.",
        "flyout": "<b>Type to search</b>, for example \"pete\".<br><br>"
                  "The code under the hood (the <i>token</i>) is what goes in the files. "
                  "SCS spells International as <code>intnational</code>, so never type "
                  "tokens by hand.",
    },
    "cabins": {
        "booster": "Tick every cab your template covers. The paint job only shows up in "
                   "the shop for the cabs you tick.",
        "flyout": "<b>One skin, several cabs?</b> Yes, when the cabs share a template "
                  "layout. SCS does it too: its Peterbilt 579 skins cover both sleepers "
                  "at once, while the Day Cab gets its own.<br><br>"
                  "Each tick becomes a <code>suitable_for</code> line.",
    },
    "skin": {
        "booster": "SCS ships its own skins at 2048 x 2048. 4096 gives finer detail at "
                   "about four times the file size.",
        "flyout": "<b>Square, and a power of two:</b> 1024, 2048 or 4096.<br><br>"
                  "Transparent areas show the player's base color on artwork skins. "
                  "Your PNG isn't copied anywhere until you build.",
    },
    "altuv": {
        "booster": "Templates are drawn for one of two UV layouts. The setting must match "
                   "the template you painted on, or the skin lands in the wrong places.",
        "flyout": "<b>UV layout</b> = how the flat picture wraps around the 3D truck.<br>"
                  "Some trucks have a second, mirrored layout so one side doesn't show "
                  "lettering backwards.<br><br>The template's readme or name usually "
                  "says which one it uses.",
        "why": "It depends on the template you painted on. Check the template's readme.",
    },
})

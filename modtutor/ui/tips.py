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
        "booster": "The base color shows wherever your skin is see-through (Plain and "
                   "Metallic) or black (Color mask). Unlocked, players pick their own.",
        "flyout": "<b>How the file stores it:</b> three numbers from 0 to 1 for red, "
                  "green and blue. White is (1, 1, 1).<br><br>"
                  "Mod Tutor converts the picker's #hex color for you, so no "
                  "calculator needed.<br><br>"
                  "<b>Lock this color:</b> players get your color, no picker. Company "
                  "skins often lock their brand color.",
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
    "finish": {
        "booster": "Plain and Metallic both write airbrush: true. \"Airbrush\" is just the "
                   "game's word for \"the skin shows its own colors\".",
        "flyout": "<b>Plain (airbrush):</b> your skin's colors go on the truck; see-through "
                  "areas show the base color.<br>"
                  "<b>Metallic:</b> the same, plus metallic flakes that sparkle and shift "
                  "color with the light.<br>"
                  "<b>Color mask:</b> your skin's red, green and blue areas each take a color "
                  "the player picks in the shop.",
        "why": "Pick one road. Plain is a fine choice: lots of skinners prefer a flat look. "
               "The game doesn't allow metallic flakes on a color mask.",
    },
    "metallic": {
        "booster": "These settings go in their own little file, pulled into the paint job "
                   "by an @include line. SCS builds its metallic paint jobs the same way.",
        "flyout": "<b>Flip color:</b> the tint you see at a glancing angle.<br>"
                  "<b>Flake color:</b> the color of the sparkles.<br>"
                  "<b>Flake scale:</b> higher means smaller, finer flakes.<br>"
                  "<b>Density, shine, clearcoat:</b> how many flakes, how bright, and how "
                  "the clear coat fades at the edges.<br><br>"
                  "Unlocked colors can be changed by players in the shop.",
    },
    "mask": {
        "booster": "The mask colors in your skin never show on the truck. Red, green and "
                   "blue only choose which color picker paints that spot.",
        "flyout": "<b>In the paint shop:</b> the 1st picker is the base color, then red "
                  "areas = 2nd picker, green = 3rd, blue = 4th. Black areas show the base "
                  "color.<br><br>Where the stripes land is up to your layout on the "
                  "template.",
    },
    "own_shop": {
        "booster": "The shop icon sits in the paint shop list, 256 x 64. The game prints "
                   "the paint job's name above it, so text on the icon is up to you.",
        "flyout": "<b>Made your own?</b> Tick it and choose the file. Exactly 256 x 64 is "
                  "best; other sizes get fitted.<br><br><b>No icon?</b> Mod Tutor makes one "
                  "from your skin. Without any icon the shop shows a blank tile.",
        "why": "Already made a 256 x 64 icon? Use it. If not, Mod Tutor makes one.",
    },
    "own_mm": {
        "booster": "The Mod Manager picture is 276 x 162. The game prints the mod's name "
                   "and author under it.",
        "flyout": "<b>Made your own?</b> Tick it and choose the file. Exactly 276 x 162 is "
                  "best; other sizes get fitted.<br><br>It's saved in the mod as "
                  "<code>mod_icon.jpg</code>, and the manifest's <code>icon:</code> line "
                  "points to it.",
        "why": "Already made a 276 x 162 picture? Use it. If not, Mod Tutor makes one.",
    },
    "shop_file": {
        "booster": "Behind the scenes: your icon becomes a .dds picture, a tiny .tobj pointer "
                   "and a .mat file that links them to the paint job's icon line.",
        "flyout": "PNG or JPG. A different shape gets trimmed at the edges to fit, so "
                  "keep the important part in the middle.",
    },
    "mm_file": {
        "booster": "The Mod Manager picture is a plain JPG at the top of the mod, next to "
                   "the manifest. No pointers needed.",
        "flyout": "PNG or JPG. A different shape gets trimmed at the edges to fit, so "
                  "keep the important part in the middle.",
    },
    "pictures": {
        "booster": "One design makes both pictures: the same part of your skin, cut to each "
                   "shape. A color mask shows your picked colors, never raw red, green and blue.",
        "flyout": "<b>Drag</b> the big picture to choose what shows.<br>"
                  "<b>Scroll</b> to zoom in or out.<br><br>"
                  "If a picture comes out all one color (white on white), Mod Tutor shades "
                  "the edges so it still reads as a tile.",
    },
    "author": {
        "booster": "The author goes in the manifest, the mod's ID card. The Mod Manager "
                   "prints it under the mod's picture.",
        "flyout": "<b>Your modder name</b>, as players should see it. Several people? "
                  "Separate them with commas.<br><br>Mod Tutor remembers it, so you "
                  "type it once. No double quotes (\").",
    },
    "layers": {
        "booster": "Text and stickers are drawn into the pictures when the mod is built. "
                   "The game only ever sees the finished pictures.",
        "flyout": "<b>Starting layout:</b> the name big at the bottom right, your author name "
                  "small under it.<br><b>Drag</b> a text or sticker on the picture to move "
                  "it.<br><b>Show on shop icon:</b> untick for lines too small for 256 x 64."
                  "<br><br>Positions and sizes follow the picture's shape, so one layout "
                  "fits both pictures.",
    },
    "price": {
        "booster": "Price and unlock sit in the paint job file itself, next to its name. "
                   "SCS's own paint jobs cost a few thousand dollars.",
        "flyout": "<b>In game dollars.</b> Mod skins are often cheap (100) so players can "
                  "try them; there's no wrong answer.",
    },
    "unlock": {
        "booster": "The unlock level hides the paint job until the player reaches that level.",
        "flyout": "<b>0</b> means every player can buy it straight away, which is what most "
                  "skinners use.",
    },
    "details": {
        "booster": "These go in manifest.sii, the mod's ID card, plus mod_description.txt "
                   "for the info panel. Both sit at the top of the mod.",
        "flyout": "<b>Mod title:</b> the name in the Mod Manager list. Leave it empty to use "
                  "the paint job's name.<br><b>Version:</b> bump it when you update the mod, "
                  "e.g. 1.1.<br><b>Description:</b> plain text; new lines are fine.",
    },
    "mp": {
        "booster": "Multiplayer (Convoy) normally needs every player to have the same mods. "
                   "Optional mods are the exception.",
        "flyout": "<b>Optional:</b> players without your mod can still join; they just don't "
                  "see the paint job.<br><br>Paint jobs are a good fit for optional, because "
                  "they don't change how the game plays.",
        "why": "A paint job only changes looks, so it's safe to make it optional.",
    },
    "dest": {
        "booster": "Mods live in the game's mod folder. Mod Tutor finds it for you on Linux "
                   "and Windows.",
        "flyout": "<b>My mod folder:</b> ready to tick in the Mod Manager right away.<br>"
                  "<b>A folder I choose:</b> for sharing, uploading or keeping a copy.",
        "why": "The game's mod folder means you can test it straight away.",
    },
    "where": {
        "booster": "A .scs file is a zip with a different name. Mod Tutor packs it the way the "
                   "game expects, Windows-style, even on Linux.",
        "flyout": "<b>File name:</b> starts as your ID plus .scs. Players see the Mod "
                  "Manager title, not the file name.<br><br><b>Hand-built folder:</b> the "
                  "same mod unpacked, so you can see every folder and file, saved in "
                  "Documents/Mod Tutor/hand-built.",
    },
    "preflight": {
        "booster": "Every check runs before anything is written, so a broken mod never "
                   "reaches your mod folder.",
        "flyout": "",
    },
})

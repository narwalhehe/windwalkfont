#!/usr/bin/env fontforge
"""Build TrueType font NSTMKai.ttf from /tmp/nstm_svg/*.svg using FontForge."""

import json
import os
import fontforge

CHARMAP_FILE = "/tmp/nstm_charmap.json"
SVG_DIR = "/tmp/nstm_svg"
OUT_SFD = "/home/joseph/Documents/Chinese Font/NSTMKai.sfd"
OUT_TTF = "/home/joseph/Documents/Chinese Font/NSTMKai.ttf"

with open(CHARMAP_FILE, "r") as f:
    charmap = json.load(f)

font = fontforge.font()
font.encoding = "UnicodeFull"
font.fontname = "NSTMKai"
font.familyname = "NSTMKai"
font.fullname = "NSTMKai Regular"
font.weight = "Regular"
font.ascent = 800
font.descent = 200

imported = 0
missing = 0
for cp_str in sorted(charmap.keys(), key=int):
    cp = int(cp_str)
    svg_path = os.path.join(SVG_DIR, "%d.svg" % cp)
    if not os.path.exists(svg_path):
        missing += 1
        continue
    glyph = font.createChar(cp)
    glyph.importOutlines(svg_path)
    imported += 1
    if imported % 500 == 0:
        print("Imported %d/%d glyphs..." % (imported, len(charmap)))

print("Total imported: %d, missing: %d" % (imported, missing))
print("Saving SFD to %s..." % OUT_SFD)
font.save(OUT_SFD)
print("Generating TTF to %s..." % OUT_TTF)
font.generate(OUT_TTF)
print("Done!")

"""Makes ui/fonts/montserrat.ttf from the full variable font: weights 400 to 700, and all letters,
figures and signs the apps can meet. Only needed again if the font itself changes.

    python make_font.py path/to/Montserrat[wght].ttf
"""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

font = TTFont(sys.argv[1])
font = instancer.instantiateVariableFont(font, {"wght": (400, 400, 700)})
for glyph in font.getGlyphOrder():  # a few signs that look the same at every weight are not listed
    if glyph not in font["gvar"].variations:
        font["gvar"].variations[glyph] = []
wanted = set()
for first, last in ((0x20, 0x7E), (0xA0, 0x24F), (0x2B0, 0x36F), (0x370, 0x3FF), (0x400, 0x52F), (0x1E00, 0x1EFF), (0x2000, 0x22FF), (0x2500, 0x25FF)):
    wanted.update(range(first, last + 1))
options = subset.Options()
options.layout_features = ["kern", "mark", "mkmk", "ccmp", "locl", "liga", "tnum", "pnum", "lnum", "frac", "numr", "dnom", "sups", "subs", "case", "ordn", "calt", "rvrn"]
options.name_IDs = ["*"]
options.notdef_outline = True
cut = subset.Subsetter(options)
cut.populate(unicodes=wanted)
cut.subset(font)
out = Path(__file__).parent / "ui" / "fonts" / "montserrat.ttf"
subset.save_font(font, str(out), options)
print(out, out.stat().st_size, "bytes,", len(font.getGlyphOrder()), "glyphs,", [(a.axisTag, a.minValue, a.maxValue) for a in font["fvar"].axes])

"""An empty .notdef is drawn as a box, and keeps the width the font gave it."""

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from support.handlers.glyph_handler import GlyphHandler


def _font(path, otf, notdef_width):
    order = [".notdef", "space", "A"]
    fb = FontBuilder(1000, isTTF=not otf)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({0x20: "space", 0xA0: "space", 0x41: "A"})
    widths = {".notdef": notdef_width, "space": 250, "A": 600}
    if otf:
        pens = {g: T2CharStringPen(widths[g] - 500, None) for g in order}  # nominalWidthX is 500
    else:
        pens = {g: TTGlyphPen(None) for g in order}
    for pen, points in ((pens["A"], ((50, 0), (300, 700), (550, 0))),):
        pen.moveTo(points[0])
        for point in points[1:]:
            pen.lineTo(point)
        pen.closePath()
    if otf:
        fb.setupCFF("Probe", {}, {g: p.getCharString() for g, p in pens.items()}, {"nominalWidthX": 500, "defaultWidthX": 640})
    else:
        fb.setupGlyf({g: p.glyph() for g, p in pens.items()})
    fb.setupHorizontalMetrics({g: (w, 0) for g, w in widths.items()})
    fb.setupHorizontalHeader(ascent=900, descent=-250)
    fb.setupNameTable({"familyName": "Probe", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.save(path)
    return TTFont(path)


@pytest.mark.parametrize("otf", [False, True])
@pytest.mark.parametrize("width", [90, 372, 500, 640])
def test_an_empty_notdef_is_drawn_inside_its_own_width(tmp_path, otf, width):
    font = _font(tmp_path / "a", otf, width)
    handler = GlyphHandler(font)
    handler.validate()
    assert handler.fix()
    font.save(tmp_path / "b")

    saved = TTFont(tmp_path / "b")
    glyphs = saved.getGlyphSet()
    pen = BoundsPen(glyphs)
    glyphs[".notdef"].draw(pen)
    assert pen.bounds and 0 < pen.bounds[0] < pen.bounds[2] < width
    assert saved["hmtx"][".notdef"][0] == width
    if otf:
        assert saved["CFF "].cff.topDictIndex[0].CharStrings[".notdef"].width == width
    again = GlyphHandler(saved)
    again.validate()
    assert not again.fix()


def test_a_notdef_with_no_width_gets_half_an_em(tmp_path):
    font = _font(tmp_path / "a", True, 0)
    handler = GlyphHandler(font)
    handler.validate()
    assert handler.fix() and font["hmtx"][".notdef"][0] == 500

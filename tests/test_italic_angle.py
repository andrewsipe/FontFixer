"""post.italicAngle is measured on vertical stems only.

The diagonal of an N leans left even in an upright font. Sampling it with H and I wrote a positive angle (around 7
degrees) on upright fonts, because H and I read as 0 and were dropped by the 2 degree floor, leaving N alone.
"""

import math
import sys
from pathlib import Path

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from FontFixer.support.style_analyzer import FontStyleAnalyzer  # noqa: E402

H = [(50, 0), (50, 700), (150, 700), (150, 400), (350, 400), (350, 700), (450, 700), (450, 0), (350, 0), (350, 300), (150, 300), (150, 0)]
I = [(50, 0), (50, 700), (150, 700), (150, 0)]
N = [(50, 0), (50, 700), (160, 700), (440, 230), (440, 700), (550, 700), (550, 0), (440, 0), (160, 470), (160, 0)]


def font(shear_degrees=0.0, glyphs=("H", "I", "N"), style="Regular") -> TTFont:
    shapes = {"H": H, "I": I, "N": N}
    fb = FontBuilder(1000, isTTF=True)
    order = [".notdef", *glyphs]
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({ord(g): g for g in glyphs})
    k = math.tan(math.radians(shear_degrees))
    built = {}
    for name in order:
        pen = TTGlyphPen(None)
        pts = shapes.get(name, I)
        for i, (x, y) in enumerate(pts):
            (pen.moveTo if i == 0 else pen.lineTo)((round(x + y * k), y))
        pen.closePath()
        built[name] = pen.glyph()
    fb.setupGlyf(built)
    fb.setupHorizontalMetrics({g: (700, 50) for g in order})
    fb.setupHorizontalHeader(ascent=900, descent=-250)
    fb.setupNameTable({"familyName": "Probe", "styleName": style})
    fb.setupOS2()
    fb.setupPost()
    return fb.font


def angle(f: TTFont) -> float:
    return FontStyleAnalyzer(f).italic_angle


def test_an_upright_font_measures_zero_even_though_n_has_a_diagonal():
    assert angle(font()) == 0.0


def test_an_upright_font_with_only_n_and_h_measures_zero():
    assert angle(font(glyphs=("H", "N"))) == 0.0


@pytest.mark.parametrize("degrees", [8.0, 12.0, 15.0])
def test_a_sheared_font_measures_its_angle_with_the_right_sign(degrees):
    measured = angle(font(shear_degrees=degrees, style="Italic"))
    assert measured == pytest.approx(-degrees, abs=0.6)  # forward lean is negative


def test_a_backslanted_font_measures_positive():
    assert angle(font(shear_degrees=-10.0, style="Backslanted")) == pytest.approx(10.0, abs=0.6)


def test_a_font_with_only_n_is_not_guessed_from_the_diagonal():
    assert angle(font(glyphs=("N",))) == 0.0


def test_a_named_italic_with_a_shallow_slant_keeps_its_stored_angle():
    f = font(shear_degrees=1.0, style="Italic")
    f["post"].italicAngle = -1.0
    assert angle(f) == pytest.approx(-1.0, abs=0.3)


# ---- H and I disagree: never average them into an angle neither glyph has ----------------------------------

def disagreeing(stored: float, h_shear=12.0, i_shear=31.0) -> TTFont:
    f = font(shear_degrees=h_shear, glyphs=("H", "I"), style="Italic")
    glyf = f["glyf"]
    k = math.tan(math.radians(i_shear))
    pen = TTGlyphPen(None)
    for i, (x, y) in enumerate(I):
        (pen.moveTo if i == 0 else pen.lineTo)((round(x + y * k), y))
    pen.closePath()
    glyf["I"] = pen.glyph()
    f["post"].italicAngle = stored
    return f


def test_when_h_and_i_disagree_the_one_nearest_the_stored_angle_wins():
    assert angle(disagreeing(stored=-12.0)) == pytest.approx(-12.0, abs=0.6)


def test_when_h_and_i_disagree_and_nothing_is_stored_h_wins():
    assert angle(disagreeing(stored=0.0)) == pytest.approx(-12.0, abs=0.6)


# ---- stale Italic names on an upright outline: the outlines decide -----------------------------------------

def test_an_upright_outline_with_stale_italic_names_loses_its_wrong_stored_angle():
    f = font(style="Italic")
    f["post"].italicAngle = 11.93
    assert angle(f) == 0.0


def test_a_real_italic_keeps_its_angle_when_the_names_say_italic():
    f = font(shear_degrees=9.0, style="Italic")
    f["post"].italicAngle = -9.0
    assert angle(f) == pytest.approx(-9.0, abs=0.6)


def test_an_italic_with_nothing_measurable_keeps_its_stored_angle():
    f = font(glyphs=("N",), style="Italic")
    f["post"].italicAngle = -9.0
    assert angle(f) == pytest.approx(-9.0, abs=0.1)


def stair_font(style="Italic", declared=-15.0) -> TTFont:
    """H and I built from 100-tall blocks, each shifted right 25 units: every long edge is vertical, the letter leans."""
    def stairs():
        pen = TTGlyphPen(None)
        left, right, x = [], [], 0
        for i in range(8):
            y0, y1 = i * 100, (i + 1) * 100
            left += [(x, y0), (x, y1)]
            right += [(x + 100, y0), (x + 100, y1)]
            x += 25
        pen.moveTo(left[0])
        for pt in left[1:]:
            pen.lineTo(pt)
        for pt in reversed(right):
            pen.lineTo(pt)
        pen.closePath()
        return pen.glyph()

    order = [".notdef", "H", "I", "l", "E"]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({ord(c): c for c in "HIlE"})
    fb.setupGlyf({n: (TTGlyphPen(None).glyph() if n == ".notdef" else stairs()) for n in order})
    fb.setupHorizontalMetrics({g: (700, 50) for g in order})
    fb.setupHorizontalHeader(ascent=900, descent=-250)
    fb.setupNameTable({"familyName": "Probe", "styleName": style})
    fb.setupOS2()
    fb.setupPost(italicAngle=declared)
    return fb.font


def test_a_stair_stepped_italic_keeps_its_angle_whatever_the_edges_say():
    assert angle(stair_font()) == pytest.approx(-15.0, abs=1.5)


def test_a_flipped_sign_is_corrected_when_the_edges_and_the_shape_agree():
    f = font(shear_degrees=13.0, style="Italic")
    f["post"].italicAngle = 13.0  # the right lean, written with the wrong sign
    assert FontStyleAnalyzer(f)._outlines_say_sign_flipped() == pytest.approx(-13.0, abs=0.5)
    assert angle(f) == pytest.approx(-13.0, abs=0.5)


def test_a_correct_angle_is_not_called_flipped():
    f = font(shear_degrees=13.0, style="Italic")
    f["post"].italicAngle = -13.0
    assert FontStyleAnalyzer(f)._outlines_say_sign_flipped() is None


def test_no_flip_when_the_whole_shape_does_not_lean_the_edges_way():
    f = stair_font(declared=15.0)  # edges all vertical: not a flip case at all
    assert FontStyleAnalyzer(f)._outlines_say_sign_flipped() is None


def test_a_shallow_lean_under_the_statistic_floor_keeps_its_measured_angle():
    f = font(shear_degrees=1.4, style="Regular")
    f["post"].italicAngle = 1.4  # wrong sign; the statistic (under 2) would zero it
    assert angle(f) == pytest.approx(-1.4, abs=0.4)


# ---- a second measure may overrule the area statistic, and only when it agrees with the stem edges ------------

def test_a_confirmed_stem_angle_overrules_a_wrong_area_angle(monkeypatch):
    # Chutz: stems lean 14 degrees, the area statistic of H and I read 2.
    f = font(shear_degrees=14.0, glyphs=("H", "I", "N"), style="Italic")
    analyzer = FontStyleAnalyzer(f)
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: 2.13)
    monkeypatch.setattr(analyzer, "_confirmed_stem_angle", lambda: -14.0)
    assert analyzer.italic_angle == -14.0


def test_a_small_difference_leaves_a_designers_round_angle_alone(monkeypatch):
    analyzer = FontStyleAnalyzer(font(shear_degrees=17.0, style="Italic"))
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: -17.0)
    monkeypatch.setattr(analyzer, "_confirmed_stem_angle", lambda: -18.2)
    assert analyzer.italic_angle == -17.0


def test_an_unconfirmed_edge_angle_overrules_nothing(monkeypatch):
    analyzer = FontStyleAnalyzer(font(shear_degrees=14.0, style="Italic"))
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: 2.13)
    monkeypatch.setattr(analyzer, "_confirmed_stem_angle", lambda: None)
    assert analyzer.italic_angle == 2.13


def test_the_real_second_measure_confirms_clean_sheared_stems(monkeypatch):
    from FontCore import core_slant_measure

    monkeypatch.setattr(core_slant_measure, "CONFIRM_SAMPLES", 6)  # the test font has few letters
    f = font(shear_degrees=14.0, glyphs=("H", "I", "N"), style="Italic")
    assert FontStyleAnalyzer(f)._confirmed_stem_angle() == pytest.approx(-14.0, abs=0.4)


def test_an_upright_default_on_a_lean_axis_is_written_as_zero(monkeypatch):
    # Extendomatic: a slant axis, upright stems at the default, and an area statistic that read 6.96 on them.
    f = font(shear_degrees=15.0, glyphs=("H", "I", "N"), style="Regular")
    analyzer = FontStyleAnalyzer(f)
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: 13.15)
    monkeypatch.setattr(analyzer, "_confirmed_stem_angle", lambda: 15.0)
    monkeypatch.setattr(analyzer, "_upright_default_on_a_lean_axis", lambda: True)
    assert analyzer.italic_angle == 0.0


def test_a_default_that_leans_keeps_its_angle_even_on_a_lean_axis(monkeypatch):
    # Blak: slnt default 16 at the end of its range, stems measure 15.97, the stored angle 16. Burns and Grotek likewise.
    f = font(shear_degrees=16.0, glyphs=("H", "I", "N"), style="Regular")
    analyzer = FontStyleAnalyzer(f)
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: 16.0)
    monkeypatch.setattr(analyzer, "_confirmed_stem_angle", lambda: None)
    monkeypatch.setattr(analyzer, "_upright_default_on_a_lean_axis", lambda: False)
    assert analyzer.italic_angle == 16.0


def test_the_real_check_does_not_call_a_leaning_default_upright(monkeypatch):
    from FontCore import core_slant_measure

    monkeypatch.setattr(core_slant_measure, "lean_axes", lambda font: {"slnt": 32.0})
    f = font(shear_degrees=16.0, glyphs=("H", "I", "N"), style="Regular")
    assert FontStyleAnalyzer(f)._upright_default_on_a_lean_axis() is False


def test_the_real_check_calls_an_upright_default_on_a_lean_axis_upright(monkeypatch):
    from FontCore import core_slant_measure

    monkeypatch.setattr(core_slant_measure, "lean_axes", lambda font: {"slnt": 20.0})
    f = font(shear_degrees=0.0, glyphs=("H", "I", "N"), style="Regular")
    assert FontStyleAnalyzer(f)._upright_default_on_a_lean_axis() is True


def test_an_upright_backslant_with_a_fixed_lean_keeps_its_angle(monkeypatch):
    f = font(shear_degrees=8.0, glyphs=("H", "I", "N"), style="Regular")
    analyzer = FontStyleAnalyzer(f)
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: -3.08)
    monkeypatch.setattr(analyzer, "_confirmed_stem_angle", lambda: -7.98)
    monkeypatch.setattr(analyzer, "_upright_default_on_a_lean_axis", lambda: False)
    assert analyzer.italic_angle == -7.98


def test_an_italic_font_keeps_its_default_position_even_with_a_lean_axis(monkeypatch):
    f = font(shear_degrees=12.0, glyphs=("H", "I", "N"), style="Italic")
    analyzer = FontStyleAnalyzer(f)
    monkeypatch.setattr(analyzer, "_calculate_italic_angle_unchecked", lambda min_slant=2.0: -12.0)
    monkeypatch.setattr(analyzer, "_upright_default_on_a_lean_axis", lambda: True)
    assert analyzer.italic_angle == -12.0


def test_a_static_upright_font_is_not_a_dial():
    assert FontStyleAnalyzer(font(shear_degrees=8.0, glyphs=("H", "I", "N"), style="Regular"))._upright_default_on_a_lean_axis() is False


def test_an_angle_you_set_in_the_overrides_file_outranks_every_measure(tmp_path, monkeypatch):
    path = tmp_path / "TWK_Burns-CustomVariableUpright.ttf"
    f = font(shear_degrees=15.0, glyphs=("H", "I", "N"), style="Regular")
    f.save(path)
    overrides = tmp_path / "slope_overrides.txt"
    overrides.write_text("TWK_Burns*  angle 0\n")
    monkeypatch.setenv("FONTCORE_SLOPE_OVERRIDES", str(overrides))
    assert FontStyleAnalyzer(TTFont(path)).italic_angle == 0.0


def test_without_an_override_the_measures_decide(tmp_path, monkeypatch):
    path = tmp_path / "Other-VariableItalic.ttf"
    font(shear_degrees=12.0, glyphs=("H", "I", "N"), style="Italic").save(path)
    overrides = tmp_path / "slope_overrides.txt"
    overrides.write_text("TWK_Burns*  angle 0\n")
    monkeypatch.setenv("FONTCORE_SLOPE_OVERRIDES", str(overrides))
    assert FontStyleAnalyzer(TTFont(path)).italic_angle == pytest.approx(-12.0, abs=0.6)

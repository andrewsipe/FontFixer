"""When there was no comparison (one font read by itself), the style name stands in for it. Bold always comes from the name."""

import pytest
from fontTools.ttLib import TTFont

from support.style_analyzer import FontStyleAnalyzer
from tests.test_italic_angle import font


def analyzer(tmp_path, filename="Probe-Regular.ttf", family="Probe", lean=0.0, **names):
    """names: id2, id4, id17"""
    f = font(shear_degrees=lean, glyphs=("H", "I", "N"))
    f["name"].names = []
    for key, text in {"id1": family, "id2": "Regular", **names}.items():
        f["name"].setName(text, int(key[2:]), 3, 1, 0x409)
    f.save(tmp_path / filename)
    return FontStyleAnalyzer(TTFont(tmp_path / filename))


@pytest.mark.parametrize("style", ["Italic", "BoldItalic", "BOLDITALIC", "BoldOblique", "BoldIta", "LightIt", "MediumObl", "Slanted",
                                   "NarrowBackslant", "LightInclined", "BoldRotalic", "Cursive"])
@pytest.mark.parametrize("lean", [0.0, 12.0])
def test_a_slope_word_in_the_filename_or_the_style_name_is_italic(tmp_path, style, lean):
    assert analyzer(tmp_path, f"Probe-{style}.ttf", lean=lean).is_italic
    assert analyzer(tmp_path, "probe.ttf", id17=style, lean=lean).is_italic
    assert analyzer(tmp_path, "probe.ttf", id2=style, lean=lean).is_italic


@pytest.mark.parametrize("style", ["Regular", "Script", "Bold", "Digital", "Kit", "Reverse"])
def test_a_leaning_font_without_a_slope_word_is_not_italic(tmp_path, style):
    assert not analyzer(tmp_path, f"Probe-{style}.ttf", id17=style, lean=15.0).is_italic


def test_a_slope_word_in_the_family_name_is_not_a_style(tmp_path):
    a = analyzer(tmp_path, "ProbeCursive-Bold.ttf", family="Probe Cursive", id2="Bold", id4="Probe Cursive Bold")
    assert not a.is_italic and a.is_bold


def test_a_semibold_linked_as_the_bold_of_its_family_stays_bold(tmp_path):
    assert analyzer(tmp_path, "Probe-Semibold.ttf", id2="Bold", id17="Semibold").is_bold


def test_bold_is_read_from_the_filename(tmp_path):
    assert analyzer(tmp_path, "Probe-BoldItalic.ttf", id2="Not for desktop use").is_bold


def test_nameid_2_does_not_outvote_the_real_style_name(tmp_path):
    # an old run wrote Italic into nameID 2 from a wrong flag
    assert not analyzer(tmp_path, id2="Italic", id17="Regular").is_italic


@pytest.mark.parametrize("style, bold, oblique", [("BoldItalic", True, False), ("BOLDITALIC", True, False), ("BoldOblique", True, True),
                                                  ("BoldIta", True, False), ("SemiBoldItalic", False, False), ("DemiboldObl", False, True)])
def test_bold_and_oblique_are_read_from_one_word_names(tmp_path, style, bold, oblique):
    a = analyzer(tmp_path, "probe.ttf", id17=style)
    assert (a.is_bold, a.is_oblique) == (bold, oblique)

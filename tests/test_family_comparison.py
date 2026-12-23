"""A run compares each font with the upright of its family. With no upright in the run, the name and the lean must agree."""

import sys

import pytest
from fontTools.ttLib import TTFont

from FontFixer import main as cli
from tests.test_italic_angle import font


def run(tmp_path, monkeypatch, capsys, fonts, *args, own_folders=False):
    """fonts: {filename stem: (lean, stored angle, italic flag)}. Returns ({stem: (italic flag, angle, nameID 2)}, output)."""
    paths = {}
    for stem, (lean, angle, flag) in fonts.items():
        f = font(shear_degrees=lean, glyphs=("H", "I", "E", "L", "l"))
        f["post"].italicAngle = angle
        f["head"].modified = f["head"].created = 3_000_000_000
        f["name"].names = []
        f["name"].setName(stem.partition("-")[0], 1, 3, 1, 0x409)
        f["name"].setName("Italic" if flag else "Regular", 2, 3, 1, 0x409)
        f["OS/2"].fsSelection = 1 if flag else 64
        folder = tmp_path / stem if own_folders else tmp_path
        folder.mkdir(exist_ok=True)
        paths[stem] = folder / f"{stem}.ttf"
        f.save(paths[stem])
    monkeypatch.setattr(sys, "argv", ["fontfixer", "-r", str(tmp_path), "--handlers", "os2,style", *args])
    try:
        cli.main()
    except SystemExit as e:
        assert not e.code
    out = {}
    for stem, p in paths.items():
        t = TTFont(p)
        out[stem] = (bool(t["OS/2"].fsSelection & 1), round(t["post"].italicAngle), t["name"].getDebugName(2))
    return out, " ".join(capsys.readouterr().out.split())


@pytest.mark.parametrize("own_folders", [False, True])
def test_a_leaning_cut_is_italic_whatever_its_name(tmp_path, monkeypatch, capsys, own_folders):
    got, text = run(tmp_path, monkeypatch, capsys, {"Probe-Regular": (0, 0, False), "Probe-Turbo": (8, 0, False), "Probe-Back": (-6, 0, False)},
                    own_folders=own_folders)
    assert got == {"Probe-Regular": (False, 0, "Regular"), "Probe-Turbo": (True, -8, "Italic"), "Probe-Back": (True, 6, "Italic")}
    assert "to check" not in text


def test_without_an_upright_only_a_leaning_font_named_italic_is_italic(tmp_path, monkeypatch, capsys):
    got, text = run(tmp_path, monkeypatch, capsys, {"Probe-Italic": (12, 0, False), "Doodad-Script": (20, -20, False), "Gadget-Italic": (0, -12, True)})
    assert got == {"Probe-Italic": (True, -12, "Italic"), "Doodad-Script": (False, 0, "Regular"), "Gadget-Italic": (False, 0, "Regular")}
    assert "Gadget-Italic.ttf: named Italic, but this run has no upright of its family to compare it with, and its letters hardly lean" in text
    assert "Probe-Italic.ttf: " not in text


def test_weight_numbers_out_of_order_are_listed_and_not_changed(tmp_path, monkeypatch, capsys):
    _, text = run(tmp_path, monkeypatch, capsys, {"Probe-Regular": (0, 0, False), "Probe-Bold": (0, 0, False)})
    number = TTFont(tmp_path / "Probe-Bold.ttf")["OS/2"].usWeightClass
    assert f"Probe-Bold.ttf has weight number {number}, and the lighter Probe-Regular.ttf has {number}" in text


def test_a_standard_width_word_sets_the_width_number_and_other_words_are_listed(tmp_path, monkeypatch, capsys):
    fonts = {f"Probe-{s}": (0, 0, False) for s in ("Regular", "Condensed", "Narrow")}
    _, text = run(tmp_path, monkeypatch, capsys, fonts)
    assert [TTFont(tmp_path / f"{f}.ttf")["OS/2"].usWidthClass for f in fonts] == [5, 3, 5]
    assert "Probe-Regular.ttf has width number 5, and the narrower Probe-Narrow.ttf has 5" in text
    assert "Condensed.ttf has width number" not in text


def test_the_most_upright_of_a_leaning_family_gets_angle_0(tmp_path, monkeypatch, capsys):
    got, _ = run(tmp_path, monkeypatch, capsys, {"Probe-Regular": (5, -5, False), "Probe-Slanted": (15, 0, False)})
    assert got == {"Probe-Regular": (False, 0, "Regular"), "Probe-Slanted": (True, -15, "Italic")}


def test_swapped_files_are_listed_and_keep_their_slope(tmp_path, monkeypatch, capsys):
    before = {"Probe-Thin": (False, 0, "Regular"), "Probe-ThinItalic": (True, -12, "Italic")}
    got, text = run(tmp_path, monkeypatch, capsys, {"Probe-Thin": (12, 0, False), "Probe-ThinItalic": (0, -12, True)})
    assert got == before
    assert "Probe-Thin.ttf: named the wrong way round? Probe-ThinItalic.ttf is its pair" in text


@pytest.mark.parametrize("stat, italic", [(0, False), (1, True), (None, True)])
def test_a_lone_variable_italic_follows_its_tables_from_the_first_run(tmp_path, stat, italic):
    from tests.test_variable_flags import FS_ITALIC, _fix, _variable

    path = _variable(tmp_path / "Probe-VariableItalic.ttf", italic_bits=False, stat_ital=stat, style="Italic")
    assert [bool(_fix(path)[0] & FS_ITALIC) for _ in range(2)] == [italic, italic]


def test_a_second_run_changes_nothing(tmp_path, monkeypatch, capsys):
    fonts = {"Probe-Regular": (0, 0, False), "Probe-Turbo": (8, 0, False), "Gadget-Italic": (12, -12, True)}
    run(tmp_path, monkeypatch, capsys, fonts)
    paths = {s: (tmp_path / f"{s}.ttf") for s in fonts}
    before = {s: p.read_bytes() for s, p in paths.items()}
    try:
        cli.main()
    except SystemExit as e:
        assert not e.code
    assert {s: p.read_bytes() for s, p in paths.items()} == before

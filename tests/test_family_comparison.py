"""A run compares each font with the upright of its family. Regular is the answer unless that comparison shows an italic."""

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


def test_without_an_upright_an_italic_or_a_script_is_regular(tmp_path, monkeypatch, capsys):
    got, text = run(tmp_path, monkeypatch, capsys, {"Probe-Italic": (12, -12, True), "Doodad-Script": (20, -20, False)})
    assert got == {"Probe-Italic": (False, -12, "Regular"), "Doodad-Script": (False, -20, "Regular")}
    assert "Probe-Italic.ttf: named Italic, but this run has no upright of its family to compare it with. It's set to Regular" in text


def test_the_most_upright_of_a_leaning_family_gets_angle_0(tmp_path, monkeypatch, capsys):
    got, _ = run(tmp_path, monkeypatch, capsys, {"Probe-Regular": (5, -5, False), "Probe-Slanted": (15, 0, False)})
    assert got == {"Probe-Regular": (False, 0, "Regular"), "Probe-Slanted": (True, -15, "Italic")}


def test_swapped_files_are_listed_and_keep_their_slope(tmp_path, monkeypatch, capsys):
    before = {"Probe-Thin": (False, 0, "Regular"), "Probe-ThinItalic": (True, -12, "Italic")}
    got, text = run(tmp_path, monkeypatch, capsys, {"Probe-Thin": (12, 0, False), "Probe-ThinItalic": (0, -12, True)})
    assert got == before
    assert "Probe-Thin.ttf: named the wrong way round? Probe-ThinItalic.ttf is its pair" in text


def test_a_lone_variable_italic_is_regular_from_the_first_run(tmp_path, monkeypatch, capsys):
    from tests.test_variable_flags import FS_ITALIC, _fix, _variable

    path = _variable(tmp_path / "Probe-VariableItalic.ttf", italic_bits=False, stat_ital=0, style="Italic")
    assert not _fix(path)[0] & FS_ITALIC
    assert not _fix(path)[0] & FS_ITALIC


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

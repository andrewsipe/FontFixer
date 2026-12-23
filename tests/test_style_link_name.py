"""nameID 2 follows the italic flags when FontFixer changes them."""

from fontTools.ttLib import TTFont

from tests.test_variable_flags import _fix, _variable

FS_ITALIC = 0x01


def _name(path, name_id=2):
    return TTFont(path, recalcTimestamp=False)["name"].getDebugName(name_id)


def test_the_style_handler_writes_nameid_2_with_the_flags(tmp_path):
    _variable(tmp_path / "Probe-VariableUpright.ttf", italic_bits=False, stat_ital=0)
    path = _variable(tmp_path / "Probe-VariableItalic.ttf", italic_bits=False, stat_ital=1)
    font = TTFont(path, recalcTimestamp=False)
    font["post"].italicAngle = -12.0
    font.save(path)
    fs, _ = _fix(path)
    assert fs & FS_ITALIC and _name(path) == "Italic"

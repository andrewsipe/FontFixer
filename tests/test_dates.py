"""head.created / head.modified stored as a Unix time (or with junk in the top bytes) are repaired from the stored bytes."""

import struct
import time

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from support.font_fixer import FontFixer
from support.data_models import HANDLER_DATES
from support.handlers.dates_handler import DatesHandler, MAC_EPOCH_OFFSET
from support.utilities import capture_fonttools_warnings, drop_repaired_date_warnings

UNIX_2018 = 1525132800  # 2018-05-01 00:00 UTC
MAC_2015 = 1425254400 + MAC_EPOCH_OFFSET  # 2015-03-02 00:00 UTC


def _write(path, created, modified):
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef"])
    fb.setupCharacterMap({})
    fb.setupGlyf({".notdef": TTGlyphPen(None).glyph()})
    fb.setupHorizontalMetrics({".notdef": (500, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "Probe", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.font.save(str(path))
    # Write the raw values straight into head, bypassing fontTools' own handling.
    data = bytearray(path.read_bytes())
    font = TTFont(str(path))
    offset = font.reader.tables["head"].offset
    font.close()
    data[offset + 20:offset + 36] = struct.pack(">QQ", created, modified)
    path.write_bytes(bytes(data))
    return path


def _stored(path):
    font = TTFont(str(path))
    created, modified = struct.unpack(">QQ", font.reader["head"][20:36])
    font.close()
    return created, modified


def _fix(path, validate_only=False):
    fixer = FontFixer(enabled_handlers=[HANDLER_DATES.full_name], quiet=True, quarantine_enabled=False)
    with capture_fonttools_warnings() as warnings:
        result = fixer.fix_font(path, validate_only=validate_only)
    data = result.to_dict()
    return data, drop_repaired_date_warnings(warnings, data)


def test_sound_dates_are_left_alone(tmp_path):
    path = _write(tmp_path / "a.ttf", MAC_2015, MAC_2015)
    data, _ = _fix(path)
    assert not data["was_modified"]
    assert _stored(path) == (MAC_2015, MAC_2015)


def test_a_unix_time_keeps_its_date_and_the_warning_goes(tmp_path):
    path = _write(tmp_path / "a.ttf", UNIX_2018, MAC_2015)
    data, warnings = _fix(path)
    assert data["was_modified"]
    assert _stored(path) == (UNIX_2018 + MAC_EPOCH_OFFSET, MAC_2015)
    change = data["changes"][HANDLER_DATES.full_name]["created"]
    assert change["old"] == f"{UNIX_2018} (a Unix time)"
    assert change["new"] == "2018-05-01 00:00 UTC"
    assert warnings == []
    # A second run changes nothing.
    assert not _fix(path)[0]["was_modified"]


def test_a_value_that_is_not_a_date_borrows_modified(tmp_path):
    path = _write(tmp_path / "a.ttf", 0, MAC_2015)
    data, _ = _fix(path)
    assert _stored(path) == (MAC_2015, MAC_2015)
    assert data["changes"][HANDLER_DATES.full_name]["created"]["new"].endswith("(copied from modified)")


def test_when_neither_is_a_date_both_get_the_time_of_this_run(tmp_path):
    path = _write(tmp_path / "a.ttf", 0, 12)
    before = int(time.time()) + MAC_EPOCH_OFFSET
    _fix(path)
    created, modified = _stored(path)
    assert created == modified and before <= modified <= int(time.time()) + MAC_EPOCH_OFFSET


def test_junk_in_the_top_bytes_is_dropped(tmp_path):
    path = _write(tmp_path / "a.ttf", (0x1234 << 32) | MAC_2015, MAC_2015)
    _fix(path)
    assert _stored(path) == (MAC_2015, MAC_2015)


def test_validate_only_shows_the_change_without_writing_and_keeps_the_warning(tmp_path):
    path = _write(tmp_path / "a.ttf", UNIX_2018, MAC_2015)
    data, warnings = _fix(path, validate_only=True)
    assert not data["was_modified"] and data["would_modify"]
    assert data["changes"][HANDLER_DATES.full_name]["created"]["new"] == "2018-05-01 00:00 UTC"
    assert not data["validations"][HANDLER_DATES.full_name]["created_valid"]["valid"]
    assert _stored(path) == (UNIX_2018, MAC_2015)
    assert any(w.startswith("'created' timestamp seems very low") for w in warnings)


def test_a_font_built_in_memory_is_skipped():
    font = TTFont()
    handler = DatesHandler(font)
    handler.validate()
    assert handler.fix() is False

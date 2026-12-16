"""Fixes from the 2026-12-16 audit: quarantine, -o output, monospace flags, and the exit code."""

import subprocess
import sys
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).parent))
from test_oblique_flags import ROOT, _font  # noqa: E402

from support.family_slant_review import successful_font_paths  # noqa: E402
from support.font_fixer import FontFixer  # noqa: E402
from support.handlers.os2_handler import OS2TableHandler  # noqa: E402


def _run(*args: str) -> subprocess.CompletedProcess:
    code = "import sys; sys.path.insert(0, %r); from FontFixer.main import main; sys.argv=['fontfixer', %s]; main()" % (
        str(ROOT.parent), ", ".join(repr(str(a)) for a in args))
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


def _damaged(folder: Path) -> Path:
    good = _font(folder / "Probe-Regular.ttf", "Regular")
    broken = folder / "Broken-Regular.ttf"
    broken.write_bytes(good.read_bytes()[:300])
    good.unlink()
    return broken


def test_a_quarantined_font_is_reported_as_failed(tmp_path):
    broken = _damaged(tmp_path)
    result = FontFixer(quiet=True).fix_font(broken, None, False, tmp_path / "_quarantine", tmp_path)
    assert result.quarantined and not result.success


def test_a_preview_or_an_output_folder_never_moves_a_damaged_font(tmp_path):
    broken = _damaged(tmp_path)
    for extra in (["--validate-only"], ["-o", str(tmp_path / "out")]):
        result = _run(*extra, tmp_path)
        assert result.returncode == 1, result.stdout[-600:]
        assert broken.is_file()
        assert not (tmp_path / "_quarantine").exists()


def test_a_damaged_font_fixed_in_place_is_quarantined_and_fails_the_run(tmp_path):
    broken = _damaged(tmp_path)
    result = _run(tmp_path)
    assert result.returncode == 1
    assert not broken.exists() and (tmp_path / "_quarantine" / broken.name).is_file()


def test_after_an_output_run_the_family_review_sees_only_the_copies():
    results = [
        {"success": True, "file": "fonts/A.ttf", "output_path": "out/A.ttf"},
        {"success": True, "file": "fonts/B.ttf"},  # nothing to fix, no copy
    ]
    assert successful_font_paths(results, outputs_only=True) == [Path("out/A.ttf")]
    assert successful_font_paths(results) == [Path("out/A.ttf"), Path("fonts/B.ttf")]


def test_an_output_folder_keeps_subfolders_and_a_rerun_replaces_its_copy(tmp_path):
    src = tmp_path / "fonts"
    for sub in ("a", "b"):
        (src / sub).mkdir(parents=True)
        _font(src / sub / "Probe-Italic.ttf", "Italic")  # flags need fixing, so a copy is written
    out = tmp_path / "out"
    for _ in range(2):
        assert _run("-r", "-o", out, src).returncode == 0
    written = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.ttf"))
    assert written == ["a/Probe-Italic.ttf", "b/Probe-Italic.ttf"]


def _mono(notdef_width: int) -> TTFont:
    fb = FontBuilder(1000, isTTF=True)
    order = [".notdef", "space", "H", "I"]
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({0x20: "space", 0x48: "H", 0x49: "I"})
    pen = TTGlyphPen(None)
    for pt in ((50, 0), (50, 700), (450, 700), (450, 0)):
        (pen.moveTo if pt == (50, 0) else pen.lineTo)(pt)
    pen.closePath()
    fb.setupGlyf({g: (TTGlyphPen(None).glyph() if g == "space" else pen.glyph()) for g in order})
    fb.setupHorizontalMetrics({g: (notdef_width if g == ".notdef" else 600, 50) for g in order})
    fb.setupHorizontalHeader(ascent=900, descent=-250)
    fb.setupNameTable({"familyName": "Doodad Mono", "styleName": "Regular"})
    fb.setupOS2(version=4)
    fb.setupPost(isFixedPitch=1)
    fb.font["OS/2"].panose.bFamilyType = 2
    fb.font["OS/2"].panose.bProportion = 9
    return fb.font


def test_one_glyph_of_another_width_does_not_clear_the_monospace_flags():
    font = _mono(notdef_width=500)
    handler = OS2TableHandler(font)
    handler.validate()
    handler.fix()
    assert font["post"].isFixedPitch == 1
    assert font["OS/2"].panose.bProportion == 9


def test_a_monospaced_font_still_gets_its_flags_set():
    font = _mono(notdef_width=600)
    font["post"].isFixedPitch = 0
    handler = OS2TableHandler(font)
    handler.validate()
    handler.fix()
    assert font["post"].isFixedPitch == 1

"""--validate-only runs the fixes on the font in memory and reports them as a preview; nothing is saved."""

from main import _FixReporter, _file_report


def _result(**extra):
    return {"file": "a.ttf", "success": True, "was_modified": False, "changes": {}, "handlers_unchanged": [], **extra}


def test_a_font_that_would_change_counts_as_would_update():
    report = _file_report(_result(would_modify=True, changes={"head (dates)": {"created": {"old": "0 (not a date)", "new": "x", "changed": True}}}))
    assert report.outcome == "updated" and report.changes
    assert not any(line.kind == "saved" for line in report.lines)


def test_a_font_with_nothing_to_fix_stays_unchanged():
    assert _file_report(_result(handlers_unchanged=["head (dates)"])).outcome == "unchanged"


def test_the_preview_sentence_says_would_update(capsys):
    reporter = _FixReporter()
    reporter.preview = True
    reporter.counts.update(updated=2, unchanged=1)
    reporter.summary()
    out = capsys.readouterr().out
    assert "Preview" in out and "Would update 2, unchanged 1, no problems." in out

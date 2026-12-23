"""
Glyph handler.

This handler fixes glyph-level issues including .notdef structure
and nbsp (U+00A0) presence and metrics.
"""

from typing import Dict, Any, Tuple, Any as AnyType

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

try:
    from fontTools.ttLib import TTFont
except ImportError:
    TTFont = None  # Type hint fallback

from .base_handler import TableHandler
from ..data_models import HANDLER_GLYPH


class GlyphHandler(TableHandler):
    """
    Handles glyph-level fixes.

    Responsibilities:
    - .notdef glyph presence and structure
    - nbsp (U+00A0) presence and metrics
    - advance widths and heights stored as unsigned overflow (a negative value read back as 63100)
    """

    def get_table_name(self) -> str:
        return HANDLER_GLYPH.full_name

    def validate(self) -> Dict[str, Dict[str, Any]]:
        """Validate glyph issues."""
        self.validate_condition(
            "notdef_valid", lambda: self._validate_notdef_helper(), ".notdef validation"
        )
        self.validate_condition(
            "nbsp_present", lambda: self._validate_nbsp_helper(), "nbsp validation"
        )
        self.validate_condition(
            "advances_valid", lambda: self._validate_advances_helper(), "advance validation"
        )
        return self.validations

    # An advance is stored as an unsigned 16-bit number, so a negative value comes back as 65536 minus it. Anything
    # above 32767 is that overflow: a real advance that wide is never intended.
    _ADVANCE_OVERFLOW = 32767

    def _overflowed_advances(self) -> Dict[str, Dict[str, int]]:
        """{'hmtx': {glyph: advance}, 'vmtx': {...}} for the advances above the overflow limit."""
        found: Dict[str, Dict[str, int]] = {}
        for tag in ("hmtx", "vmtx"):
            if tag in self.font:
                bad = {g: adv for g, (adv, _side) in self.font[tag].metrics.items() if adv > self._ADVANCE_OVERFLOW}
                if bad:
                    found[tag] = bad
        return found

    def _validate_advances_helper(self) -> Tuple[bool, str]:
        found = self._overflowed_advances()
        count = sum(len(v) for v in found.values())
        return (
            count == 0,
            f"Status: {count} overflowed advance(s), Compliant: {count == 0}",
        )

    def _validate_notdef_helper(self) -> Tuple[bool, str]:
        """Helper: check if .notdef is valid."""
        is_empty = False

        if "glyf" in self.font:
            glyf = self.font["glyf"]
            if ".notdef" in glyf:
                notdef = glyf[".notdef"]
                is_empty = notdef.numberOfContours == 0
        elif "CFF " in self.font:
            try:
                cff = self.font["CFF "].cff
                top_dict = cff.topDictIndex[0]
                char_strings = top_dict.CharStrings
                if ".notdef" in char_strings:
                    pen = BoundsPen(None)
                    char_strings[".notdef"].draw(pen)
                    is_empty = pen.bounds is None
            except Exception:
                pass

        is_valid = not is_empty
        return (
            is_valid,
            f"Status: .notdef glyph {'empty' if is_empty else 'valid'}, Compliant: {is_valid}",
        )

    def _validate_nbsp_helper(self) -> Tuple[bool, str]:
        """Helper: check if nbsp exists and has correct width."""
        if "cmap" not in self.font:
            return (True, "No cmap table")

        cmap = self.font.getBestCmap()
        if cmap is None:
            return (True, "No cmap")

        nbsp_present = 0x00A0 in cmap
        if not nbsp_present:
            return (
                False,
                "Status: nbsp (U+00A0) missing, Compliant: False",
            )

        # Also validate width if both space and nbsp exist
        if "hmtx" in self.font and 0x0020 in cmap:
            hmtx = self.font["hmtx"]
            space_glyph = cmap[0x0020]
            nbsp_glyph = cmap[0x00A0]
            space_width = hmtx[space_glyph][0]
            nbsp_width = hmtx[nbsp_glyph][0]
            width_correct = space_width == nbsp_width

            # Track width validation separately
            self._track_validation(
                "nbsp_width_correct",
                width_correct,
                f"Current: {nbsp_width}, Expected: {space_width}"
                if not width_correct
                else f"Current: {nbsp_width}, Expected: {space_width} (matches)",
            )
        else:
            self._track_validation("nbsp_width_correct", True, "Cannot validate width")

        return (
            True,
            "Status: nbsp (U+00A0) present, Compliant: True",
        )

    def fix(self) -> bool:
        """Fix glyph issues."""
        any_changed = False

        # first, so a space that overflowed is repaired before nbsp is matched to it
        if not self.validations.get("advances_valid", {}).get("valid", True):
            any_changed |= self._fix_advances()

        if not self.validations.get("notdef_valid", {}).get("valid", True):
            any_changed |= self._fix_notdef()

        if not self.validations.get("nbsp_present", {}).get("valid", True):
            any_changed |= self._fix_nbsp_missing()

        if not self.validations.get("nbsp_width_correct", {}).get("valid", True):
            any_changed |= self._fix_nbsp_width()

        return any_changed

    def _fix_advances(self) -> bool:
        """Give each overflowed advance the font's own typical value: the most common height for vmtx, for hmtx the
        space width on a space glyph (nbsp and space mirror each other) and the median width on any other glyph."""
        changed = False
        for tag, bad in self._overflowed_advances().items():
            metrics = self.font[tag].metrics
            valid = sorted(adv for adv, _ in metrics.values() if 0 < adv <= self._ADVANCE_OVERFLOW)
            if not valid:
                continue
            if tag == "vmtx":
                typical = max(set(valid), key=valid.count)
            else:
                typical = valid[len(valid) // 2]
            cmap = self.font.getBestCmap() or {}
            space_names = {cmap.get(0x20), cmap.get(0xA0)} - {None}
            sibling = [metrics[g][0] for g in space_names if g in metrics and g not in bad]
            label = "width" if tag == "hmtx" else "height"
            for glyph, old in bad.items():
                new = sibling[0] if (tag == "hmtx" and glyph in space_names and sibling) else typical
                metrics[glyph] = (new, metrics[glyph][1])
                self.track_changes().add(f"{glyph}_advance_{label}", old, new).commit()
                changed = True
        return changed

    def _fix_notdef(self) -> bool:
        """Draw an empty .notdef as a box, at the width the font already gives it."""
        if "gvar" in self.font:
            return False  # its variation data belongs to the empty glyph

        upm = self.font["head"].unitsPerEm
        metrics = self.font["hmtx"].metrics
        old_width = metrics.get(".notdef", (0, 0))[0]
        width = old_width or upm // 2
        thickness = max(1, round(min(upm * 0.05, width / 8)))  # a narrow glyph gets thinner strokes
        glyph_set = self.font.getGlyphSet()

        if "glyf" in self.font:
            pen = TTGlyphPen(glyph_set)
            self._draw_notdef_outline(pen, width, int(upm * 0.75), thickness)
            self.font["glyf"][".notdef"] = pen.glyph()
        else:
            char_strings = self.font["CFF "].cff.topDictIndex[0].CharStrings
            old = char_strings[".notdef"]
            private = old.private
            # CFF stores a width as the difference from nominalWidthX, and none at all for the default width
            stored = None if width == private.defaultWidthX else width - private.nominalWidthX
            pen = T2CharStringPen(stored, glyph_set)
            self._draw_notdef_outline(pen, width, int(upm * 0.75), thickness)
            char_strings[".notdef"] = pen.getCharString(private=private, globalSubrs=old.globalSubrs)

        metrics[".notdef"] = (width, thickness)
        self.track_changes().add(".notdef_empty", True, False).add_if_changed(
            ".notdef_width", old_width, width
        ).add_info(".notdef_contours", 2).commit()
        return True

    def _draw_notdef_outline(
        self, pen: AnyType, width: int, height: int, thickness: int
    ) -> None:
        """Draw standard .notdef outline (two rectangles)."""
        # Outer rectangle
        pen.moveTo((thickness, thickness))
        pen.lineTo((thickness, height - thickness))
        pen.lineTo((width - thickness, height - thickness))
        pen.lineTo((width - thickness, thickness))
        pen.closePath()

        # Inner rectangle
        pen.moveTo((thickness * 2, thickness * 2))
        pen.lineTo((width - thickness * 2, thickness * 2))
        pen.lineTo((width - thickness * 2, height - thickness * 2))
        pen.lineTo((thickness * 2, height - thickness * 2))
        pen.closePath()

    def _fix_nbsp_missing(self) -> bool:
        """Add nbsp if missing."""
        if "cmap" not in self.font:
            return False

        cmap = self.font.getBestCmap()
        if cmap is None or 0x00A0 in cmap:
            return False

        # Add nbsp by copying space (U+0020) if it exists
        if 0x0020 in cmap:
            space_glyph = cmap[0x0020]
            # Add mapping to cmap tables
            for table in self.font["cmap"].tables:
                if 0x0020 in table.cmap:
                    table.cmap[0x00A0] = space_glyph

            self._track_change("nbsp_exists", False, True, True)
            self._track_change("nbsp_glyph", None, space_glyph, True)
            return True

        return False

    def _fix_nbsp_width(self) -> bool:
        """Fix nbsp width to match space."""
        if "cmap" not in self.font or "hmtx" not in self.font:
            return False

        cmap = self.font.getBestCmap()
        if not cmap or 0x0020 not in cmap or 0x00A0 not in cmap:
            return False

        hmtx = self.font["hmtx"]
        space_glyph = cmap[0x0020]
        nbsp_glyph = cmap[0x00A0]

        space_width = hmtx[space_glyph][0]
        nbsp_width = hmtx[nbsp_glyph][0]

        if space_width != nbsp_width:
            # Copy space metrics to nbsp
            hmtx[nbsp_glyph] = hmtx[space_glyph]
            self._track_change(
                "space_width", space_width, space_width, False, info_only=True
            )
            self._track_change("nbsp_width", nbsp_width, space_width, True)
            return True

        return False

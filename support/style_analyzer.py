"""
Font style analysis.

This module provides the FontStyleAnalyzer class for determining font style
characteristics including italic angle, bold weight, and oblique vs italic distinction.
"""

from __future__ import annotations

import math
import os
import re
from pathlib import Path
from statistics import median
from typing import Iterable, List, Optional, Sequence

try:
    from fontTools.ttLib import TTFont
    from fontTools.pens.statisticsPen import StatisticsPen
except ImportError:
    TTFont = None  # Type hint fallback
    StatisticsPen = None

from .utilities import glyph_name_for_codepoint

# Uppercase vertical stems via Unicode; cmap resolves uniXXXX / custom names.
# Lowercase is skipped: StatisticsPen often reports the wrong sign on italic lc.
# N is skipped too: its diagonal leans left even in an upright font, and once H and I read under the
# floor it was the only sample left, so upright fonts got a positive angle of several degrees.
_SLANT_CODEPOINTS: Sequence[int] = (
    0x0048,  # H
    0x0049,  # I
)

_SLANT_NAME_FALLBACKS: Sequence[str] = (
    "H",
    "uni0048",
    "I",
    "uni0049",
)

_NAME_IDS_STYLE = (1, 2, 4, 6, 16, 17)

# A confirmed stem angle replaces the area-statistic angle only when it differs from it by this many degrees; below that
# the two agree and a designer's round number (-17.0) is not nudged to a measured -17.4.
CONFIRMED_MOVE = 1.5

# An italic font's stem edges set its negative angle only when they agree among themselves this closely (degrees).
ITALIC_SIGN_SPREAD = 3.0

# A stored right lean stays when tight stem edges are within this many degrees of it (see _stored_angle_the_stems_back).
STORED_BACKED_WITHIN = 1.5

# A font that loses its Italic setting is noted when its letters lean at least this many degrees.
UPRIGHT_NOTE_LEAN = 5.0

# A style name with one of these is an Italic. The short forms count only with their capital, so "Digital" is safe.
_SLOPE_WORD = re.compile(r"(?i:italic|rotalic|tiltalic|retalic|oblique|slant|inclined|reclined|cursive|corsiva|kursiv)"
                         r"|(?:Ital?|It|Obl)(?![a-z])")
_OBLIQUE_WORD = re.compile(r"(?i:oblique)|Obl(?![a-z])")

# What FontCore's comparison of the whole run decided for the font being fixed (a SlopeDecision), or None.
_SLOPE_DECISION = None


def set_slope_decision(decision) -> None:
    global _SLOPE_DECISION
    _SLOPE_DECISION = decision


def _font_path(font) -> Optional[str]:
    path = getattr(getattr(getattr(font, "reader", None), "file", None), "name", None)
    return os.path.abspath(path) if isinstance(path, str) else None


class FontStyleAnalyzer:
    """
    Centralized font style analysis.

    Determines:
    - Italic angle
    - Is italic vs oblique
    - Is bold
    - Is regular
    """

    def __init__(self, font: TTFont):
        self.font = font
        self._slope_free = False
        path = _font_path(font)
        d = _SLOPE_DECISION
        self._decision = d if d is not None and path and os.path.abspath(d.path) == path else None
        # read now: the style handler rewrites the flags before slant_notes() is asked
        self._was_italic = "OS/2" in font and bool(font["OS/2"].fsSelection & 0x201)
        self._italic_angle = None
        self._is_italic = None
        self._is_oblique = None
        self._is_bold = None

    @property
    def italic_angle(self) -> float:
        """Calculate italic angle (cached)."""
        if self._italic_angle is None:
            self._italic_angle = self._calculate_italic_angle()
        return self._italic_angle

    @property
    def is_italic(self) -> bool:
        """Determine if font is italic (cached)."""
        if self._is_italic is None:
            self._analyze_style()
        return self._is_italic

    @property
    def is_oblique(self) -> bool:
        """Determine if font is oblique (cached)."""
        if self._is_oblique is None:
            self._analyze_style()
        return self._is_oblique

    @property
    def is_bold(self) -> bool:
        """Determine if font is bold (cached)."""
        if self._is_bold is None:
            self._analyze_style()
        return self._is_bold

    def _name_texts(self, name_ids) -> List[str]:
        """Name strings for these IDs. Windows English records only when the font has them (as
        fontnameid reads), so a leftover Mac record from an old tool cannot decide the style flags."""
        if "name" not in self.font:
            return []
        records = self.font["name"].names
        windows_only = any(r.platformID == 3 and r.langID == 0x409 for r in records)
        out: List[str] = []
        for record in records:
            if record.nameID not in name_ids:
                continue
            if windows_only and not (record.platformID == 3 and record.langID == 0x409):
                continue
            try:
                out.append(record.toUnicode())
            except Exception:
                continue
        return out

    def _style_name_strings(self) -> List[str]:
        """Lowercased name-table strings used for style words."""
        return [t.lower() for t in self._name_texts(_NAME_IDS_STYLE)]

    def _filename_style(self) -> str:
        """The filename after the last hyphen, "" when there is none."""
        stem = Path(_font_path(self.font) or "").stem
        return stem.rpartition("-")[2] if "-" in stem else ""

    def _style_names(self) -> List[str]:
        """Where a static font says its style: the filename after the last hyphen, and the style name records. ID17 is the
        style name when there is one. ID2 is then only Regular, Italic, Bold or Bold Italic, and an old run may have
        written it from a wrong flag. The full name (ID4) counts without its family name."""
        out = [self._filename_style()]
        typographic = self._name_texts((17,))
        if typographic:
            return out + typographic
        out += self._name_texts((2,))
        for full in self._name_texts((4,)):
            for family in self._name_texts((16,)) or self._name_texts((1,)):
                full = full.replace(family, "")
            out.append(full)
        return out

    def _iter_slant_glyph_names(self) -> Iterable[str]:
        """Yield unique glyph names for slant sampling (cmap first, then names)."""
        seen = set()
        glyph_set = self.font.getGlyphSet()

        for codepoint in _SLANT_CODEPOINTS:
            name = glyph_name_for_codepoint(
                self.font, codepoint, name_fallbacks=()
            )
            if name and name not in seen and name in glyph_set:
                seen.add(name)
                yield name

        for name in _SLANT_NAME_FALLBACKS:
            if name not in seen and name in glyph_set:
                seen.add(name)
                yield name

    def _measure_glyph_angle(self, glyph_name: str) -> Optional[float]:
        """Return italic angle in degrees from one glyph, or None on failure."""
        try:
            glyph_set = self.font.getGlyphSet()
            pen = StatisticsPen(glyph_set)
            glyph_set[glyph_name].draw(pen)
            slant = pen.slant
            if not slant:
                return None
            return -math.degrees(math.atan(slant))
        except Exception:
            return None

    def _calculate_italic_angle(self, min_slant: float = 2.0) -> float:
        """The angle follows the slope flag, the convention validators check (Font Bakery's italic_angle).

        Decided Upright: 0, but a static font keeps a stored right lean that its letters show (a leaning script).
        Decided Italic: the lean the outlines show, negative for a right lean. A font whose slope is a free axis
        (slnt or ital) is 0: the instance a person picks sets the slant, not the default position."""
        if self._decision is not None and self._decision.role == "swap":
            return round(float(self.font["post"].italicAngle), 2) if "post" in self.font else 0.0
        if self._found_by_lean():  # the lean that decided it is its angle
            from FontCore.core_slant_measure import measure_slant

            m = measure_slant(self.font)
            if m.measured is not None:
                stored = float(self.font["post"].italicAngle) if "post" in self.font else 0.0
                return round(stored if abs(stored - m.measured) <= STORED_BACKED_WITHIN else m.measured, 2)
        # The most upright of a family is its upright: angle 0, even with a slight lean.
        if self._decision is not None and self._decision.role == "pair" and not self.is_italic:
            return 0.0
        # An angle on an upright variable font makes VarFontStudio read the whole file as italic.
        kept = None if "fvar" in self.font and not self.is_italic else self._stored_angle_the_stems_back()
        if kept is not None:
            return kept
        if not self.is_italic:
            return 0.0
        angle = self._calculate_italic_angle_unchecked(min_slant)
        confirmed = self._confirmed_stem_angle()
        if confirmed is not None and abs(confirmed - angle) >= CONFIRMED_MOVE:
            angle = confirmed
        if self.is_italic and not self._is_backslant_named():
            angle = self._italic_with_a_right_lean(angle)
        return angle

    def _stored_angle_the_stems_back(self) -> Optional[float]:
        """The angle already in the font, when it is a right lean that tight stem edges agree with.

        This is what makes a second run change nothing: the first run may write the stem lean, and the second must not
        replace it with the area statistic, which reads these letters differently. A designer's round angle (-17.0) that
        the stems back stays too. The stored value only wins when the outlines agree with it; it is never evidence by
        itself, so a wrong stored angle (+2.13 on stems that lean -14) is still replaced."""
        if self._is_backslant_named():
            return None
        try:
            from FontCore.core_slant_measure import UPRIGHT_LIMIT, measure_slant, shape_slant

            stored = float(self.font["post"].italicAngle or 0.0) if "post" in self.font else 0.0
            m = measure_slant(self.font)
            tight = m.measured is not None and m.spread <= ITALIC_SIGN_SPREAD
            lean = m.measured if tight else shape_slant(self.font)  # a script often has no straight stems
        except Exception:
            return None
        if stored >= 0 or lean is None or lean > -UPRIGHT_LIMIT:
            return None
        # A Regular that leans is usually a script, too uneven to measure well: a rough match is enough to leave it alone.
        within = STORED_BACKED_WITHIN if self.is_italic else max(-stored, -lean) / 2
        return round(stored, 2) if abs(stored - lean) <= within else None

    def _italic_with_a_right_lean(self, angle: float) -> float:
        """A font flagged Italic gets a negative angle. The validators compare the sign, so a positive or zero angle on a
        font whose outlines lean right is wrong whatever its size.

        Tight stem edges that lean right set the angle. Edges that lean left are left alone (a true backslant that is
        not named as one is reported, not flipped). With no lean to read, a positive stored angle has its sign fixed and
        a zero stays zero: there is nothing to base a lean on."""
        if angle < 0:
            return angle
        try:
            from FontCore.core_slant_measure import UPRIGHT_LIMIT, measure_slant, shape_slant

            m = measure_slant(self.font)
            shape = shape_slant(self.font)
        except Exception:
            return angle
        if m.measured is not None and m.measured <= -UPRIGHT_LIMIT and m.spread <= ITALIC_SIGN_SPREAD:
            return round(float(m.measured), 2)
        if (m.measured if m.measured is not None else shape or 0.0) >= UPRIGHT_LIMIT:
            return angle
        return -angle if angle > 0 else angle

    def _is_backslant_named(self) -> bool:
        """The names or the filename say the lean is backward on purpose (Backslant, Reverse), so a positive angle is right."""
        texts = list(self._style_name_strings())
        path = _font_path(self.font)
        if path:
            texts.append(Path(path).stem.lower())
        return any(re.search(r"back[\s_-]*slant|\breverse|\bbackward|retalic|reclined", t) for t in texts)

    def slant_notes(self) -> List[str]:
        """Where the slope setting and the letters don't match, one line each, for a person to look at.

        A script that leans and is Regular is normal, so it is only noted when this run took its Italic setting away."""
        d = self._decision
        if d is not None and d.role == "swap":
            return [f"named the wrong way round? {Path(d.partner).name} is its pair, but the one named Italic stands upright and the other "
                    "leans. Its slope settings weren't changed"]
        if self.is_italic:
            if self._outlines_read_upright():
                return ["marked Italic, but its letters are upright"]
            if self.italic_angle > 0 and not self._is_backslant_named() and not self._found_by_lean():
                return ["marked Italic, but its letters lean left"]
            if self.italic_angle == 0:
                return ["marked Italic, but no lean was found, so its angle is 0"]
        elif d is not None and d.role == "lone" and d.partner:
            return [f"leans away from {Path(d.partner).name}, but its stems don't show a clear slant, so it's Regular"]
        elif d is not None and d.role == "lone" and (d.slope == "italic" or "filename" in d.differs):
            return ["named Italic, but there's no upright to compare it with, so it's Regular"]
        elif self._was_italic and not self._slope_free:
            from FontCore.core_slant_measure import measure_slant, shape_slant

            m = measure_slant(self.font)
            lean = m.measured if m.measured is not None and m.spread <= ITALIC_SIGN_SPREAD else shape_slant(self.font)
            if lean is not None and abs(lean) >= UPRIGHT_NOTE_LEAN:
                return [f"was marked Italic, now Regular: its letters lean {abs(lean):g} degrees, but it has no upright to compare it with"]
        return []

    def _found_by_lean(self) -> bool:
        """Italic because its clean stems lean away from its upright's, not because of its name."""
        d = self._decision
        return d is not None and d.role == "pair" and d.slope == "italic" and "filename" in d.differs

    def _confirmed_stem_angle(self) -> Optional[float]:
        """The stem-edge lean when the stem edges agree among themselves and the centre line of a stem agrees with them.

        The area statistic below reads a whole letter, so an off-centre crossbar or an uneven letter moves it: Gadget's
        stems lean 14 degrees and it read 2, F37 Apex read +15.6 on stems that lean -15.6. Where two measures that look at
        the stem differently land together, that is the angle. Where they do not, nothing is overruled."""
        try:
            from FontCore.core_slant_measure import confirmed_slant

            confirmed = confirmed_slant(self.font)
        except Exception:
            return None
        return confirmed

    def _calculate_italic_angle_unchecked(self, min_slant: float = 2.0) -> float:
        """
        Calculate italic angle from multiple stem glyphs.

        - Measure H/I/N/h/n via cmap (with uniXXXX name fallbacks)
        - Use the median of samples with |angle| >= min_slant
        - If none clear the floor but names say italic/oblique, keep a
          non-zero post.italicAngle instead of forcing 0
        """
        # The outlines get the first word when they positively read upright: every long stem edge under half a degree
        # (stricter than FontCore's 1, since this zeroes a stored angle) and the whole letter shapes under 3. One glyph's
        # area statistic is not enough to write an angle: an H with an off-centre crossbar reads 17 degrees on vertical
        # stems, and old versions wrote that. Names can be stale too (an Upright file named Italic kept 11.93 for good).
        # Stair-stepped and pixel italics fail the shape test, so they fall through; so does a font with no straight stems.
        if self._outlines_read_upright():
            return 0.0
        flipped = self._outlines_say_sign_flipped()
        if flipped is not None:
            return flipped

        samples: List[float] = []
        for glyph_name in self._iter_slant_glyph_names():
            angle = self._measure_glyph_angle(glyph_name)
            if angle is not None and abs(angle) >= min_slant:
                samples.append(angle)

        if samples:
            # Prefer the dominant sign so one noisy glyph cannot flip the result.
            neg = [a for a in samples if a < 0]
            pos = [a for a in samples if a > 0]
            if len(neg) > len(pos):
                samples = neg
            elif len(pos) > len(neg):
                samples = pos
            if len(samples) > 1 and max(samples) - min(samples) > 2.0:
                # H and I disagree: their average is an angle neither glyph has. Keep the one the font already
                # agrees with; with no stored angle, H (the first sample) decides.
                stored = 0.0
                if "post" in self.font:
                    try:
                        stored = float(self.font["post"].italicAngle or 0.0)
                    except (TypeError, ValueError):
                        stored = 0.0
                if abs(stored) >= 0.1:
                    return round(min(samples, key=lambda a: abs(a - stored)), 2)
                return round(samples[0], 2)
            return round(float(median(samples)), 2)

        # The per-glyph statistic stayed under its 2 degree floor, but the stem edges may still show a real, shallow lean
        # (Mockup leans 2 to 3.7 degrees): keep that measured angle rather than zeroing it. Only a font the edges measure
        # reliably at 1 degree or more gets here with a value; anything else falls through.
        edge_lean = self._outlines_shallow_lean()
        if edge_lean is not None:
            return edge_lean

        # Measurement failed or stayed under the floor.
        # Do not zero out a named italic/oblique that already carries a post angle.
        if self.is_italic:
            if "post" in self.font:
                try:
                    post_angle = float(self.font["post"].italicAngle or 0.0)
                except (TypeError, ValueError):
                    post_angle = 0.0
                if abs(post_angle) >= 0.1:
                    return round(post_angle, 2)

        return 0.0

    def _outlines_shallow_lean(self) -> Optional[float]:
        """The edge-measured angle when the stems reliably lean 1 degree or more, else None (FontCore.core_slant_measure)."""
        try:
            from FontCore.core_slant_measure import UPRIGHT_LIMIT, check_slant

            check = check_slant(self.font)
        except Exception:
            return None
        if check.verdict == "unmeasurable" or check.measured is None or abs(check.measured) < UPRIGHT_LIMIT:
            return None
        return round(float(check.measured), 2)

    def _outlines_say_sign_flipped(self) -> Optional[float]:
        """The measured angle when the stored one is the same lean with the wrong sign and two measures agree on it.

        FontCore's check says sign-flipped when the stem edges lean the opposite way from post.italicAngle by about the
        same amount. It is written only when the whole letter shapes lean the same way as the edges, by at least half as
        much. Where they disagree (a script whose edges lean but whose letters do not, or a 3 degree lean the other way)
        the stored angle stays and the font is only a flag in check_slant."""
        try:
            from FontCore.core_slant_measure import check_slant, shape_slant

            check = check_slant(self.font)
            if check.verdict != "sign-flipped" or check.measured is None:
                return None
            shape = shape_slant(self.font)
        except Exception:
            return None
        if shape is None or shape * check.measured <= 0 or abs(shape) < 0.5 * abs(check.measured):
            return None
        return round(float(check.measured), 2)

    def _outlines_read_upright(self) -> bool:
        """True only when the stem outlines are measurable and upright (FontCore.core_slant_measure)."""
        try:
            from FontCore.core_slant_measure import check_slant

            check = check_slant(self.font)
        except Exception:
            return False
        if check.measured is None or check.verdict == "unmeasurable" or abs(check.measured) >= 0.5:
            return False
        # Edges that read upright are not the last word when two other measures agree on a shallow lean: a shallow italic's hairline
        # edges disagree by 5 degrees and read 0, while the shape of its letters and the centre line of a stem both say
        # -2.7. A slight italic is still an italic.
        try:
            from FontCore.core_slant_measure import SHALLOW_LEAN, shape_slant, stem_centre_lean

            shape, centre = shape_slant(self.font), stem_centre_lean(self.font)
        except Exception:
            return True
        if shape is not None and centre is not None and shape * centre > 0 and min(abs(shape), abs(centre)) >= SHALLOW_LEAN:
            return False
        return True

    def _analyze_style(self):
        """The comparison of the whole run decides (FontCore.core_slope_resolver). The names and the tables only stand in for
        it when there was none, or when it left the font for a person. Oblique gets ITALIC as well as OBLIQUE, the same
        flags fontnameid writes."""
        names = self._style_names()
        self._is_italic = any(_SLOPE_WORD.search(n) for n in names)
        self._is_oblique = any(_OBLIQUE_WORD.search(n) for n in names)

        # A variable font's slope comes from its tables (fvar, STAT, the italic bits, the names and the instances
        # vote), not from the names alone: an italic variable font named "Regular" keeps its italic flags
        # (FontCore DECISIONS.md, Area 5). A slope word at the end of the filename still makes it Italic.
        # A font with no free axes is static in effect and follows its names.
        if "fvar" in self.font:
            try:
                from FontCore.core_variable_traits import analyze_variable_traits

                path = _font_path(self.font)
                traits = analyze_variable_traits(self.font, Path(path).stem if path else None)
                if traits.is_variable and not traits.no_free_axes:
                    self._slope_free = traits.slope == "free"
                    named = not self._slope_free and bool(_SLOPE_WORD.search(self._filename_style()))
                    self._is_italic = traits.slope == "italic" or named
                    self._is_oblique = bool(traits.slope_word) and traits.slope_word.lower() == "oblique"
            except Exception:
                pass  # keep the name-based answer

        d = self._decision
        if d is not None and d.role == "swap":  # leave its flags as they are
            self._is_italic = self._was_italic
            self._is_oblique = bool(self.font["OS/2"].fsSelection & 0x200) if "OS/2" in self.font else False
        elif d is not None and d.slope in ("upright", "italic") and (d.role == "lone" or not d.review):
            self._is_italic = d.slope == "italic" and d.role != "lone"  # no upright to compare it with: Regular
            self._is_oblique = self._is_italic and self._is_oblique

        # Bold: the word "Bold" in the style, nothing else. usWeightClass is not used (a Semibold is often 700
        # too), matching fontnameid, so running one tool after the other does not flip the flags back.
        # The slope word is taken out first, so the Bold in BoldItalic is a word of its own.
        # ID2 counts too: a Semibold can be linked as the bold of its family.
        self._is_bold = any(re.search(r"\bbold\b", _SLOPE_WORD.sub(" ", n), re.I) for n in names + self._name_texts((2,)))

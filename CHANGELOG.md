# Changelog

All notable changes to FontFixer will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.3.0] - 2026-12-23

FontCore 0.28.0 vendored (see `FontCore/VENDOR.md`).

### Added
- **Width number:** a font that still says normal width gets the right number when its filename has a standard width word, such as Condensed, SemiExtended or UltraCondensed. Menus use this number to sort a family. A font with any other number keeps it, and variable fonts aren't changed.
- The end of a run lists families whose width numbers are out of order, such as a Narrow with the same number as the normal width. They aren't changed.

## [3.2.0] - 2026-12-23

FontCore 0.27.0 vendored (see `FontCore/VENDOR.md`).

### Changed
- A font named Italic with no upright in the run is Italic when its letters lean 3 degrees or more. Before, it became Regular. One that doesn't lean is still Regular, and listed.
- Every Regular gets an italic angle of exactly 0, even a script that leans. macOS reads any other angle as Italic. Before, a leaning Regular kept its angle.
- Bold comes only from the word Bold in the style. An old nameID 2 no longer makes a Semibold or a Black Bold.
- A variable italic without an upright follows its own tables, as it does in fontnameid.

### Added
- The end of a run lists families whose weight numbers are out of order, such as a Bold with the same number as its Regular. They aren't changed.

### Fixed
- Bold is found in filenames such as `CondensedBold`, where the word is joined to another.

## [3.1.0] - 2026-12-22

FontCore 0.26.0 vendored (see `FontCore/VENDOR.md`).

### Changed
- FontFixer compares each font with the upright of its family again, and this decides what is Italic. The name-only rule of 3.0.0 is gone. It made slanted cuts Regular when their names weren't on its list, such as Turbo, Back or Left.
- The upright is now found by the words left over in the name, so there's no list of slope words to keep. It can sit in any folder of the run. Before 3.0.0, only fonts in one folder were compared.
- A font named Italic without an upright of its own weight is compared with the most upright font of its family, static or variable. It's Italic when it clearly leans more than that upright.
- A font named Italic with no upright in the run is Regular, and is listed at the end. Run whole families together.
- The most upright font of a leaning family gets angle 0.

### Added
- The list at the end says why an italic was set to Regular: its family isn't in the run, it leans like the rest of its family so its name may be wrong, its whole family leans, or its letters hardly lean.
- The list at the end shows pairs that may be named the wrong way round: the one named Italic stands upright, and the other leans. Their slope settings aren't changed.
- A slanted cut found by its lean gets the measured lean of its stems as its angle.

## [3.0.0] - 2026-12-22

### Changed
- The style name decides whether a font is Italic, and the lean never does. A slope word makes a font Italic even when its letters stand upright. A leaning script without one is Regular. The list of slope words now includes Slanted, Backslant, Inclined, Reclined, Rotalic, Cursive and short forms such as Ita and Obl.
- nameID 2 no longer counts as proof of Italic when the font has a nameID 17. FontFixer writes nameID 2 itself, so a wrong Italic flag and a wrong name used to keep each other alive.
- A Regular that leans keeps the angle it has when its letters roughly show it. Before, it was set to 0.
- The list at the end of a run shows fonts whose upright or italic setting doesn't match their letters. It no longer says that nothing was changed for them.

### Fixed
- Names written as one word, such as BoldItalic, BOLDITALIC and BoldOblique, set the italic and bold flags. Before, a font with such a name lost both. Bold is also read from the filename.
- An empty `.notdef` in an OTF font is drawn. Before, the step failed without a word and the glyph stayed empty.
- An empty `.notdef` in a TTF font keeps its width when it's drawn. Before, it was set to half an em.
- An Italic whose letters lean left keeps its positive angle when it has no straight stems to measure.
- The README and docs say that turning on `USE_TYPO_METRICS` can change how line spacing looks until Ebrium has run.

### Removed
- The family slant review after a run. In a test on 5,800 fonts, everything it suggested was a mistake the style step had just made, and that step is now fixed.
- The comparison of upright and italic pairs before a run, so a run starts sooner.

## [2.2.0] - 2026-12-16

### Fixed
- A font that can't be read and is moved to `_quarantine` is now reported as failed, and the run exits 1. Before, it was counted as unchanged with "no problems", so the font left your folder without a word.
- `--validate-only` and `-o` no longer move fonts into `_quarantine`. The font is reported as failed and left where it is. Only a run that fixes fonts in place moves them.
- After an `-o` run, the family slant review looks only at the copies in the output folder. Before, a font with nothing to fix had no copy, so applying the review's advice could save over its original.
- The monospace flags (`post.isFixedPitch`, PANOSE proportion) are set when every glyph has one width, and never cleared. One glyph of another width, often `.notdef`, made a monospaced font measure as proportional, and its flags were removed.
- WOFF2 fonts open on a normal install: the fonttools dependency now includes its WOFF support (brotli). Before, every WOFF2 font failed with "No module named brotli".
- `-o` keeps the input's subfolders and replaces its own earlier copies. Before, every file went into one folder, and a second run added `Name~001.ttf` next to the first copy.
- A failed font no longer cancels the family slant review. The run still exits 1, after the review.
- An italic whose upright isn't in the run (a Probe Bold Italic without its Probe Bold, say) no longer flips back and forth between runs. A gentle italic, a sloped roman of four or five degrees, can measure under the 3 degrees a font on its own needs to stay Italic. So the style step made it Upright (italic bits cleared, angle 0), then the family slant review set the italic bits again, on every run. A font on its own now stays Italic when its filename and names say Italic and it leans like the italics its family pairs with uprights in the same folder, not like those uprights. A lone script or pattern named Italic still stays Upright. Tested on 10,837 library fonts: no other decision changed. A second run changes nothing.

## [2.1.0] - 2026-12-06

### Added
- A `dates` step repairs the `head` created and modified dates when a font stores them as a Unix time (seconds from 1970, where OpenType counts from 1904), the cause of fontTools' "'created' timestamp seems very low; regarding as unix timestamp" warning, or with junk above 32 bits ("timestamp out of range"). The stored value is checked, since fontTools has already guessed by the time the font is open. A Unix time that reads as a real date (1984 to now) keeps that date. A value that isn't a date gets a stand-in: modified becomes the time of the run and created copies modified. Once a date is repaired, its fontTools warning is no longer listed for that font. `--validate-only` reports the dates and changes nothing; `--skip-handlers dates` leaves them alone. A second run changes nothing.

### Changed
- `--validate-only` now shows what a real run would change. The fixes run on each font in memory and are never saved, and the changes print under `DRY UPDATED` with a closing "Would update N" sentence. Before, every step reported "Already compliant" in this mode, even for a font it would have fixed.

## [2.0.3] - 2026-11-30

### Changed
- A variable font with a free slope axis (slnt, or an ital range) now gets angle 0. The instance someone picks sets its slant; the default position does not, and an angle there made apps such as VarFontStudio read the whole file as italic. Four fonts with an upright default, whose angles were 6.96, -6.36, 28.9 and 7.95, now get 0. Italic files that carry a slope axis keep their angle. A second run changes nothing.

## [2.0.2] - 2026-11-28

### Fixed
- A second run no longer changes an angle the first run set. The first run replaced a wrong-sign angle on one italic with the stem lean (-16.99); the second saw a negative stored angle, skipped that step and let the old area statistic overwrite it (-11.7). A stored right lean now stays when tight stem edges are within 1.5 degrees of it. It never wins on its own: a stored angle the stems do not back (+2.13 on stems that lean -14) is still replaced. Tested by running the whole sequence twice over a 300-font sample: the second pass changes nothing.

## [2.0.1] - 2026-11-28

### Fixed
- A shallow italic whose stem edges are too noisy to show it is no longer called upright. One italic leans 2.7 degrees, but its hairline strokes make the edge measure disagree by 5 degrees and read 0; the shape of its letters and the centre line of a stem both said -2.69 and were outvoted by a 3 degree gap rule. When both of those lean at least 1.5 degrees the same way, the edges no longer decide, and the angle is written (-2.69). Its Upright partner is 0 as it should be.

## [2.0.0] - 2026-11-28

### Changed
- The italic angle now follows the slope flag, the convention validators check (Font Bakery's `italic_angle` expects 0 on a font that is not italic and compares only the sign for an italic):
  - A font decided Upright gets angle 0, whatever its outlines or stored angle.
  - A font decided Italic gets the right lean its outlines show, as a negative angle. A positive or zero stored angle is replaced when the stem edges agree on a right lean (+8.35 becomes -16.99, +15.63 becomes -15.59), and a positive angle with no lean to read has its sign fixed. A stem lean to the left leaves the angle alone, and a font named Backslant or Reverse keeps a positive angle.
  - A font whose slope is a free `ital` or `slnt` axis is neither, so its angle is still the lean at the default position.
- The one-by-one rules this replaces are gone: the angle overrides in `slope_overrides.txt` (added in 1.10.0, FontCore 0.20.0) and the rule that zeroed Upright fonts with a lean axis (1.9.2). There is no list to keep.

### Added
- A font whose flag and outlines disagree is reported, not guessed at: "decided Upright but its stems lean N degrees at the default", "flagged Italic but its stem outlines read upright", "flagged Italic but the angle is 0: no right lean to base it on". The notes print under the font and again as one list at the end of the run. Nothing is written for these.

## [1.10.0] - 2026-11-28

### Added
- Italic angle overrides. A line `PATTERN angle DEGREES` in `~/.config/fontcore/slope_overrides.txt` (the file that already holds `PATTERN upright|italic`) sets the italic angle for any font whose filename matches, and outranks every measure. It is for fonts only a person can place: a variable font whose lean is a rotation dial, a 3D art font. The angle uses the italicAngle sign (right-leaning is negative). FontCore 0.20.0 reads the file; the slope lines are untouched by angle lines.

## [1.9.3] - 2026-11-28

### Fixed
- 1.9.2 zeroed the italic angle of every Upright font that has a lean axis, including fonts that lean at their default. About 30 fonts were hit: their stems measured 12 to 30 degrees at the default, matching the angle they already had, and the angle was zeroed anyway. The rule now zeroes only when an axis moves the lean AND the default outlines do not lean. A font that leans at its default keeps the lean at the default position (a slant axis whose default sits at its end, at 15 or 34.7 degrees). Run FontFixer again on a folder that 1.9.2 touched to put those angles back.
- The instancer's complaint about a font's own bad `avar` table is no longer printed while the lean axes are measured.

## [1.9.2] - 2026-11-28

### Changed
- On a font decided Upright, the italic angle is written as 0 when a variable axis moves the stem lean (FontCore `lean_axes` sets each axis to each end of its range and measures again, so it works whatever the axis is called). A font whose rotation axis swings the lean from 15 to -15 degrees, and a 3D display font whose height axis flattens a 34.7 degree lean to 0, are upright as shipped and the lean belongs to the axis. An Upright font whose lean is fixed (a backslant script) keeps its measured angle, and an Italic font keeps the angle at its default position.
- This replaces 1.9.1's rule that held back any confirmed lean over 10 degrees on an Upright font. That rule was built on a guess that a 3D display font's edges were an extrusion artifact; the per-glyph view shows they are the letters' real lean, but the lean is set by an axis, which is the reason that now applies.

## [1.9.1] - 2026-11-28

### Fixed
- A confirmed stem lean of more than 10 degrees is no longer written on a font that is decided Upright. An art font (extruded, 3D, randomly tilted letters) can have long edges that all lean the same way, which two measures then "confirm"; it read 34.7 on an Upright file. A lean that big contradicts the Upright label, so the angle is left as it was and check_slant still flags it. Slight leans on Upright fonts (2 degrees) are still written.

## [1.9.0] - 2026-11-28

### Fixed
- A wrong italic angle is corrected when two measures agree it is wrong. The angle was the area statistic of H and I, which an off-centre crossbar or an uneven letter moves: one font's stems leaned 14 degrees and it read 2, another read +15.6 on stems that lean -15.6. FontFixer now asks FontCore for a second reading (the centre line of a stem, read clear of serifs and crossbars). When the stem edges agree among themselves and the centre line lands within 1.5 degrees of them, that angle replaces the area one if it differs by 1.5 degrees or more. Fonts where the two disagree are left as they were. A designer's round angle (-17.0) is not nudged to a measured -17.4.

## [1.8.0] - 2026-11-27

### Added
- Upright and Italic are now decided once for the whole run, before any font is changed. FontFixer groups the fonts by name (slope words taken out), finds each Upright/Italic pair, and compares them: STAT first, then which one's outlines lean more, then the filename, names and flags. The decision sets the italic flag. A font alone in its family stays Upright unless its outlines are shown to be upright, in which case stale italic flags are cleared. FontCore's `core_slope_resolver` makes the decision, so FontFixer, FileRenamer and fontnameid can share it.
- A start-of-run line says how many pairs were matched and how many fonts were left to their own tables. Those are fonts the resolver flags: unmeasurable outlines, conflicting evidence, three or more files with one name, a pair that is two slanted files, and a free slope axis. They follow the names and tables as before. `tools/resolve_slopes.py` in FontCore lists them with the reason.

## [1.7.2] - 2026-11-27

### Fixed
- A font whose outlines are upright but carries a wrong `post.italicAngle` now gets angle 0 and caret slope 0/1. The outlines decide: every long stem edge leans under half a degree and the whole letter shapes lean under 3 (FontCore `core_slant_measure`). This replaces the earlier rule that trusted a single glyph's area statistic, which wrote 17 and 34 degrees on fonts whose H has an off-centre crossbar, and the rule that kept a stored angle because the names said Italic (an Upright file named Italic held 11.93 for good).
- A stored angle with the wrong sign (a right-leaning italic stored as +13) is set to the measured angle when the stem edges and the whole letter shapes agree on the lean. Where they disagree (a script whose edges lean but whose letters barely do, or a lean of about 3 degrees) the stored angle stays.
- A shallow lean the per-glyph statistic misses (under its 2 degree floor) is no longer zeroed when the stem edges measure it reliably at 1 degree or more: the measured angle is kept. This also sets an angle on fonts that declared 0 but whose stems lean (Aloe, Dereza, Mockup).
- Stair-stepped and pixel italics (every long edge vertical, the letters leaning as a whole) and fonts with no straight stems to measure keep their stored angle as before, and the CFF `ItalicAngle` is synced to it.

## [1.7.1] - 2026-11-27

### Changed
- A warning fontTools writes while it reads a font (an unsorted Coverage, a huge advance height) now prints as a `WARNING` line under that font's own block. It used to print where the worker read the font, which with parallel workers was a few files away from the one it was about.

## [1.7.0] - 2026-11-27

### Added
- The glyph pass repairs an advance width or height stored as unsigned overflow: a negative value read back as 63100, which fontTools reports as a "huge advance height". An advance above 32767 is never intended. A height gets the font's most common height, a space width gets the nbsp width (and the reverse), and any other width gets the font's median width. Side bearings are kept. This replaces the stand-alone advance-width script.

## [1.6.1] - 2026-11-27

FontCore 0.11.9 vendored (see `FontCore/VENDOR.md`).

### Fixed
- nameID 2 (Regular / Italic / Bold / Bold Italic) follows the italic flags when FontFixer changes them, in the style pass and in the family slant review. Before, the flags were corrected and ID2 kept the old value until fontnameid ran.
- The family slant review no longer reads the `Upright Italic` marker (the ID17 of a font with a free slope) as an italic name, so free-slope fonts such as `AB_ProbeSans*-Variable` are not told to set italic flags at an angle of 0. The filename now counts as a name cue (`AB_Probe-VariableItalic`).
- A variable font whose `ital` axis never reaches upright is read as Italic, so the style pass sets its italic flags.
- The filename's own slope word (`Probe-VariableOblique`) keeps the Oblique bit; the style pass used to clear it and the review set it again on every run.

## [1.6.0] - 2026-11-26

FontCore 0.11.4 vendored (see `FontCore/VENDOR.md`).

### Fixed
- An italic variable font whose names do not say Italic keeps its italic flags: for a variable font the style flags follow the tables' slope decision (fvar, STAT, the italic bits, the names, the instances), not the names alone. A font with no free axes still follows its names.

## [1.5.1] - 2026-11-25

### Fixed

- Upright fonts no longer get a positive `post.italicAngle` (and caret slope) of several degrees. The slant was sampled on `H`, `I` and `N`; in an upright font `H` and `I` read 0 and fell under the 2 degree floor, leaving the diagonal of `N` as the only sample. `N` is no longer sampled.
- When `H` and `I` disagree by more than 2 degrees, the angle nearest the one already stored wins (with none stored, `H`), instead of the average of the two, which neither glyph has.
- Re-running FontFixer on a font written with the wrong angle resets it to 0.

## [1.5.0] - 2026-11-25

FontCore 0.8.0 vendored (`core_run_report` added).

### Changed

- Every font now prints as one block in the same order, sequential or `-j`: header, what changed, result. The worker no longer prints; the main process prints from the result, so the parallel path no longer captures output.
- The closing line is one sentence: "Updated 2, unchanged 4, no problems."

## [1.4.3] - 2026-11-25

FontCore 0.7.0 vendored (see `FontCore/VENDOR.md`).

### Changed
- File collection follows one set of rules: macOS junk (`._*`, `__MACOSX`) and hidden files and folders are skipped, each real file is listed once (a symlink and its target are one file), and a path that does not exist gets a warning. Binary formats are the default; this tool asks for TTX where it handles it. FontFixer reads binary fonts only (it never opened TTX).

## [1.4.2] - 2026-11-22

### Fixed
- With `-j N` (or `-j 0`) the console output was out of order: each font's `UPDATED` lines were printed straight from the worker processes, so they appeared before the file's header, after it, or mixed with other fonts, and color codes were sometimes cut in half. Each worker now sends its output back with its result, and the parent prints one block per font: the `PARSING File n of N` header, what the handlers changed, then the result and where it was saved. Single-worker runs are unchanged. The blocks appear in the order the fonts finish, not the input order.

### Changed
- Install and update instructions use `uv tool install` / `uv tool upgrade` (pipx is no longer mentioned).

## [1.4.1] - 2026-11-22

### Fixed
- Style flags no longer disagree with `fontnameid`. Found by running both tools in turn on 802 intake fonts: FontFixer set BOLD from `usWeightClass` 700 (so a Semibold or Ultrabold at 700 came back Bold), and read leftover Mac name records (a Mac `Semi Bold` or `Bold Italic` could set BOLD or ITALIC). Now BOLD follows the word Bold in the style (ID2 and ID17; the full name only when neither exists), and BOLD, ITALIC and OBLIQUE are read from the Windows English records unless the font has none. A second FontFixer pass after `fontnameid` changes nothing.

## [1.4.0] - 2026-11-21

FontCore 0.4.0 vendored (see `FontCore/VENDOR.md`).

### Changed
- An Oblique-named face now gets the ITALIC bit and macStyle italic as well as OBLIQUE (OS/2 v4+), the same flags `fontnameid` writes for its ID2 (Italic). Before, FontFixer cleared ITALIC on Oblique faces and the two tools undid each other. Family slant review follows the same rule.
- Flags still follow the label only: a slanted face named Regular keeps Regular flags.

## [1.3.6] - 2026-11-21

### Fixed
- Vendored FontCore is stamped as 0.3.1 (the 0.3.0 copy was labeled 0.2.4 in `FontCore/VENDOR.md`). No change to what the tool does.

## [1.3.5] - 2026-11-21

### Changed
- Vendored FontCore refreshed to v0.3.0 (console wording and counts: "1 file" / "3 files", `Finished`, one `Proceed?`). No change to what the tool does to fonts.

## [1.3.4] - 2026-11-20

### Fixed
- The family-slant review fix path kept no timestamp: it opened fonts with the default and stamped the current time on save.
- Fonts are opened with `recalcTimestamp=False`, so a save keeps the original `head.modified`
  (fontTools otherwise stamps the current time on every save, even with no edits). A regression test fails
  if a `TTFont()` open omits the flag.

## [1.3.3] - 2026-11-20

### Changed
- Vendored FontCore refreshed to v0.2.0 (see `FontCore/VENDOR.md`). A filename
  containing square brackets is no longer read as a console style tag.
- The vendored copy is now produced by FontCore's `tools/vendor_fontcore.py`,
  with the module list declared under `[tool.fontcore-vendor]` in `pyproject.toml`.

## [1.3.2] - 2026-10-05

### Added
- Static docs site under `docs/` for GitHub Pages (handlers, family slant, flags,
  safety). README slimmed to install + quick start with a Docs link;
  `project.urls.Documentation` and `--help` docs URL point at
  https://andrewsipe.github.io/FontFixer/

### Fixed
- **Family slant review:** Prefer nameID 16 (typographic family) over nameID 1 so
  RIBBI-split weights (`Probe Black`, `Probe Book`, …) group as one family instead
  of dozens of “incomplete (only one cut)” skips

### Changed
- **Family slant review:** In roman-only families (no named Italic/Oblique), do not
  SET italic flags from angle spread alone — weight-correlated roman noise was
  producing false recommendations; CLEAR of misplaced flags on the upright side
  is still allowed
- **Docs:** Family slant page plus updated handlers/style split, safety prompt,
  and nav (`docs/family-slant.html`)

## [1.3.1] - 2026-10-05

### Changed
- **Family slant review:** Clearer survey (one line per family) and recommendations
  that state the flag action (SET/CLEAR italic) instead of forward/backward counts
- **Family slant review:** When a family has named Italic/Oblique cuts, unlabeled
  Romans stay on the upright side so mild positive angles don’t invent a slant band
- **Family slant review:** Survey rows use FontCore `OK` / `WARNING` / `SKIPPED`
  status labels with column-aligned family names

## [1.3.0] - 2026-10-05

### Added
- **Family slant review** (interactive post-pass, no new CLI flag): after a normal
  run that includes the style handler, outline families by measured angle, recommend
  italic/oblique *flag* fixes when upright vs slanted clusters disagree with current
  bits, then prompt **Apply all / Review each / Quit**. Skips incomplete or ambiguous
  families (no upright reference, all upright, tiny spread). Angles are not rewritten.

## [1.2.1] - 2026-10-05

### Changed
- **style:** Italic/oblique `fsSelection` / `macStyle` bits follow name labels only;
  measured slant no longer marks a Roman as italic. Angles and caret stay measurement-driven.

## [1.2.0] - 2026-10-05

### Changed
- **style:** Measure italic angle from multiple uppercase stem glyphs via cmap
  (`H`/`I`/`N`, with `uniXXXX` fallbacks); use the median of samples above the 2°
  floor (dominant sign preferred)
- **style:** If measurement fails but names say Italic/Oblique, keep a non-zero
  `post.italicAngle` instead of forcing 0°
- **style:** Italic/oblique name words set flags even when measured slant is weak
- **style:** Sync `CFF` TopDict `ItalicAngle` with the analyzed angle
- **style:** Clear only bold/italic bits in `head.macStyle` (do not zero the field)
- **os2:** Set `USE_TYPO_METRICS` only; leave the WWS bit unchanged
- **os2:** Resolve `sxHeight` / `sCapHeight` via cmap (`x` / `H`) with uni-name fallbacks
- **kern:** Drop legacy `kern` only when GPOS advertises `kern` or `vkrn` (not merely
  when any GPOS table exists)

## [1.1.2] - 2026-09-20

### Changed
- Rich help v2: handlers, examples, exit status, and docs rendered as themed sections
- Move `-h` / `--version` into a trailing `general` group; drop plain-text epilog

## [1.1.1] - 2026-09-20

### Changed
- `--help` shows a Rich "Heads up" panel for overwrite risk (replaces WARNING text)

## [1.1.0] - 2026-09-20

### Removed
- **`name` handler** — naming cleanup belongs in FontNameID; also removes the old
  aggressive drops of nameIDs 13/14/18/19 from this tool’s default pass
- `support/handlers/name_handler.py` and `support/name_table_utils.py`

### Changed
- Positioned as a post-naming / pre-metrics tidy-up (OS/2, style, glyph, kern)
- Tightened handler help blurbs; handlers list aligned with option help columns
- Default handlers: `os2,style,glyph,kern`

## [1.0.2] - 2026-09-20

### Changed
- CLI help rewritten: overwrite warning up front; `-n` vs `--validate-only` contrasted; quarantine path documented
- `--handlers` / `--skip-handlers` mutually exclusive in usage; handler names from one source
- `--version` added; install/deps sections removed from `--help`
- `--skip-handlers` / `--handlers` preserve canonical handler order
- `-o` no longer creates the output directory during `-n` / `--validate-only`
- `name` handler help names license IDs 13/14 explicitly

## [1.0.1] - 2026-09-20

### Added
- Vendored slim `FontCore/` package (console + file collector only) for standalone installs
- GitHub / local `pip install` packaging without FontCore submodule

### Changed
- Console script is **`fontfixer` only** (`FontFixer` is an optional user alias)
- Dropped FontCore symlink / `.gitmodules` dependency

## [1.0.0] - 2024-12-XX

### Added
- Modular refactor from monolithic script (`FontFileTools/Tools_FontFixer.py`)
- Handler-based architecture with 5 specialized handlers:
  - OS2TableHandler: OS/2 table version, embedding permissions, monospace detection
  - StyleConsistencyHandler: Style consistency across post, hhea, OS/2, and head tables
  - GlyphHandler: .notdef structure and nbsp (U+00A0) fixes
  - KernHandler: Legacy kern table cleanup
  - NameTableHandler: Name table cleanup (Windows English only)
- Corruption detection and quarantine system
- Comprehensive documentation (README.md, inline docstrings)
- Version tracking (`__version__ = "1.0.0"`)
- Smoke test for import validation (`test_imports.py`)

### Changed
- Refactored from single-file script to modular structure:
  - 16 modules organized in `support/` directory
  - Clear separation of concerns (handlers, utilities, data models)
  - Improved maintainability and testability
- Original script (`FontFileTools/Tools_FontFixer.py`) marked as deprecated
- Handler execution order explicitly documented and enforced:
  1. OS2TableHandler (upgrades OS/2 to v4)
  2. StyleConsistencyHandler (depends on OS/2 v4)
  3. GlyphHandler (independent)
  4. KernHandler (independent)
  5. NameTableHandler (independent, runs last)

### Architecture
- **16 modules** organized in `support/` directory:
  - `constants.py`: OpenType constants
  - `data_models.py`: FontFixResult, HandlerSpec
  - `decorators.py`: @conditional_fix decorator
  - `utilities.py`: Utility functions
  - `bitfield.py`: Bitfield specifications
  - `name_table_utils.py`: Name table manipulation
  - `style_analyzer.py`: Font style analysis
  - `corruption_detection.py`: Corruption detection and quarantine
  - `font_fixer.py`: FontFixer orchestrator
  - `handlers/`: Handler implementations (5 handlers)
- **FontCore dependency**: Vendored slim subset under `FontCore/` (standalone installs)
- **Single-pass processing**: Opens each font once, applies all fixes, writes once
- **Parallel processing**: Multi-core support via ProcessPoolExecutor

### Performance
- ~10-12x faster than sequential ftcli-fix-loop for equivalent operations
- Memory-efficient: Suitable for directories with 1000+ font files

### Documentation
- README.md with usage examples and handler descriptions
- Comprehensive docstrings in all modules
- Handler execution order explicitly documented
- CHANGELOG.md for tracking changes


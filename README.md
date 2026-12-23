# FontFixer

**Version 3.3.0** · [Docs](https://andrewsipe.github.io/FontFixer/)

Fonts collected from different places often carry small technical mistakes: an italic that isn't marked as italic, an upright font that claims to slant, a missing placeholder glyph, leftover tables from older tools. Apps notice these, and they show up as fonts that won't link into a family, a cursor that leans the wrong way, or odd spacing.

`fontfixer` checks each font and fixes these settings in one pass. It doesn't rename font files.

**Line spacing can look different after a run.** FontFixer turns on `USE_TYPO_METRICS`, the recommended setting that tells apps which of the font's line spacing numbers to use. It doesn't change the numbers themselves. [Ebrium](https://github.com/andrewsipe/Ebrium) does that, so run it afterwards.

## What it fixes

- **Upright or italic.** Compares each font with the upright of its family, then sets the italic flag, the italic angle and the text cursor's slant to match. A font that leans away from its upright is Italic, whatever it's called: Italic, Slanted, Back or Turbo. With no upright in the run, a font is Italic only when it's named Italic and its letters lean. Everything else is Regular, as most scripts are.
- **Bold.** Sets the bold flag when the style name has the word Bold. Semibold and Extrabold don't count.
- **Width number.** Sets it from a standard width word in the filename, such as Condensed or Extended, when the font still says normal width. Menus use it to sort a family.
- **Compatibility settings.** Brings older fonts up to date so apps read them consistently, and marks monospaced fonts as monospaced. It never removes the monospace marking a font already has.
- **Embedding permission.** Sets every font to “installable”, the most open setting. See the note below.
- **Small glyph fixes.** Draws the placeholder glyph when it's empty, at the width the font gives it, and makes the non-breaking space as wide as a normal space.
- **Old kerning.** Removes an outdated kerning table when the font already has modern kerning.
- **Created and modified dates.** Repairs dates saved the wrong way (as a Unix time, the warning fontTools shows as "'created' timestamp seems very low"), keeping the real date when there is one.

**Embedding permission is always changed.** Each font has a setting (`fsType`) where its maker says how it may be embedded in documents, such as preview only or not at all. FontFixer replaces it with “installable” and doesn't keep the old value. This changes only the setting, not your rights: the font's license still decides what you may do. Check the license before you share a font or a document with the font inside. To keep the setting, run with `--skip-handlers os2`, which also leaves out the other fixes in that step.

**Run whole families together.** The comparison only sees the fonts in the run. An italic that is run without its upright is judged by its name and its lean alone, which is less certain. Subfolders don't matter: a family can be spread over many of them.

The list at the end of a run shows the fonts worth a look. Two of them may be named the wrong way round, an italic may have upright letters, or a font named Italic may not be one. It also lists families whose weight numbers are out of order, such as a Bold with the same number as its Regular, and families whose width numbers are. FontFixer doesn't change the numbers it lists.

## Install

You need [uv](https://docs.astral.sh/uv/), a small tool that installs Python command-line apps:

```bash
uv tool install "git+https://github.com/andrewsipe/FontFixer.git"
```

To update later, run `uv tool upgrade fontfixer`.

## Try it safely

FontFixer saves its fixes over your original fonts, with no backup. Start with one of these:

```bash
fontfixer --validate-only -v fonts/     # report what it would fix; changes nothing
fontfixer -o fixed/ fonts/              # write fixed copies to another folder
```

When you're happy, run it on the fonts themselves:

```bash
fontfixer -r -j 0 fonts/               # include subfolders, use every CPU core
```

Running it twice is safe: the second run should change nothing. When it fixes fonts in place, fonts it can't open are moved to a `_quarantine` folder unless you add `--no-quarantine`. With `--validate-only` or `-o`, they're reported and left where they are.

## Part of a set of font tools

FontFixer is one of a few small tools for collecting and cleaning up fonts. Each does one job, and they're meant to run in this order:

| Tool | What it does |
|---|---|
| [FontCatalyst](https://github.com/andrewsipe/FontCatalyst) | Turns web fonts (WOFF, WOFF2) back into fonts you can install |
| [Filename_Tools](https://github.com/andrewsipe/Filename_Tools) | Tidies filenames into one pattern |
| [FileRenamer](https://github.com/andrewsipe/FileRenamer) | Renames font files from the names inside them, and sets aside duplicates |
| [FontNameID](https://github.com/andrewsipe/FontNameID) | Fixes the names inside the fonts |
| **FontFixer** | Fixes italic, bold and other technical settings |
| [Ebrium](https://github.com/andrewsipe/Ebrium) | Evens out line spacing across a family |

The [run order](https://andrewsipe.github.io/FontCore/run-order.html) page explains why. For variable fonts, [VarFontStudio](https://github.com/andrewsipe/VarFontStudio) is a Mac app for the step after these: planning instances and their names.

## Reference

### The five steps

FontFixer works in five steps, always in this order. `--handlers` runs only some of them, and `--skip-handlers` leaves some out.

| Step | What it does |
|---|---|
| `os2` | Updates the OS/2 table to version 4, sets the embedding permission to installable, whatever it was before, sets the width number, detects monospace, and turns on `USE_TYPO_METRICS` |
| `style` | Decides Upright or Italic by comparing each font with the upright of its family, then sets the italic and bold flags, the italic angle, the caret slope, CFF `ItalicAngle` and the short style name (nameID 2) to match. Bold comes from the style name. A variable font with a free slant or italic axis gets angle 0 |
| `glyph` | Draws `.notdef` if it's empty (not in variable fonts), and gives the no-break space (U+00A0) the width of a space |
| `kern` | Removes the legacy `kern` table when the GPOS table already has kerning |
| `dates` | Repairs the `head` created and modified dates when they're stored as a Unix time or out of range. A Unix time that reads as a real date (1984 to now) keeps that date. A value that isn't a date gets a stand-in: modified becomes the time of the run, created copies modified |

The [docs site](https://andrewsipe.github.io/FontFixer/) has every step, every option, and the rules in full. `fontfixer --help` lists the options too.

## Development

From a clone: `uv tool install --editable .`. The command is `fontfixer` in lowercase; on macOS, add `alias FontFixer=fontfixer` if you want the capital letters. Changes are listed in the [changelog](CHANGELOG.md).

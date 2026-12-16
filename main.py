#!/usr/bin/env python3
"""
Font Fixer - Modular font validation and correction tool.

A high-performance font validation and correction tool that applies comprehensive
OpenType font fixes in a single pass. Designed to replace sequential ftcli command
workflows with efficient batch processing.
"""

import sys
import argparse
import contextlib
import io
import multiprocessing as mp
import os
import traceback
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple, Dict

from concurrent.futures import ProcessPoolExecutor, as_completed

# Constants
DEFAULT_VERSION = "1.3.1"
TOP_FIXES_TO_DISPLAY = 5
EXIT_SUCCESS = 0
EXIT_FAILURE = 1
EXIT_NO_FONTS_FOUND = 1

try:
    import fontTools.ttLib  # noqa: F401
except ImportError:
    print("Error: fonttools library not found.")
    print("Install with: pip install fonttools")
    sys.exit(EXIT_FAILURE)

# ruff: noqa: E402
# Checkout fallback: ensure project root is on path when running `python main.py`
_project_root = Path(__file__).resolve().parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

try:
    import FontCore.core_console_styles as cs
    from FontCore.core_file_collector import collect_font_files
except ImportError:
    print("Error: FontCore not found.")
    print("Install FontFixer with: pip install .")
    print("Or run from a checkout that includes the vendored FontCore/ package.")
    sys.exit(EXIT_FAILURE)

try:
    from rich.markup import escape
except ImportError:
    # Fallback if Rich is not available
    def escape(text: str) -> str:
        return text


# Get the themed console singleton
console = cs.get_console()

# Import FontFixer modules (relative for installed package)
from FontFixer.support.font_fixer import FontFixer
from FontFixer.support.utilities import capture_fonttools_warnings, drop_repaired_date_warnings
from FontCore.core_run_report import FileReport, Line, RunReporter
from FontFixer.support.data_models import (
    HandlerSpec,
    ALL_HANDLERS,
    _get_handler_spec_by_full_name,
)
from FontFixer.support.style_analyzer import set_slope_decisions
from FontFixer.support.family_slant_review import (
    run_family_slant_review,
    style_handler_enabled,
    successful_font_paths,
)


@lru_cache(maxsize=None)
def _handler_short_name(full_name: str) -> str:
    """Return short name for a handler full_name; cache for repeated lookups."""
    spec = _get_handler_spec_by_full_name(full_name)
    return spec.short_name if spec else full_name


def get_version() -> str:
    """Return package version; use DEFAULT_VERSION if not installed as package."""
    try:
        from FontFixer import __version__
        return __version__
    except ImportError:
        return DEFAULT_VERSION


fontfixer_version = get_version()


# ============================================================================
# PROCESSING STATISTICS (single-pass aggregation)
# ============================================================================


@dataclass
class ProcessingStats:
    """Aggregated statistics from a processing run (computed in one pass)."""

    updated: int = 0
    unchanged: int = 0
    failed: int = 0
    quarantined: int = 0
    common_fixes: dict[str, int] = field(default_factory=dict)
    handler_changed_counts: dict[str, int] = field(default_factory=dict)
    handler_unchanged_counts: dict[str, int] = field(default_factory=dict)


def _calculate_statistics(results: list[Dict]) -> ProcessingStats:
    """Compute all summary statistics in a single pass over results."""
    stats = ProcessingStats()
    for r in results:
        if not r.get("success", False):
            stats.failed += 1
            if r.get("quarantined", False):
                stats.quarantined += 1
            continue
        if r.get("was_modified", False) or r.get("would_modify", False):
            stats.updated += 1
            for handler, changes in r.get("changes", {}).items():
                for prop, change in changes.items():
                    if change.get("changed"):
                        key = f"{_handler_short_name(handler)}.{prop}"
                        stats.common_fixes[key] = stats.common_fixes.get(key, 0) + 1
        else:
            stats.unchanged += 1
        for handler in r.get("handlers_changed", []):
            name = _handler_short_name(handler)
            stats.handler_changed_counts[name] = (
                stats.handler_changed_counts.get(name, 0) + 1
            )
        for handler in r.get("handlers_unchanged", []):
            name = _handler_short_name(handler)
            stats.handler_unchanged_counts[name] = (
                stats.handler_unchanged_counts.get(name, 0) + 1
            )
    return stats


# ============================================================================
# PROCESSING CONFIGURATION
# ============================================================================


@dataclass
class ProcessingConfig:
    """Configuration for font processing run."""

    input_path: Path
    output_dir: Optional[Path]
    recursive: bool
    num_workers: int
    verbose: bool
    dry_run: bool
    validate_only: bool
    enabled_handlers: Optional[list[str]]
    quarantine_enabled: bool
    quarantine_dir: Optional[Path]
    input_root: Path
    slope_decisions: dict = field(default_factory=dict)  # path -> "italic" | "upright", from the slope resolver

    @classmethod
    def from_args(cls, args: argparse.Namespace) -> "ProcessingConfig":
        """Create config from parsed arguments."""
        input_root = (
            args.input_path if args.input_path.is_dir() else args.input_path.parent
        ).resolve()  # font paths come back absolute; a relative root would never match them
        # Moving a font is a change: only a run that edits the originals in place quarantines
        quarantine_enabled = not args.no_quarantine and not args.validate_only and not args.output_dir
        quarantine_dir = input_root / "_quarantine" if quarantine_enabled else None
        num_workers = mp.cpu_count() if args.jobs == 0 else args.jobs

        enabled_handlers = _parse_handler_selection(args)

        return cls(
            input_path=args.input_path,
            output_dir=args.output_dir,
            recursive=args.recursive,
            num_workers=num_workers,
            verbose=args.verbose,
            dry_run=args.dry_run,
            validate_only=args.validate_only,
            enabled_handlers=enabled_handlers,
            quarantine_enabled=quarantine_enabled,
            quarantine_dir=quarantine_dir,
            input_root=input_root,
        )

    def __post_init__(self):
        """Validate configuration after initialization."""
        # Do not create -o DIR during dry-run or validate-only (no writes).
        if self.output_dir and not self.dry_run and not self.validate_only:
            self.output_dir.mkdir(parents=True, exist_ok=True)


# ============================================================================
# ARGUMENT PARSING
# ============================================================================

# One-line blurbs for --help (aligned with HandlerSpec descriptions).
HANDLER_BLURBS = {
    "os2": "upgrade OS/2 to v4; installable embedding; monospace; USE_TYPO_METRICS",
    "style": "sync italic/bold angles and flags across post, hhea, OS/2, head, CFF (after os2)",
    "glyph": "ensure .notdef is drawn; ensure nbsp (U+00A0) matches space width; repair advances stored as overflow",
    "kern": "remove legacy kern table when GPOS kern/vkrn is present",
    "dates": "repair created and modified dates stored as Unix time or out of range (head)",
}

DESCRIPTION = "Tidy OpenType fonts in a single pass (OS/2, style flags, glyphs, kern, dates)."

EXAMPLES = [
    ("fontfixer --validate-only -v fonts/", "show what would be fixed; save nothing"),
    ("fontfixer -o tidy/ fonts/", "write tidied copies to tidy/"),
    ("fontfixer -r -j 0 fonts/", "tidy a whole tree in place, all CPU cores"),
    ("fontfixer --handlers os2,style fonts/", "only OS/2 and style tidy-ups"),
    ("fontfixer --skip-handlers kern fonts/", "everything except legacy kern removal"),
]


def build_parser(version: str, handlers: dict[str, str]) -> argparse.ArgumentParser:
    """Build the CLI argument parser (help text is the primary UX surface)."""
    from FontFixer.support.rich_help import (
        RichHelp,
        docs_section,
        examples_section,
        exit_status_section,
        handlers_section,
    )

    p = argparse.ArgumentParser(
        prog="fontfixer",
        description=DESCRIPTION,
        add_help=False,
    )

    # Groups print in creation order. "general" last moves -h/--version to the bottom.
    g_in = p.add_argument_group("input")
    g_out = p.add_argument_group("output and safety")
    g_sel = p.add_argument_group("fix selection (choose one)")
    g_run = p.add_argument_group("performance and logging")
    g_gen = p.add_argument_group("general")

    # Usage-line order follows add order: register -h/--version first.
    g_gen.add_argument(
        "-h",
        "--help",
        action=RichHelp,
        console=console,
        help="show this help message and exit",
        footer=[
            handlers_section(handlers, note="run in this order"),
            examples_section(EXAMPLES),
            exit_status_section(
                {"0": "all fonts OK", "1": "any failure, or no fonts found"}
            ),
            docs_section("https://andrewsipe.github.io/FontFixer/"),
        ],
    )
    g_gen.add_argument("--version", action="version", version=f"%(prog)s {version}")

    g_in.add_argument("input_path", type=Path, help="font file or directory of fonts")
    g_in.add_argument(
        "-r", "--recursive", action="store_true", help="also search subdirectories"
    )

    g_out.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        metavar="DIR",
        help="write fixed fonts to DIR, in the same subfolders, instead of "
        "overwriting the originals (created if missing; a rerun replaces its own copies)",
    )
    g_out.add_argument(
        "--validate-only",
        action="store_true",
        help="open each font and show what would be fixed, but save nothing",
    )
    g_out.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="only list the files and handlers that would be used, then exit "
        "(fonts are not opened; use --validate-only to inspect them)",
    )
    g_out.add_argument(
        "--no-quarantine",
        action="store_true",
        help="leave corrupted fonts in place; by default they are moved to "
        "<input>/_quarantine/ (never with -o or --validate-only)",
    )

    sel = g_sel.add_mutually_exclusive_group()
    sel.add_argument(
        "--handlers",
        metavar="LIST",
        help=f"run only these handlers, comma-separated ({','.join(handlers)})",
    )
    sel.add_argument(
        "--skip-handlers",
        metavar="LIST",
        help="run everything except these handlers, comma-separated",
    )

    g_run.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=1,
        metavar="N",
        help="parallel workers (default: 1; 0 = one per CPU core)",
    )
    g_run.add_argument("-v", "--verbose", action="store_true", help="verbose output")
    return p


def _parse_handler_selection(args) -> Optional[list[str]]:
    """Parse --handlers / --skip-handlers (mutual exclusion enforced by argparse)."""
    if args.handlers:
        return _parse_enabled_handlers(args.handlers)

    if args.skip_handlers:
        return _parse_skipped_handlers(args.skip_handlers)

    return None  # All handlers enabled


def _parse_enabled_handlers(handlers_str: str) -> list[str]:
    """Parse comma-separated handler list; return full names in ALL_HANDLERS order."""
    handler_list = [h.strip().lower() for h in handlers_str.split(",") if h.strip()]
    invalid = [h for h in handler_list if h not in HandlerSpec.all_short_names()]

    if invalid:
        cs.StatusIndicator("error").add_message(
            f"Invalid handler(s): {', '.join(invalid)}. "
            f"Available: {', '.join(HandlerSpec.all_short_names())}"
        ).emit(console)
        sys.exit(EXIT_FAILURE)

    requested = {HandlerSpec.get(h).full_name for h in handler_list}
    # Preserve canonical execution order (FontFixer also filters HANDLER_CLASSES).
    return [name for name in ALL_HANDLERS if name in requested]


def _parse_skipped_handlers(handlers_str: str) -> list[str]:
    """Parse comma-separated skip list; return remaining handlers in canonical order."""
    skip_list = [h.strip().lower() for h in handlers_str.split(",") if h.strip()]
    invalid = [h for h in skip_list if h not in HandlerSpec.all_short_names()]

    if invalid:
        cs.StatusIndicator("error").add_message(
            f"Invalid handler(s): {', '.join(invalid)}. "
            f"Available: {', '.join(HandlerSpec.all_short_names())}"
        ).emit(console)
        sys.exit(EXIT_FAILURE)

    skip_handlers_set = {HandlerSpec.get(h).full_name for h in skip_list}
    enabled = [name for name in ALL_HANDLERS if name not in skip_handlers_set]

    if not enabled:
        cs.StatusIndicator("error").add_message("Cannot skip all handlers").emit(
            console
        )
        sys.exit(EXIT_FAILURE)

    return enabled


def parse_and_validate_arguments() -> ProcessingConfig:
    """Parse command-line arguments and validate configuration."""
    # Handler blurbs follow HandlerSpec registration order.
    handlers = {
        name: HANDLER_BLURBS[name]
        for name in HandlerSpec.all_short_names()
        if name in HANDLER_BLURBS
    }
    parser = build_parser(fontfixer_version, handlers)
    args = parser.parse_args()
    return ProcessingConfig.from_args(args)


# ============================================================================
# MULTIPROCESSING WRAPPER
# ============================================================================


def resolve_slope_decisions(config: ProcessingConfig, font_paths: list[Path]) -> dict:
    """Decide Upright or Italic for every font together, so a font and its partner are compared. Returns path -> slope for
    the decisions that are clear; a font the resolver flags, or that has a free slope axis, is left to its own tables."""
    if not style_handler_enabled(config.enabled_handlers) or len(font_paths) == 0:
        return {}
    try:
        from FontCore.core_slope_resolver import gather_evidence, resolve_slopes

        paths = [str(p) for p in font_paths]
        if config.num_workers > 1 and len(paths) > 64:
            with ProcessPoolExecutor(max_workers=config.num_workers) as executor:
                evidence = list(executor.map(gather_evidence, paths, chunksize=32))
        else:
            evidence = [gather_evidence(p) for p in paths]
        decisions = resolve_slopes(evidence)
    except Exception as exc:  # the resolver must never stop a run: fall back to the names and tables
        cs.StatusIndicator("warning").add_message(f"Slope pairing skipped: {type(exc).__name__}: {exc}").emit(console)
        return {}
    clear = {os.path.abspath(d.path): d.slope for d in decisions if not d.review and d.slope in ("upright", "italic")}
    flagged = sum(1 for d in decisions if d.review)
    pairs = sum(1 for d in decisions if d.role == "pair" and not d.review) // 2
    cs.StatusIndicator("info").add_message(
        f"Slope: {cs.fmt_count(pairs)} Upright/Italic pair(s) matched; {cs.fmt_count(flagged)} font(s) left to their own tables "
        "(run FontCore's tools/resolve_slopes.py to see why)"
    ).emit(console)
    return clear


def process_font_wrapper(args: Tuple[Path, ProcessingConfig]) -> Dict:
    """Wrapper for multiprocessing (must accept a single pickleable argument)."""
    font_path, config = args
    set_slope_decisions(config.slope_decisions)
    fixer = FontFixer(
        verbose=config.verbose,
        enabled_handlers=config.enabled_handlers,
        quarantine_enabled=config.quarantine_enabled,
        quiet=True,
    )
    # Anything else it prints (verbose notes) is captured and sent back with the result, so the parent can print it as one
    # block under the font's own header. Printed straight from the workers, the lines of different fonts mix and
    # escape sequences get cut in half.
    captured = io.StringIO()
    shared = cs.get_console()
    previous_file = shared.file if shared is not None else None
    if shared is not None:
        shared.file = captured
    try:
        with contextlib.redirect_stdout(captured), capture_fonttools_warnings() as warnings:
            result = fixer.fix_font(
                font_path,
                config.output_dir,
                config.validate_only,
                config.quarantine_dir,
                config.input_root,
            )
    finally:
        if shared is not None:
            shared.file = previous_file
    data = result.to_dict()  # Convert to dict for multiprocessing compatibility
    data["output"] = captured.getvalue()
    data["fonttools_warnings"] = drop_repaired_date_warnings(warnings, data)
    return data


def discover_and_validate_fonts(config: ProcessingConfig) -> list[Path]:
    """Find all font files to process."""
    missing: list = []
    font_files = collect_font_files([config.input_path], config.recursive, on_missing=missing.append)
    for path in missing:
        cs.StatusIndicator("warning").add_message(f"Path not found: {path}").emit(console)
    font_paths = [Path(f) for f in font_files]

    if not font_paths:
        cs.StatusIndicator("error").add_message("No font files found.").emit(console)
        sys.exit(EXIT_NO_FONTS_FOUND)

    return font_paths


def display_preflight_info(config: ProcessingConfig, font_paths: list[Path]):
    """Display header, checklist, and file list."""
    cs.fmt_header("Font Fixer (fonttools)", console=console)
    cs.emit("")

    # Show which handlers will run
    if config.enabled_handlers is None:
        handler_display = HandlerSpec.all_short_names()
    else:
        handler_display = [
            _handler_short_name(h)
            for h in config.enabled_handlers
            if _get_handler_spec_by_full_name(h) is not None
        ]

    # Build operations list with handler descriptions
    operations = []
    for short_name in handler_display:
        spec = HandlerSpec.get(short_name)
        description = spec.description if spec else short_name
        operations.append(f"{short_name}: {description}")

    cs.fmt_preflight_checklist("Font Fixer", operations, console=console)

    # Show file list
    cs.emit("")
    cs.StatusIndicator("info").add_message(
        f"Found {cs.fmt_count(len(font_paths))} font file(s) to process:"
    ).emit(console)
    for path in font_paths:
        cs.emit(f"  - {cs.fmt_file_compact(str(path))}", console=console)

    if config.dry_run:
        cs.emit("")
        cs.StatusIndicator("info", dry_run=True).add_message(
            "No changes will be made"
        ).emit(console)
        sys.exit(EXIT_SUCCESS)


def main():
    """Main entry point."""
    # Parse and validate arguments
    config = parse_and_validate_arguments()

    # Discover fonts
    font_paths = discover_and_validate_fonts(config)

    # Display preflight info
    display_preflight_info(config, font_paths)

    # One Upright/Italic decision for the whole run, made before any font is changed (FontCore slope resolver)
    config.slope_decisions = resolve_slope_decisions(config, font_paths)

    cs.emit("")
    cs.StatusIndicator("info").add_message(
        f"Processing with {cs.fmt_count(config.num_workers)} worker(s)..."
    ).emit(console)
    cs.emit("")

    # Process fonts
    results = process_all_fonts(config, font_paths)

    # Display summary
    display_summary(config, results)

    # Family slant review — interactive flag advice (no new CLI flag)
    maybe_run_family_slant_review(config, results)

    # Exit last, so a failed font doesn't cancel the family review
    if any(not r.get("success") for r in results):
        sys.exit(EXIT_FAILURE)


def maybe_run_family_slant_review(config: ProcessingConfig, results: list[Dict]) -> None:
    """Post-pass: diagnose family angles and prompt to fix unclear italic flags."""
    if config.validate_only or config.dry_run:
        return
    if not style_handler_enabled(config.enabled_handlers):
        return

    paths = successful_font_paths(results, outputs_only=config.output_dir is not None)
    if len(paths) < 2:
        return

    run_family_slant_review(paths, interactive=True)


def _display_handler_list(config: ProcessingConfig):
    """Display which handlers will run."""
    if config.enabled_handlers:
        handler_display = [
            _handler_short_name(h)
            for h in config.enabled_handlers
            if _get_handler_spec_by_full_name(h) is not None
        ]
    else:
        handler_display = HandlerSpec.all_short_names()

    cs.StatusIndicator("info").add_message(
        f"Running handlers: {', '.join(handler_display)}"
    ).emit(console)


class _FixReporter(RunReporter):
    """The shared reporter, plus a preview mode for --validate-only: changes print under DRY labels, and the
    closing sentence says "Would update" under "Preview"."""

    preview = False

    def body(self, report: FileReport) -> None:
        if not self.preview:
            return super().body(report)
        for what, details in report.changes:
            indicator = cs.StatusIndicator("updated", dry_run=True).add_message(what)
            for line in details:
                indicator.add_item(line)
            indicator.emit(self.console)
        super().body(FileReport(report.name, report.outcome, changes=[], lines=report.lines))

    def summary(self) -> None:
        if not self.preview:
            return super().summary()
        c = self.counts
        indicator = cs.StatusIndicator("success" if not c["error"] else "warning", dry_run=True)
        indicator.add_message("Preview")
        indicator.add_item(cs.fmt_run_sentence(c["updated"], c["unchanged"], c["error"], c["skipped"], dry_run=True))
        indicator.emit(self.console)


_reporter = _FixReporter()


def _file_report(result: Dict, verbose: bool = False) -> FileReport:
    """Turn one font's result into the facts the reporter prints."""
    name = str(result.get("file", ""))
    if not result.get("success"):
        text = "; ".join(result.get("errors", []))
        if result.get("quarantined"):
            text = f"Quarantined: {result.get('quarantine_path', 'unknown')}; " + text
        warned = [Line("warning", f"{w} (reported by fontTools while reading this font)") for w in result.get("fonttools_warnings") or []]
        return FileReport(name, "error", lines=warned + [Line("error", file=name, explanation=text)])
    builder = FontFixer(verbose=verbose, quiet=True)
    changes = [
        (handler, builder._build_fix_details_from_changes(props))
        for handler, props in (result.get("changes") or {}).items()
    ]
    lines = []
    unchanged = [
        _handler_short_name(h)
        for h in result.get("handlers_unchanged") or []
        if _get_handler_spec_by_full_name(h) is not None
    ]
    for text in result.get("fonttools_warnings") or []:
        lines.append(Line("warning", f"{text} (reported by fontTools while reading this font)"))
    for note in result.get("slant_notes") or []:
        lines.append(Line("warning", f"Check the lean: {note}"))
    if unchanged:
        lines.append(Line("unchanged", f"Already compliant: {', '.join(unchanged)}"))
    if result.get("was_modified") and result.get("output_path"):
        lines.append(Line("saved", file=str(result["output_path"])))
    outcome = "updated" if result.get("was_modified") or result.get("would_modify") else "unchanged"
    return FileReport(name, outcome, changes=changes, lines=lines)


def process_all_fonts(config: ProcessingConfig, font_paths: list[Path]) -> list[Dict]:
    """Process all fonts (sequential or parallel)."""
    _reporter.total = len(font_paths)
    _reporter.preview = config.validate_only
    if config.num_workers == 1:
        return _process_sequential(config, font_paths)
    else:
        return _process_parallel(config, font_paths)


def _process_sequential(config: ProcessingConfig, font_paths: list[Path]) -> list[Dict]:
    """Process fonts one at a time."""
    results = []

    for idx, font_path in enumerate(font_paths, 1):
        _reporter.header(idx, str(font_path))

        _display_handler_list(config)

        set_slope_decisions(config.slope_decisions)
        fixer = FontFixer(
            verbose=config.verbose,
            enabled_handlers=config.enabled_handlers,
            quarantine_enabled=config.quarantine_enabled,
            quiet=True,
        )

        with capture_fonttools_warnings() as warnings:
            result = fixer.fix_font(
                font_path,
                config.output_dir,
                config.validate_only,
                config.quarantine_dir,
                config.input_root,
            )

        result_dict = result.to_dict()  # Convert for display and storage
        result_dict["fonttools_warnings"] = drop_repaired_date_warnings(warnings, result_dict)
        results.append(result_dict)
        _reporter.body(_file_report(result_dict, config.verbose))

    return results


def _process_parallel(config: ProcessingConfig, font_paths: list[Path]) -> list[Dict]:
    """Process fonts in parallel."""
    work_items = [(font_path, config) for font_path in font_paths]

    results = []

    # Workers write into a buffer, not the terminal: give them the terminal's colors and width so the text
    # they capture looks the same as text printed here.
    if console is not None and console.is_terminal:
        os.environ["FORCE_COLOR"] = "1"
        os.environ["COLUMNS"] = str(console.width)

    with ProcessPoolExecutor(max_workers=config.num_workers) as executor:
        futures = {
            executor.submit(process_font_wrapper, item): item[0] for item in work_items
        }

        completed = 0
        for future in as_completed(futures):
            font_path = futures[future]
            try:
                result = future.result()
                worker_output = result.pop("output", "")
                results.append(result)

                completed += 1
                # one block per font, in this order: header, what the handlers changed, the result
                _reporter.header(completed, str(font_path))
                if worker_output:
                    sys.stdout.write(worker_output)
                    sys.stdout.flush()
                _reporter.body(_file_report(result, config.verbose))
            except Exception as e:
                error_msg = f"{str(font_path)}: {type(e).__name__}: {str(e)}"
                if config.verbose:
                    error_msg = f"{error_msg}\n{traceback.format_exc()}"
                _reporter.header(len(results) + 1, str(font_path))
                _reporter.body(FileReport(str(font_path), "error", lines=[Line("error", file=str(font_path), explanation=error_msg)]))
                results.append(
                    {
                        "file": str(font_path),
                        "success": False,
                        "errors": [error_msg],
                    }
                )

    return results


def display_summary(config: ProcessingConfig, results: list[Dict]):
    """Display processing summary."""
    stats = _calculate_statistics(results)

    _reporter.summary()

    # Show quarantined count if any files were quarantined
    if stats.quarantined > 0 and config.quarantine_dir:
        cs.emit("", console=console)
        cs.StatusIndicator("info").add_message(
            f"Quarantined {cs.fmt_count(stats.quarantined)} corrupted font file(s) to: {config.quarantine_dir}"
        ).emit(console)

    # Show most common fixes applied
    if stats.updated > 0 and stats.common_fixes:
        _display_common_fixes(stats.common_fixes, preview=config.validate_only)

    # Show handler-level statistics
    if stats.handler_changed_counts or stats.handler_unchanged_counts:
        _display_handler_statistics(stats.handler_changed_counts, stats.handler_unchanged_counts, preview=config.validate_only)

    _display_slant_notes(results)

    # Show failed files if any
    if stats.failed > 0:
        _display_failed_files(results, stats.failed)


def _display_slant_notes(results: list[Dict]) -> None:
    """The fonts whose flag and outlines disagree, in one list at the end. Nothing was written for them."""
    flagged = [(Path(str(r.get("file", ""))).name, r["slant_notes"]) for r in results if r.get("slant_notes")]
    if not flagged:
        return
    cs.emit("", console=console)
    cs.StatusIndicator("warning").add_message(
        f"{cs.fmt_count(len(flagged))} font(s) have a flag and outlines that disagree about their lean (nothing was changed for them):"
    ).emit(console)
    for name, notes in sorted(flagged):
        cs.emit(f"  {name}: {'; '.join(notes)}", console=console)


def _display_common_fixes(common_fixes: dict[str, int], preview: bool = False):
    """Display most common fixes applied (from precomputed stats)."""
    if not common_fixes:
        return
    top_fixes = sorted(
        common_fixes.items(), key=lambda x: x[1], reverse=True
    )[:TOP_FIXES_TO_DISPLAY]
    cs.emit("", console=console)
    title = "Most common fixes a real run would apply:" if preview else "Most common fixes applied:"
    cs.StatusIndicator("info").add_message(title).emit(console)
    for fix, count in top_fixes:
        cs.emit(f"  · {fix}: {count} file(s)", console=console)


def _display_handler_statistics(
    handler_changed_counts: dict[str, int],
    handler_unchanged_counts: dict[str, int],
    preview: bool = False,
):
    """Display handler-level statistics (from precomputed counts)."""
    if not handler_changed_counts and not handler_unchanged_counts:
        return
    cs.emit("")

    all_handlers = set(handler_changed_counts.keys()) | set(
        handler_unchanged_counts.keys()
    )
    total_updates = sum(handler_changed_counts.values())
    total_stable = sum(handler_unchanged_counts.values())

    indicator = cs.StatusIndicator("success").add_message("Handler Statistics")
    indicator.add_item(
        f"Handlers evaluated: {cs.fmt_count(len(all_handlers))} | "
        f"{'Would change' if preview else 'Made changes'}: {cs.fmt_count(total_updates)} | "
        f"No changes: {cs.fmt_count(total_stable)}"
    )

    updated = "would update" if preview else "updated"
    for handler_name in sorted(all_handlers):
        changed = handler_changed_counts.get(handler_name, 0)
        unchanged = handler_unchanged_counts.get(handler_name, 0)

        if changed and unchanged:
            detail = f"{handler_name}: {cs.fmt_count(changed)} {updated}, {cs.fmt_count(unchanged)} unchanged"
        elif changed:
            detail = f"{handler_name}: {cs.fmt_count(changed)} {updated}"
        else:
            detail = f"{handler_name}: {cs.fmt_count(unchanged)} unchanged"

        indicator.add_item(detail, indent_level=2)

    indicator.emit(console)


def _display_failed_files(results: list[Dict], failed_count: int):
    """Display the list of failed files (main sets the exit code)."""
    cs.emit("")
    cs.StatusIndicator("error").add_message("Failed files:").emit(console)
    for result in results:
        if not result["success"]:
            cs.StatusIndicator("error").add_file(
                str(result["file"]), filename_only=False
            ).with_explanation("; ".join(result["errors"])).emit(console)

    cs.emit("")


if __name__ == "__main__":
    main()

"""Command line interface for ``srt-vtt-clean``."""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Sequence

from . import __version__
from .clean import CleanStats, dedupe, group_paragraphs, to_sentences
from .cues import Cue
from .parsers import detect_format, parse
from .render import render_markdown, render_srt, render_summary, render_txt

PROGRAM = "srt-vtt-clean"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=(
            "Turn Whisper / YouTube auto-captions into clean transcripts: "
            "drop repeated rolling lines and [Music] tags, "
            "join fragments into sentences, and write plain text, Markdown or SRT."
        ),
        epilog=(
            "Examples:\n"
            "  srt-vtt-clean talk.srt\n"
            "  srt-vtt-clean talk.ko.vtt -f txt -o talk.txt\n"
            "  srt-vtt-clean raw.srt -f srt -o clean.srt"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="*", metavar="FILE", help=".srt / .vtt file ('-' for stdin)")
    parser.add_argument("-o", "--output", metavar="FILE", help="write here instead of stdout")
    parser.add_argument(
        "-f",
        "--format",
        choices=("md", "txt", "srt"),
        default="md",
        help="output format (default: md)",
    )
    parser.add_argument(
        "--keep-tags", action="store_true", help="keep [Music], [Applause] and similar tags"
    )
    parser.add_argument("--no-dedupe", action="store_true", help="keep repeated caption lines")
    parser.add_argument(
        "--max-gap",
        type=float,
        default=2.0,
        metavar="SEC",
        help="pause that starts a new paragraph (default: 2.0)",
    )
    parser.add_argument(
        "--max-sentences",
        type=int,
        default=4,
        metavar="N",
        help="sentences per paragraph (default: 4, 0 for one)",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=0,
        metavar="N",
        help="wrap txt/md output at N columns (default: no wrapping)",
    )
    parser.add_argument(
        "--srt-width",
        type=int,
        default=84,
        metavar="N",
        help="wrap each SRT cue at N columns (default: 84)",
    )
    parser.add_argument("--title", metavar="TEXT", help="Markdown heading (default: file name)")
    parser.add_argument("--no-summary", action="store_true", help="do not print the summary")
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {__version__}")
    return parser


def _read_text(path: str) -> str:
    if path == "-":
        data = sys.stdin.buffer.read()
    else:
        with open(path, "rb") as handle:
            data = handle.read()
    for encoding in ("utf-8-sig", "cp949", "utf-16"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return data.decode("utf-8", errors="replace")


def _load(paths: Sequence[str]) -> tuple[list[Cue], list[str], list[str]]:
    """Read all inputs, shifting later files so one continuous timeline results."""
    cues: list[Cue] = []
    sources: list[str] = []
    formats: list[str] = []
    offset = 0.0
    for path in paths:
        text = _read_text(path)
        kind = detect_format(text, "" if path == "-" else path)
        parsed = parse(text, "" if path == "-" else path)
        if not parsed:
            raise SystemExit(f"{PROGRAM}: no subtitle cues found in {path}")
        for cue in parsed:
            cue.start += offset
            cue.end += offset
        cues.extend(parsed)
        sources.append("stdin" if path == "-" else os.path.basename(path))
        formats.append(kind)
        offset = max(offset, max(cue.end for cue in parsed))
    return cues, sources, formats


def _write_output(text: str, path: str | None) -> str | None:
    if path in (None, "-"):
        sys.stdout.write(text)
        if text and not text.endswith("\n"):
            sys.stdout.write("\n")
        return None
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    started = time.perf_counter()
    paths = list(args.files) or ["-"]

    cues, sources, formats = _load(paths)
    stats = CleanStats()
    segments = dedupe(cues, stats, keep_tags=args.keep_tags, dedupe_lines=not args.no_dedupe)

    sentences = to_sentences(segments)
    max_sentences = args.max_sentences if args.max_sentences > 0 else 10**6
    paragraphs = group_paragraphs(sentences, max_gap=args.max_gap, max_sentences=max_sentences)

    if args.format == "txt":
        body = render_txt(paragraphs, width=args.width)
    elif args.format == "srt":
        body = render_srt(sentences, max_chars=args.srt_width)
    else:
        title = args.title
        if title is None:
            stem = os.path.splitext(sources[0])[0] if sources else "Transcript"
            title = stem or "Transcript"
        body = render_markdown(paragraphs, title=title, width=args.width)

    written = _write_output(body, args.output)

    if not args.no_summary:
        span = (sentences[-1].end - sentences[0].start) if sentences else 0.0
        sys.stderr.write(
            render_summary(
                __version__,
                sources,
                formats,
                len(cues),
                span,
                stats,
                len(sentences),
                len(paragraphs),
                written,
                elapsed=time.perf_counter() - started,
            )
            + "\n"
        )
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

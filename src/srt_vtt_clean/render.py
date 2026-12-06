"""Output formats and the run summary."""

from __future__ import annotations

import textwrap
from collections.abc import Sequence

from .clean import CleanStats, Paragraph, Sentence
from .cues import Cue, format_clock, format_srt_time, timestamp_span


def _fill(text: str, width: int) -> str:
    if width <= 0:
        return text
    return textwrap.fill(
        text,
        width=width,
        break_long_words=False,
        break_on_hyphens=False,
        replace_whitespace=True,
    )


def _speaker_prefix(speaker: str | None, speakers: bool, bold: bool = False) -> str:
    if not speakers or not speaker:
        return ""
    if bold:
        return f"**{speaker}:** "
    return f"{speaker}: "


def render_txt(paragraphs: Sequence[Paragraph], width: int = 0, speakers: bool = True) -> str:
    """Plain paragraphs separated by a blank line, ``Speaker:`` when labeled."""
    blocks = [
        _fill(_speaker_prefix(paragraph.speaker, speakers) + paragraph.text, width)
        for paragraph in paragraphs
        if paragraph.text
    ]
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"


def render_markdown(
    paragraphs: Sequence[Paragraph],
    title: str | None = None,
    width: int = 0,
    force_hours: bool = False,
    speakers: bool = True,
) -> str:
    """Timestamped Markdown: one paragraph per line, prefixed with its start time."""
    lines = []
    if title:
        lines.append(f"# {title}")
        lines.append("")
    for paragraph in paragraphs:
        if not paragraph.text:
            continue
        stamp = format_clock(paragraph.start, force_hours)
        body = _speaker_prefix(paragraph.speaker, speakers, bold=True) + paragraph.text
        if width > 0:
            body = " ".join(_fill(body, width).splitlines())
        lines.append(f"**[{stamp}]** {body}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n" if lines else ""


def render_srt(sentences: Sequence[Sentence], max_chars: int = 84, speakers: bool = True) -> str:
    """A clean SRT: one cue per sentence, no duplicates, wrapped for reading."""
    blocks = []
    index = 0
    for sentence in sentences:
        if not sentence.text:
            continue
        index += 1
        start = format_srt_time(sentence.start)
        end = format_srt_time(max(sentence.end, sentence.start + 0.2))
        text = _speaker_prefix(sentence.speaker, speakers) + sentence.text
        if max_chars > 0:
            body = "\n".join(textwrap.wrap(text, width=max_chars) or [text])
        else:
            body = text
        blocks.append(f"{index}\n{start} --> {end}\n{body}")
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"


def render_cues(cues: Sequence[Cue], speakers: bool = True) -> str:
    """Write cues back out as SRT, for ``--format srt`` on already-clean input."""
    sentences = [Sentence(cue.text, cue.start, cue.end) for cue in cues if cue.text]
    return render_srt(sentences, speakers=speakers)


def _percent(part: int, whole: int) -> str:
    if whole <= 0:
        return "0.0%"
    return f"{100.0 * part / whole:.1f}%"


def _change(delta: int, whole: int) -> str:
    """Signed relative change, e.g. ``-46.5%`` or ``+1.2%``."""
    if whole <= 0:
        return "0.0%"
    return f"{100.0 * delta / whole:+.1f}%"


def render_summary(
    version: str,
    sources: Sequence[str],
    formats: Sequence[str],
    cues: int,
    span: float,
    stats: CleanStats,
    sentences: int,
    paragraphs: int,
    output: str | None,
    elapsed: float | None = None,
) -> str:
    """Human-readable report of what was read, cleaned and written."""
    names = ", ".join(sources)
    kinds = ", ".join(sorted({kind.upper() for kind in formats})) or "SRT"
    rows: list[tuple[str, str]] = [("format", kinds), ("lines read", f"{stats.lines:,}")]
    if cues:
        repeats = _percent(stats.duplicate_lines, stats.lines)
        rows.append(("repeated", f"{stats.duplicate_lines:,} lines removed ({repeats})"))
    tags = f"{stats.tags_removed:,} removed" if stats.tags_removed else "none"
    rows.append(("noise tags", tags))
    if stats.empty_lines:
        rows.append(("blank lines", f"{stats.empty_lines:,} dropped"))
    rows.append(("sentences", f"{sentences:,}"))
    rows.append(("paragraphs", f"{paragraphs:,}"))
    if stats.speakers:
        speaker_names = sorted(stats.speakers)
        shown = ", ".join(speaker_names[:3]) + (
            f" +{len(speaker_names) - 3}" if len(speaker_names) > 3 else ""
        )
        rows.append(("speakers", f"{len(speaker_names)} ({shown})"))
    delta = stats.characters_in - stats.characters_out
    rows.append(
        (
            "characters",
            f"{stats.characters_in:,} -> {stats.characters_out:,}"
            f"  ({_change(-delta, stats.characters_in)})",
        )
    )
    rows.append(("words", f"{stats.words_out:,}"))

    plural = "" if len(sources) == 1 else "s"
    head = f"  {len(sources)} source{plural}, {cues:,} cues, {format_clock(span)} of audio"
    if elapsed is not None:
        head += f", {elapsed:.2f}s"
    lines = [f"srt-vtt-clean {version}  {names}", head, ""]
    lines.extend(f"  {label:<13} {value}" for label, value in rows)
    lines.append("")
    lines.append(f"Wrote {output}" if output else "Wrote stdout")
    return "\n".join(lines)


def span_text(sentences: Sequence[Sentence]) -> str:
    """Time range covered by the output, for the summary line."""
    if not sentences:
        return "00:00"
    return timestamp_span(sentences[0].start, sentences[-1].end)

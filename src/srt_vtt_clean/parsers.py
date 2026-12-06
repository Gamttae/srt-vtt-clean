"""Readers for SubRip (``.srt``) and WebVTT (``.vtt``) files."""

from __future__ import annotations

import html
import re

from .cues import Cue, TimestampError, parse_timestamp

_HTML_TAG = re.compile(r"<[^<>]*>")
_VOICE = re.compile(r"^<v(?P<classes>\.[^\s>]*)?\s+(?P<name>[^>]*)>(?P<text>.*)$")
_ASS_OVERRIDE = re.compile(r"\{\\[^}]*\}")
_BLANK_LINE = re.compile(r"\n[ \t]*\n")
_TIMING = re.compile(r"^\s*(?P<start>[0-9:.,]+)\s*-->\s*(?P<end>[0-9:.,]+)")


class SubtitleError(ValueError):
    """The file could not be read as subtitles."""


def _normalize(text: str) -> str:
    text = text.replace("\ufeff", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text


def _clean_markup(line: str) -> str:
    """Remove WebVTT/HTML tags and ASS override blocks from one line."""
    line = _ASS_OVERRIDE.sub("", line)
    line = _HTML_TAG.sub("", line)
    line = html.unescape(line)
    # Whisper's VTT output occasionally leaves a stray ">>" speaker marker.
    line = re.sub(r"^\s*>>\s*", "", line)
    return line.strip()


def _cue_from_block(lines: list[str], index: str | None = None) -> Cue | None:
    for pos, line in enumerate(lines):
        match = _TIMING.match(line)
        if not match:
            continue
        try:
            start = parse_timestamp(match.group("start"))
            end = parse_timestamp(match.group("end"))
        except TimestampError:
            return None
        body = [line for line in lines[pos + 1 :]]
        # A cue id can precede the timing line; anything else is caption text.
        cue_index = index if index is not None else (lines[0] if pos else None)
        cue_index = None if cue_index and _TIMING.match(cue_index) else cue_index
        return Cue(start=start, end=end, lines=body, index=cue_index)
    return None


def _split_blocks(text: str) -> list[list[str]]:
    blocks = []
    for raw in _BLANK_LINE.split(_normalize(text)):
        lines = [line.rstrip() for line in raw.split("\n")]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        if lines:
            blocks.append(lines)
    return blocks


def _speaker_cues(cue: Cue) -> list[Cue]:
    """Split a cue into one cue per WebVTT voice span (``<v Anna>``).

    A cue normally carries one voice, but YouTube and Whisper occasionally put two
    speakers into one cue; splitting them here keeps the speaker attached to the
    text instead of dropping it with the tag.
    """
    runs: list[tuple[str | None, list[str]]] = []
    for raw in cue.lines:
        match = _VOICE.match(raw.strip())
        speaker = runs[-1][0] if runs else None
        if match:
            speaker = match.group("name").strip() or None
            raw = match.group("text")
        cleaned = _clean_markup(raw)
        if not cleaned:
            continue
        if runs and runs[-1][0] == speaker:
            runs[-1][1].append(cleaned)
        else:
            runs.append((speaker, [cleaned]))
    if not runs:
        cue.lines = []
        cue.speaker = None
        return [cue]
    if len(runs) == 1:
        cue.lines = runs[0][1]
        cue.speaker = runs[0][0]
        return [cue]
    return [
        Cue(cue.start, cue.end, lines, index=cue.index, speaker=speaker) for speaker, lines in runs
    ]


def parse_srt(text: str) -> list[Cue]:
    """Parse SubRip text into cues. Unreadable blocks are skipped."""
    cues: list[Cue] = []
    for block in _split_blocks(text):
        cue = _cue_from_block(block)
        if cue is None:
            continue
        cue.lines = [line for line in (_clean_markup(raw) for raw in cue.lines) if line]
        if cue.index is not None and not cue.index.strip().isdigit():
            cue.index = None
        cues.extend(_speaker_cues(cue))
    return cues


def parse_vtt(text: str) -> list[Cue]:
    """Parse WebVTT text into cues, including YouTube's rolling auto-captions."""
    cues: list[Cue] = []
    blocks = _split_blocks(text)
    for block in blocks:
        head = block[0].strip().upper()
        if head.startswith("WEBVTT"):
            # Header block may carry inline text after the signature line.
            rest = [line for line in block[1:] if line.strip()]
            if not rest:
                continue
            block = rest
            head = block[0].strip().upper()
        if head.startswith(("NOTE", "STYLE", "REGION")):
            continue
        if head.startswith("X-TIMESTAMP-MAP"):
            continue
        cue = _cue_from_block(block)
        if cue is None:
            continue
        cues.extend(_speaker_cues(cue))
    return cues


def detect_format(text: str, filename: str = "") -> str:
    """Return ``"vtt"`` or ``"srt"`` for the given content."""
    lowered = filename.lower()
    if lowered.endswith(".vtt"):
        return "vtt"
    if lowered.endswith(".srt"):
        return "srt"
    head = _normalize(text).lstrip()[:64].upper()
    if head.startswith("WEBVTT"):
        return "vtt"
    return "srt"


def parse(text: str, filename: str = "") -> list[Cue]:
    """Parse either format, deciding from the file name or the content."""
    if detect_format(text, filename) == "vtt":
        return parse_vtt(text)
    return parse_srt(text)

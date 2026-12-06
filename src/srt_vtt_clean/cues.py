"""Timestamped text markers."""

from __future__ import annotations

import re

_TS = re.compile(r"^(?:(?P<h>\d+):)?(?P<m>\d{1,2}):(?P<s>\d{1,2})[.,](?P<ms>\d{1,3})$")


class TimestampError(ValueError):
    """A timestamp could not be parsed."""


def parse_timestamp(text: str) -> float:
    """Parse ``HH:MM:SS,mmm`` / ``MM:SS.mmm`` / ``SS.mmm`` into seconds."""
    value = text.strip()
    match = _TS.match(value)
    if not match:
        raise TimestampError(f"not a timestamp: {text!r}")
    hours = int(match.group("h") or 0)
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    fraction = (match.group("ms") or "0").ljust(3, "0")[:3]
    return hours * 3600 + minutes * 60 + seconds + int(fraction) / 1000.0


def format_srt_time(seconds: float) -> str:
    """Format seconds as an SRT timestamp, ``HH:MM:SS,mmm``."""
    total_ms = round(max(seconds, 0.0) * 1000)
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_vtt_time(seconds: float) -> str:
    """Format seconds as a WebVTT timestamp, ``HH:MM:SS.mmm``."""
    return format_srt_time(seconds).replace(",", ".")


def format_clock(seconds: float, force_hours: bool = False) -> str:
    """Format seconds as a compact clock, ``MM:SS`` or ``H:MM:SS``."""
    total = round(max(seconds, 0.0))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours or force_hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def timestamp_span(start: float, end: float, force_hours: bool = False) -> str:
    """A single readable range such as ``1:02:03 to 1:02:31``."""
    if end <= start:
        return format_clock(start, force_hours)
    dash = "\u2013"  # en dash reads better than a hyphen between times
    return f"{format_clock(start, force_hours)}{dash}{format_clock(end, force_hours)}"


class Cue:
    """One subtitle cue: an id, a time range, its text lines and its speaker."""

    __slots__ = ("end", "index", "lines", "speaker", "start")

    def __init__(
        self,
        start: float,
        end: float,
        lines: list[str] | None = None,
        index: str | None = None,
        speaker: str | None = None,
    ) -> None:
        self.start = start
        self.end = end
        self.lines = list(lines or [])
        self.index = index
        self.speaker = speaker

    @property
    def text(self) -> str:
        return " ".join(self.lines)

    @property
    def duration(self) -> float:
        return max(self.end - self.start, 0.0)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Cue({self.start:.3f}, {self.end:.3f}, {self.speaker!r}, {self.text!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Cue):
            return NotImplemented
        return (self.start, self.end, self.lines) == (other.start, other.end, other.lines)

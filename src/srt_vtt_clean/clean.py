"""Cleaning: noise-tag stripping, overlap de-duplication, sentences, paragraphs."""

from __future__ import annotations

import re
from collections.abc import Sequence

from .cues import Cue

_TERMINAL = "".join(["!", "?", ".", "\u2026", "\u3002", "\uff01", "\uff1f"])
_CLOSERS = "\"'\u201d\u2019)]}\u300d\u300f"
_ABBREVIATIONS = {
    "mr",
    "mrs",
    "ms",
    "dr",
    "prof",
    "sr",
    "jr",
    "st",
    "vs",
    "etc",
    "e.g",
    "i.e",
    "no",
    "fig",
    "approx",
    "cf",
    "al",
    "inc",
    "ltd",
    "co",
    "dept",
    "est",
}
_NOISE_WORDS = {
    "music",
    "applause",
    "applause and cheering",
    "laughter",
    "laughing",
    "laughs",
    "laugh",
    "giggles",
    "cheering",
    "cheers",
    "silence",
    "inaudible",
    "indistinct",
    "indistinct chatter",
    "noise",
    "background noise",
    "sound effects",
    "sound effect",
    "sigh",
    "sighs",
    "cough",
    "coughing",
    "beep",
    "static",
    "wind",
    "door slams",
    "chatter",
    "blank_audio",
    "upbeat music",
    "soft music",
    "theme music",
    "intro music",
    "outro music",
    "instrumental",
    # Korean and Japanese generators annotate sounds the same way.
    "박수",
    "박수 소리",
    "박수갈채",
    "환호",
    "환호성",
    "웃음",
    "웃음소리",
    "음악",
    "배경 음악",
    "음악 소리",
    "침묵",
    "무음",
    "소음",
    "한숨",
    "기침",
    "拍手",
    "音楽",
    "笑い声",
    "無音",
}

_NOISE_TAG = re.compile(r"[\[\(]([^\[\]\(\)]{0,60})[\]\)]")
_WORD = re.compile(r"[^\s]+")
_PUNCT = re.compile(r"^[^\w\u00c0-\uffff]+|[^\w\u00c0-\uffff]+$")
_SPACE = re.compile(r"\s+")


class CleanStats:
    """Counters accumulated while cleaning, reported in the summary."""

    def __init__(self) -> None:
        self.cues = 0
        self.lines = 0
        self.empty_lines = 0
        self.duplicate_lines = 0
        self.tags_removed = 0
        self.characters_in = 0
        self.characters_out = 0
        self.words_out = 0

    def as_dict(self) -> dict:
        return {
            "cues": self.cues,
            "lines": self.lines,
            "empty_lines": self.empty_lines,
            "duplicate_lines": self.duplicate_lines,
            "tags_removed": self.tags_removed,
            "characters_in": self.characters_in,
            "characters_out": self.characters_out,
            "words_out": self.words_out,
        }


class Segment:
    """A stretch of cleaned text with the time range it came from."""

    __slots__ = ("end", "start", "text")

    def __init__(self, text: str, start: float, end: float) -> None:
        self.text = text
        self.start = start
        self.end = end

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Segment({self.start:.3f}, {self.end:.3f}, {self.text!r})"


class Sentence:
    __slots__ = ("end", "start", "text")

    def __init__(self, text: str, start: float, end: float) -> None:
        self.text = text
        self.start = start
        self.end = end

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Sentence({self.start:.3f}, {self.end:.3f}, {self.text!r})"


class Paragraph:
    __slots__ = ("sentences",)

    def __init__(self, sentences: Sequence[Sentence]) -> None:
        self.sentences = list(sentences)

    @property
    def text(self) -> str:
        return " ".join(sentence.text for sentence in self.sentences)

    @property
    def start(self) -> float:
        return self.sentences[0].start if self.sentences else 0.0

    @property
    def end(self) -> float:
        return self.sentences[-1].end if self.sentences else 0.0


def strip_noise_tags(line: str) -> tuple[str, int]:
    """Remove ``[Music]``-style annotations. Returns the text and how many went."""
    removed = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal removed
        inner = _SPACE.sub(" ", match.group(1)).strip().lower().strip(".!? ")
        if (
            inner in _NOISE_WORDS
            or inner.endswith(" music")
            or inner.endswith(" applause")
            or inner.endswith("음악")
            or inner.endswith("박수")
            or inner.endswith("웃음")
        ):
            removed += 1
            return " "
        return match.group(0)

    result = _NOISE_TAG.sub(replace, line)
    # Bare musical notes left by some generators, e.g. "♪ ♪".
    cleaned = re.sub(r"\s*[\u266a\u266b]+\s*", " ", result)
    if cleaned != result and not cleaned.strip():
        removed += 1
    return _SPACE.sub(" ", cleaned).strip(), removed


def _normalize_token(token: str) -> str:
    return _PUNCT.sub("", token).lower()


def _is_terminal(token: str) -> bool:
    stripped = token.rstrip(_CLOSERS).rstrip()
    return bool(stripped) and stripped[-1] in _TERMINAL


def _overlap_length(tail: Sequence[str], head: Sequence[str], minimum: int) -> int:
    limit = min(len(tail), len(head))
    for size in range(limit, minimum - 1, -1):
        if list(tail[-size:]) == list(head[:size]):
            return size
    return 0


def dedupe(
    cues: Sequence[Cue],
    stats: CleanStats | None = None,
    keep_tags: bool = False,
    dedupe_lines: bool = True,
) -> list[Segment]:
    """Collapse rolling/repeated caption lines into a text stream of segments.

    YouTube auto-captions repeat the tail of the previous cue at the head of the
    next one, and Whisper sometimes emits the same cue twice. Both are removed by
    matching the longest suffix of the text so far against the new line's prefix.
    """
    stats = stats or CleanStats()
    segments: list[Segment] = []
    tail: list[str] = []
    last_token = ""

    for cue in cues:
        stats.cues += 1
        stats.characters_in += len(cue.text)
        kept: list[str] = []
        for raw_line in cue.lines:
            line = raw_line
            if not keep_tags:
                line, removed = strip_noise_tags(line)
                stats.tags_removed += removed
            line = line.strip()
            stats.lines += 1
            if not line:
                stats.empty_lines += 1
                continue
            tokens = line.split()
            norm = [_normalize_token(token) for token in tokens]
            if not any(norm):
                stats.empty_lines += 1
                continue
            # After a sentence end a one-word match is too weak; require two.
            minimum = 2 if _is_terminal(last_token) else 1
            size = _overlap_length(tail[-80:], norm, minimum) if dedupe_lines else 0
            if size >= len(norm):
                stats.duplicate_lines += 1
                continue
            # "Thank you." followed by "Thank you all so much." is a new sentence,
            # not a rolling-caption overlap: at a sentence boundary only a full
            # duplicate counts as a repeat.
            if dedupe_lines and _is_terminal(last_token) and size < len(norm):
                size = 0
            kept.extend(tokens[size:])
            tail.extend(norm[size:])
            last_token = tokens[-1]
            if len(tail) > 400:
                del tail[:-200]
        text = " ".join(kept).strip()
        if not text:
            continue
        segments.append(Segment(text, cue.start, cue.end))
    stats.characters_out = len(" ".join(segment.text for segment in segments))
    stats.words_out = sum(len(segment.text.split()) for segment in segments)
    return segments


def _split_sentences(text: str) -> list[str]:
    tokens = text.split()
    if not tokens:
        return []
    sentences: list[str] = []
    current: list[str] = []
    for token in tokens:
        current.append(token)
        core = token.rstrip(_CLOSERS)
        if not core or core[-1] not in _TERMINAL:
            continue
        word = _normalize_token(core)
        if word in _ABBREVIATIONS or (len(word) == 1 and word.isalpha()):
            continue
        sentence = " ".join(current).strip()
        if sentence:
            sentences.append(sentence)
        current = []
    if current:
        remainder = " ".join(current).strip()
        if remainder:
            sentences.append(remainder)
    return sentences


def to_sentences(segments: Sequence[Segment]) -> list[Sentence]:
    """Split merged segments into sentences, sharing each segment's time by length."""
    sentences: list[Sentence] = []
    for segment in segments:
        parts = _split_sentences(segment.text)
        if not parts:
            continue
        if len(parts) == 1:
            sentences.append(Sentence(parts[0], segment.start, segment.end))
            continue
        span = max(segment.end - segment.start, 0.0)
        weights = [max(len(part), 1) for part in parts]
        total = float(sum(weights))
        cursor = segment.start
        for part, weight in zip(parts, weights):
            share = span * weight / total
            sentences.append(Sentence(part, cursor, cursor + share))
            cursor += share
    return sentences


def group_paragraphs(
    sentences: Sequence[Sentence],
    max_gap: float = 2.0,
    max_sentences: int = 4,
) -> list[Paragraph]:
    """Group sentences into paragraphs, breaking on pauses and length."""
    paragraphs: list[Paragraph] = []
    current: list[Sentence] = []
    for sentence in sentences:
        if current:
            gap = sentence.start - current[-1].end
            if gap > max_gap or len(current) >= max_sentences:
                paragraphs.append(Paragraph(current))
                current = []
        current.append(sentence)
    if current:
        paragraphs.append(Paragraph(current))
    return paragraphs

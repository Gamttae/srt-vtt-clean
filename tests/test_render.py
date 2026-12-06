"""Tests for the txt / Markdown / SRT writers and the summary."""

from __future__ import annotations

import unittest

from srt_vtt_clean.clean import CleanStats, dedupe, group_paragraphs, to_sentences
from srt_vtt_clean.cues import Cue
from srt_vtt_clean.render import (
    render_markdown,
    render_srt,
    render_summary,
    render_txt,
    span_text,
)


def pipeline(cues, max_gap=2.0, max_sentences=4):
    stats = CleanStats()
    segments = dedupe(cues, stats)
    sentences = to_sentences(segments)
    paragraphs = group_paragraphs(sentences, max_gap=max_gap, max_sentences=max_sentences)
    return stats, sentences, paragraphs


class TxtTests(unittest.TestCase):
    def test_paragraphs_are_separated_by_a_blank_line(self):
        _, _, paragraphs = pipeline(
            [
                Cue(0, 2, ["First sentence."]),
                Cue(20, 22, ["Later sentence."]),
            ]
        )
        self.assertEqual(render_txt(paragraphs), "First sentence.\n\nLater sentence.\n")

    def test_wraps_at_width(self):
        _, _, paragraphs = pipeline([Cue(0, 5, ["one two three four five six seven eight"])])
        out = render_txt(paragraphs, width=20)
        self.assertTrue(all(len(line) <= 20 for line in out.splitlines()))

    def test_empty(self):
        self.assertEqual(render_txt([]), "")


class MarkdownTests(unittest.TestCase):
    def test_heading_and_timestamps(self):
        _, _, paragraphs = pipeline(
            [
                Cue(1, 3, ["Hello there."]),
                Cue(70, 72, ["Much later."]),
            ]
        )
        out = render_markdown(paragraphs, title="Talk")
        self.assertTrue(out.startswith("# Talk\n"))
        self.assertIn("**[00:01]** Hello there.", out)
        self.assertIn("**[01:10]** Much later.", out)

    def test_force_hours_in_clock(self):
        _, _, paragraphs = pipeline([Cue(5, 6, ["Hi."])])
        out = render_markdown(paragraphs, title="T", force_hours=True)
        self.assertIn("**[0:00:05]** Hi.", out)


class SrtTests(unittest.TestCase):
    def test_numbers_cues_and_keeps_time(self):
        _, sentences, _ = pipeline([Cue(1.5, 3.0, ["One sentence. Two sentences."])])
        out = render_srt(sentences)
        blocks = out.strip().split("\n\n")
        self.assertEqual(len(blocks), 2)
        self.assertTrue(blocks[0].startswith("1\n00:00:01,500 --> "))
        self.assertTrue(blocks[1].startswith("2\n"))
        self.assertIn("00:00:03,000", blocks[1])

    def test_wraps_long_cues(self):
        _, sentences, _ = pipeline(
            [Cue(0, 4, ["This is a long subtitle line that should be wrapped for reading."])]
        )
        out = render_srt(sentences, max_chars=30)
        body = out.splitlines()[2:]
        self.assertGreater(len(body), 1)
        self.assertTrue(all(len(line) <= 30 for line in body))

    def test_empty(self):
        self.assertEqual(render_srt([]), "")


class SpeakerRenderTests(unittest.TestCase):
    def paragraphs(self):
        cues = [
            Cue(0, 2, ["Hello there."], speaker="Anna"),
            Cue(2, 4, ["Hi Anna."], speaker="Ben"),
        ]
        stats = CleanStats()
        sentences = to_sentences(dedupe(cues, stats))
        return group_paragraphs(sentences, max_gap=30, max_sentences=10)

    def test_txt_prefixes_the_speaker(self):
        self.assertEqual(render_txt(self.paragraphs()), "Anna: Hello there.\n\nBen: Hi Anna.\n")

    def test_markdown_keeps_the_timestamp(self):
        body = render_markdown(self.paragraphs(), title="Talk")
        self.assertIn("**[00:00]** **Anna:** Hello there.", body)
        self.assertIn("**[00:02]** **Ben:** Hi Anna.", body)

    def test_srt_prefixes_the_speaker(self):
        sentences = to_sentences(dedupe([Cue(0, 2, ["Hello there."], speaker="Anna")]))
        self.assertIn("Anna: Hello there.", render_srt(sentences))

    def test_speakers_can_be_turned_off(self):
        paragraphs = self.paragraphs()
        body = render_txt(paragraphs, speakers=False)
        self.assertNotIn("Anna:", body)
        self.assertEqual(body, "Hello there.\n\nHi Anna.\n")


class SummaryTests(unittest.TestCase):
    def test_reports_counts_and_reduction(self):
        stats, sentences, paragraphs = pipeline(
            [Cue(0, 2, ["[Music]"]), Cue(2, 4, ["Same."]), Cue(4, 6, ["Same."])]
        )
        out = render_summary(
            "0.1.0",
            ["talk.srt"],
            ["srt"],
            cues=3,
            span=5.0,
            stats=stats,
            sentences=len(sentences),
            paragraphs=len(paragraphs),
            output="out.md",
        )
        self.assertIn("srt-vtt-clean 0.1.0  talk.srt", out)
        self.assertIn("repeated", out)
        self.assertIn("noise tags    1 removed", out)
        self.assertIn("Wrote out.md", out)

    def test_lists_speakers(self):
        stats = CleanStats()
        stats.speakers = {"Anna", "Ben"}
        out = render_summary(
            "0.1.1",
            ["panel.vtt"],
            ["vtt"],
            cues=2,
            span=4.0,
            stats=stats,
            sentences=2,
            paragraphs=2,
            output=None,
        )
        self.assertIn("speakers", out)
        self.assertIn("2 (Anna, Ben)", out)

    def test_stdout_and_elapsed(self):
        stats = CleanStats()
        out = render_summary(
            "0.1.0",
            ["a.srt", "b.vtt"],
            ["srt", "vtt"],
            cues=0,
            span=0.0,
            stats=stats,
            sentences=0,
            paragraphs=0,
            output=None,
            elapsed=0.123,
        )
        self.assertIn("Wrote stdout", out)
        self.assertIn("2 sources", out)
        self.assertIn("SRT, VTT", out)


class SpanTests(unittest.TestCase):
    def test_span(self):
        _, sentences, _ = pipeline([Cue(1, 61, ["One."])])
        self.assertEqual(span_text(sentences), "00:01\u201301:01")
        self.assertEqual(span_text([]), "00:00")


if __name__ == "__main__":
    unittest.main()

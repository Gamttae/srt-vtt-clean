"""Tests for de-duplication, tag stripping, sentence and paragraph assembly."""

from __future__ import annotations

import unittest

from srt_vtt_clean.clean import (
    CleanStats,
    dedupe,
    group_paragraphs,
    strip_noise_tags,
    to_sentences,
)
from srt_vtt_clean.cues import Cue


def cue(start, end, *lines):
    return Cue(start, end, list(lines))


def text_of(segments):
    return " ".join(segment.text for segment in segments)


class TagTests(unittest.TestCase):
    def test_removes_bracketed_noise(self):
        for line in ("[Music]", "[Applause]", "(music)", "[Laughter]", "♪♪"):
            cleaned, removed = strip_noise_tags(line)
            self.assertEqual(cleaned, "", line)
            self.assertEqual(removed, 1, line)

    def test_removes_noise_inside_a_line(self):
        cleaned, removed = strip_noise_tags("[Music] So here we are.")
        self.assertEqual(cleaned, "So here we are.")
        self.assertEqual(removed, 1)

    def test_removes_korean_annotations(self):
        cleaned, removed = strip_noise_tags("[박수]")
        self.assertEqual((cleaned, removed), ("", 1))
        cleaned, removed = strip_noise_tags("[웃음소리]")
        self.assertEqual((cleaned, removed), ("", 1))

    def test_keeps_real_brackets(self):
        cleaned, removed = strip_noise_tags("See [Figure 2] for the layout.")
        self.assertEqual(cleaned, "See [Figure 2] for the layout.")
        self.assertEqual(removed, 0)

    def test_keeps_explicit_sound_annotations_when_asked(self):
        cues = [cue(0, 1, "[Music]", "Real words.")]
        segments = dedupe(cues, keep_tags=True)
        self.assertEqual(text_of(segments), "[Music] Real words.")


class DedupeTests(unittest.TestCase):
    def test_removes_repeated_cue(self):
        cues = [cue(0, 1, "Same line."), cue(1, 2, "Same line.")]
        stats = CleanStats()
        segments = dedupe(cues, stats)
        self.assertEqual(text_of(segments), "Same line.")
        self.assertEqual(stats.duplicate_lines, 1)

    def test_rolling_youtube_captions(self):
        cues = [
            cue(0.0, 2.1, "hello everyone"),
            cue(2.1, 2.2, "hello everyone"),
            cue(2.2, 4.6, "hello everyone", "today we're going to talk"),
            cue(4.6, 6.9, "today we're going to talk", "about build sizes"),
            cue(6.9, 9.0, "about build sizes", "and why they grow"),
        ]
        stats = CleanStats()
        segments = dedupe(cues, stats)
        self.assertEqual(
            text_of(segments),
            "hello everyone today we're going to talk about build sizes and why they grow",
        )
        self.assertGreater(stats.duplicate_lines, 0)

    def test_keeps_text_when_overlap_is_only_one_short_word(self):
        cues = [cue(0, 1, "That is the end."), cue(1.2, 2, "The next part starts here.")]
        segments = dedupe(cues)
        self.assertIn("The next part starts here.", text_of(segments))

    def test_keeps_repeated_sentence_after_punctuation(self):
        cues = [cue(0, 1, "Thank you."), cue(1.1, 2, "Thank you all so much.")]
        segments = dedupe(cues)
        self.assertEqual(text_of(segments), "Thank you. Thank you all so much.")

    def test_can_be_disabled(self):
        cues = [cue(0, 1, "Same line."), cue(1, 2, "Same line.")]
        segments = dedupe(cues, dedupe_lines=False)
        self.assertEqual(text_of(segments), "Same line. Same line.")

    def test_counts_characters(self):
        cues = [cue(0, 1, "[Music]", "Hi there.")]
        stats = CleanStats()
        dedupe(cues, stats)
        self.assertEqual(stats.tags_removed, 1)
        self.assertEqual(stats.characters_out, len("Hi there."))
        self.assertEqual(stats.words_out, 2)


class SentenceTests(unittest.TestCase):
    def test_splits_on_terminal_punctuation(self):
        segments = dedupe([cue(0, 4, "First one. Second one! Third one?")])
        sentences = to_sentences(segments)
        self.assertEqual([s.text for s in sentences], ["First one.", "Second one!", "Third one?"])

    def test_does_not_split_abbreviations_or_decimals(self):
        segments = dedupe([cue(0, 4, "Dr. Lee shipped version 2.5 of the tool to Mr. Park.")])
        sentences = to_sentences(segments)
        self.assertEqual(len(sentences), 1)

    def test_shares_time_across_sentences(self):
        segments = dedupe([cue(10, 20, "Short. A much longer sentence follows here.")])
        sentences = to_sentences(segments)
        self.assertEqual(sentences[0].start, 10)
        self.assertAlmostEqual(sentences[-1].end, 20)
        self.assertLess(sentences[0].end, sentences[1].end)

    def test_keeps_unpunctuated_tail(self):
        sentences = to_sentences(dedupe([cue(0, 2, "no punctuation at all")]))
        self.assertEqual(sentences[0].text, "no punctuation at all")

    def test_korean_sentence_endings(self):
        segments = dedupe([cue(0, 4, "안녕하세요. 오늘은 빌드 크기 이야기입니다.")])
        sentences = to_sentences(segments)
        self.assertEqual(len(sentences), 2)


class ParagraphTests(unittest.TestCase):
    def test_breaks_on_long_pause(self):
        sentences = to_sentences(
            dedupe(
                [
                    cue(0, 2, "First sentence."),
                    cue(2, 3.5, "Second sentence."),
                    cue(9, 11, "After a pause."),
                ]
            )
        )
        paragraphs = group_paragraphs(sentences, max_gap=2.0, max_sentences=10)
        self.assertEqual(len(paragraphs), 2)
        self.assertEqual(paragraphs[1].text, "After a pause.")

    def test_breaks_on_length(self):
        sentences = to_sentences(
            dedupe(
                [
                    cue(0, 1, "One."),
                    cue(1, 2, "Two."),
                    cue(2, 3, "Three."),
                ]
            )
        )
        paragraphs = group_paragraphs(sentences, max_gap=5.0, max_sentences=2)
        self.assertEqual([p.text for p in paragraphs], ["One. Two.", "Three."])

    def test_empty_input(self):
        self.assertEqual(group_paragraphs([]), [])


if __name__ == "__main__":
    unittest.main()

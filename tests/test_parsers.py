"""Tests for the SRT and WebVTT readers."""

from __future__ import annotations

import unittest

from srt_vtt_clean.cues import format_clock, format_srt_time, parse_timestamp
from srt_vtt_clean.parsers import detect_format, parse, parse_srt, parse_vtt

SRT = """1
00:00:01,000 --> 00:00:03,500
Hello there.

2
00:00:04,000 --> 00:00:06,000
This is a test.
Second line.

3
00:00:07,250 --> 00:00:09,000
<i>Bye</i> &amp; thanks.
"""

VTT = """WEBVTT
Kind: captions
Language: en

NOTE This is a comment

cue-1
00:00:01.000 --> 00:00:03.000 align:start position:0%
Hello <c.yellow>everyone</c>

00:00:03.500 --> 00:00:05.000
<v Roger>Today</v> we talk &amp; <b>build</b>.

00:05.000 --> 00:07.000
Short form timestamp.
"""


class TimestampTests(unittest.TestCase):
    def test_parses_srt_and_vtt_forms(self):
        self.assertAlmostEqual(parse_timestamp("00:00:01,500"), 1.5)
        self.assertAlmostEqual(parse_timestamp("00:00:01.500"), 1.5)
        self.assertAlmostEqual(parse_timestamp("01:02:03,004"), 3723.004)
        self.assertAlmostEqual(parse_timestamp("02:03.250"), 123.25)

    def test_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_timestamp("soon")

    def test_formats(self):
        self.assertEqual(format_srt_time(3723.004), "01:02:03,004")
        self.assertEqual(format_srt_time(-4), "00:00:00,000")
        self.assertEqual(format_clock(63), "01:03")
        self.assertEqual(format_clock(3723), "1:02:03")


class SrtTests(unittest.TestCase):
    def test_parses_cues(self):
        cues = parse_srt(SRT)
        self.assertEqual(len(cues), 3)
        self.assertAlmostEqual(cues[0].start, 1.0)
        self.assertAlmostEqual(cues[0].end, 3.5)
        self.assertEqual(cues[1].lines, ["This is a test.", "Second line."])
        self.assertEqual(cues[0].index, "1")

    def test_strips_markup_and_entities(self):
        cues = parse_srt(SRT)
        self.assertEqual(cues[2].lines, ["Bye & thanks."])

    def test_handles_bom_and_crlf(self):
        text = "\ufeff" + SRT.replace("\n", "\r\n")
        cues = parse_srt(text)
        self.assertEqual(len(cues), 3)

    def test_skips_unreadable_blocks(self):
        text = "not a cue\n\n1\n00:00:02,000 --> 00:00:03,000\nkept\n"
        cues = parse_srt(text)
        self.assertEqual([cue.text for cue in cues], ["kept"])

    def test_accepts_dot_milliseconds(self):
        text = "1\n00:00:01.000 --> 00:00:02.000\ndot\n"
        self.assertAlmostEqual(parse_srt(text)[0].start, 1.0)


class VttTests(unittest.TestCase):
    def test_parses_header_notes_and_settings(self):
        cues = parse_vtt(VTT)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0].lines, ["Hello everyone"])
        self.assertEqual(cues[1].lines, ["Today we talk & build."])
        self.assertAlmostEqual(cues[2].start, 5.0)

    def test_rolling_caption_timestamp_tags(self):
        text = (
            "WEBVTT\n\n"
            "00:00:02.149 --> 00:00:02.159\n"
            "hello<00:00:02.239><c> everyone</c>\n\n"
            "00:00:02.159 --> 00:00:04.669\n"
            "hello everyone\ntoday we're going to talk\n"
        )
        cues = parse_vtt(text)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].lines, ["hello everyone"])
        self.assertEqual(cues[1].lines, ["hello everyone", "today we're going to talk"])

    def test_empty_cues_are_kept_without_lines(self):
        text = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\n\n"
        cues = parse_vtt(text)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].lines, [])

    def test_voice_spans_become_speakers(self):
        text = (
            "WEBVTT\n\n"
            "00:00:01.000 --> 00:00:02.000\n"
            "<v Anna>Hello there.\n\n"
            "00:00:02.000 --> 00:00:03.000\n"
            "<v.loud Ben>Hi Anna.\n"
        )
        cues = parse_vtt(text)
        self.assertEqual([cue.speaker for cue in cues], ["Anna", "Ben"])
        self.assertEqual(cues[0].lines, ["Hello there."])
        self.assertEqual(cues[1].lines, ["Hi Anna."])

    def test_two_voices_in_one_cue_are_split(self):
        text = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n<v Anna>Hello there.\n<v Ben>Hi Anna.\n"
        cues = parse_vtt(text)
        self.assertEqual([cue.speaker for cue in cues], ["Anna", "Ben"])
        self.assertEqual([cue.lines for cue in cues], [["Hello there."], ["Hi Anna."]])
        self.assertEqual(cues[0].start, cues[1].start)

    def test_cue_without_voice_has_no_speaker(self):
        self.assertIsNone(parse_vtt(VTT)[0].speaker)


class DetectionTests(unittest.TestCase):
    def test_vtt_signature_wins(self):
        self.assertEqual(detect_format("WEBVTT\n\n"), "vtt")
        self.assertEqual(detect_format(VTT), "vtt")

    def test_extension_wins(self):
        self.assertEqual(detect_format("1\n00:00:01,000 --> 00:00:02,000\na\n", "x.vtt"), "vtt")
        self.assertEqual(detect_format("WEBVTT\n", "x.srt"), "srt")

    def test_parse_dispatches(self):
        self.assertEqual(len(parse(VTT)), 3)
        self.assertEqual(len(parse(SRT, "a.srt")), 3)


if __name__ == "__main__":
    unittest.main()

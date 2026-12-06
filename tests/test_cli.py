"""End-to-end tests for the command line interface."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from srt_vtt_clean.cli import _load, main

SRT = """1
00:00:01,000 --> 00:00:03,000
[Music]

2
00:00:03,000 --> 00:00:05,000
hello everyone

3
00:00:05,000 --> 00:00:07,000
hello everyone
today we're going to talk

4
00:00:07,000 --> 00:00:09,000
today we're going to talk about build sizes
"""

VTT = """WEBVTT

00:00:01.000 --> 00:00:02.000
Second file starts here.
"""


def run(argv, stdin_bytes=None):
    out, err = io.StringIO(), io.StringIO()
    fake_stdin = None
    if stdin_bytes is not None:
        fake_stdin = types.SimpleNamespace(buffer=io.BytesIO(stdin_bytes))
    patch = (
        mock.patch.object(sys, "stdin", fake_stdin)
        if fake_stdin
        else mock.patch.object(sys, "stdin", sys.stdin)
    )
    with patch, redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.srt = os.path.join(self.tmp.name, "talk.srt")
        with open(self.srt, "w", encoding="utf-8") as handle:
            handle.write(SRT)

    def test_default_markdown_to_stdout(self):
        code, out, err = run([self.srt])
        self.assertEqual(code, 0)
        self.assertIn("# talk", out)
        self.assertIn("**[00:03]** hello everyone today we're going to talk", out)
        self.assertIn("about build sizes", out)
        self.assertIn("Wrote stdout", err)
        self.assertIn("repeated", err)

    def test_txt_format_to_file(self):
        target = os.path.join(self.tmp.name, "out.txt")
        code, out, err = run([self.srt, "-f", "txt", "-o", target])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        with open(target, encoding="utf-8") as handle:
            body = handle.read()
        self.assertNotIn("[Music]", body)
        self.assertEqual(body.count("hello everyone"), 1)
        self.assertIn(f"Wrote {target}", err)

    def test_srt_format(self):
        code, out, _ = run([self.srt, "--format", "srt", "--no-summary"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("1\n00:00:03,000 --> "))
        self.assertNotIn("[Music]", out)

    def test_keep_tags(self):
        target = os.path.join(self.tmp.name, "keep.txt")
        run([self.srt, "-f", "txt", "-o", target, "--keep-tags"])
        with open(target, encoding="utf-8") as handle:
            self.assertIn("[Music]", handle.read())

    def test_no_dedupe(self):
        _, out, _ = run([self.srt, "-f", "txt", "--no-dedupe", "--no-summary"])
        self.assertEqual(out.count("hello everyone"), 2)

    def test_reads_stdin(self):
        code, out, err = run(["-"], stdin_bytes=SRT.encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertIn("hello everyone", out)
        self.assertIn("stdin", err)

    def test_multiple_files_shift_later_timelines(self):
        vtt = os.path.join(self.tmp.name, "more.vtt")
        with open(vtt, "w", encoding="utf-8") as handle:
            handle.write(VTT)
        code, out, err = run([self.srt, vtt, "-f", "txt"])
        self.assertEqual(code, 0)
        self.assertIn("Second file starts here.", out)
        self.assertIn("2 sources", err)

    def test_missing_cues_fails_loudly(self):
        empty = os.path.join(self.tmp.name, "empty.srt")
        with open(empty, "w", encoding="utf-8") as handle:
            handle.write("nothing here\n")
        with self.assertRaises(SystemExit) as caught:
            run([empty])
        self.assertIn("no subtitle cues", str(caught.exception.code))

    def test_title_option(self):
        _, out, _ = run([self.srt, "--title", "Episode 12"])
        self.assertTrue(out.startswith("# Episode 12\n"))

    def test_max_gap_controls_paragraphs(self):
        spaced = os.path.join(self.tmp.name, "spaced.srt")
        with open(spaced, "w", encoding="utf-8") as handle:
            handle.write(
                "1\n00:00:01,000 --> 00:00:02,000\nFirst part.\n\n"
                "2\n00:00:20,000 --> 00:00:22,000\nSecond part.\n"
            )
        _, wide, _ = run([spaced, "-f", "txt", "--max-gap", "30", "--no-summary"])
        _, narrow, _ = run([spaced, "-f", "txt", "--max-gap", "1", "--no-summary"])
        self.assertEqual(wide, "First part. Second part.\n")
        self.assertEqual(narrow, "First part.\n\nSecond part.\n")

    def test_speakers_are_written_and_can_be_dropped(self):
        vtt = os.path.join(self.tmp.name, "panel.vtt")
        with open(vtt, "w", encoding="utf-8") as handle:
            handle.write(
                "WEBVTT\n\n"
                "00:00:01.000 --> 00:00:03.000\n<v Anna>Hello there.\n\n"
                "00:00:03.000 --> 00:00:05.000\n<v Ben>Hi Anna.\n"
            )
        code, out, err = run([vtt, "-f", "txt", "--no-summary"])
        self.assertEqual(code, 0)
        self.assertIn("Anna: Hello there.", out)
        self.assertIn("Ben: Hi Anna.", out)

        _, plain, _ = run([vtt, "-f", "txt", "--no-speakers", "--no-summary"])
        self.assertNotIn("Anna:", plain)

        _, _, err = run([vtt, "-f", "txt"])
        self.assertIn("speakers", err)
        self.assertIn("Anna, Ben", err)


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    @staticmethod
    def srt(*cues):
        blocks = []
        for index, (start, end, text) in enumerate(cues, 1):
            blocks.append(f"{index}\n{start} --> {end}\n{text}")
        return "\n\n".join(blocks) + "\n"

    def test_a_file_that_restarts_at_zero_is_appended(self):
        first = self.write("a.srt", self.srt(("00:00:00,000", "00:00:02,000", "one")))
        second = self.write("b.srt", self.srt(("00:00:00,000", "00:00:01,000", "two")))
        cues, _, _, warnings = _load([first, second])
        self.assertEqual([cue.start for cue in cues], [0.0, 2.0])
        self.assertEqual([cue.text for cue in cues], ["one", "two"])
        self.assertEqual(warnings, [])

    def test_absolute_timestamps_are_kept(self):
        first = self.write("a.srt", self.srt(("00:00:00,000", "00:00:02,000", "one")))
        second = self.write("b.srt", self.srt(("00:00:05,000", "00:00:06,000", "two")))
        cues, _, _, warnings = _load([first, second])
        self.assertEqual([cue.start for cue in cues], [0.0, 5.0])
        self.assertEqual(warnings, [])

    def test_overlapping_file_is_shifted_and_warned(self):
        first = self.write("a.srt", self.srt(("00:00:00,000", "00:00:10,000", "one")))
        second = self.write("b.srt", self.srt(("00:00:08,000", "00:00:12,000", "two")))
        cues, _, _, warnings = _load([first, second])
        self.assertEqual([cue.start for cue in cues], [0.0, 10.0])
        self.assertTrue(any("overlap" in message for message in warnings))

    def test_inverted_cue_is_extended(self):
        path = self.write("bad.srt", self.srt(("00:00:05,000", "00:00:03,000", "backwards")))
        cues, _, _, warnings = _load([path])
        self.assertEqual(cues[0].start, 5.0)
        self.assertGreater(cues[0].end, cues[0].start)
        self.assertTrue(any("before their start" in message for message in warnings))

    def test_out_of_order_cues_are_sorted(self):
        path = self.write(
            "shuffled.srt",
            self.srt(
                ("00:00:10,000", "00:00:11,000", "later"),
                ("00:00:01,000", "00:00:02,000", "earlier"),
            ),
        )
        cues, _, _, warnings = _load([path])
        self.assertEqual([cue.text for cue in cues], ["earlier", "later"])
        self.assertTrue(any("out of order" in message for message in warnings))

    def test_cli_prints_the_warning(self):
        first = self.write("a.srt", self.srt(("00:00:00,000", "00:00:10,000", "one")))
        second = self.write("b.srt", self.srt(("00:00:08,000", "00:00:12,000", "two")))
        code, _, err = run([first, second, "-f", "txt", "--no-summary"])
        self.assertEqual(code, 0)
        self.assertIn("warning:", err)
        self.assertIn("overlap", err)


if __name__ == "__main__":
    unittest.main()

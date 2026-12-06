# srt-vtt-clean

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)

Turn Whisper output and YouTube auto-captions into transcripts you can actually read.

Auto-generated subtitles are not text. YouTube's rolling captions repeat the previous
line at the head of every cue, `[Music]` and `[Applause]` tags break sentences in half,
and Whisper gives you one line every three seconds with no paragraphs anywhere. This
tool removes the repeats, drops the noise tags, joins the fragments back into sentences
and paragraphs, keeps the `<v Speaker>` names from WebVTT interviews, and writes plain
text, timestamped Markdown, or a clean SRT. Korean transcripts without a single
punctuation mark still come out as sentences, from the verb endings and the pauses.

No dependencies. One file in, one file out.

```console
$ srt-vtt-clean lecture.vtt -o lecture.md
lecture.vtt
  1 source, 1,284 cues, 24:03 of audio, 0.03s

  format        VTT
  lines read    3,912
  repeated      1,712 lines removed (43.8%)
  noise tags    37 removed
  blank lines   214 dropped
  sentences     412
  paragraphs    96
  characters    58,349 -> 24,118  (-58.7%)
  words         4,208

Wrote lecture.md
```

## Why

Everything downstream of a transcript is easier when the transcript reads like writing:
summary, search, subtitles for a re-upload, a blog post, notes. Raw auto-captions have
the right words in the wrong shape — each cue overlaps the one before it, so naive
concatenation duplicates about half the text, and every cue becomes its own line.

Cleaning that up by hand is a regex session per file. This is that session, for every
file.

## Install

Not on PyPI yet, so install it from this repository:

```console
pip install git+https://github.com/Gamttae/srt-vtt-clean
```

Or run it from a checkout with no install step:

```console
git clone https://github.com/Gamttae/srt-vtt-clean
PYTHONPATH=srt-vtt-clean/src python -m srt_vtt_clean talk.srt
```

Requires Python 3.9 or newer. No third-party packages.

## Usage

```console
srt-vtt-clean [FILE ...] [options]
```

`FILE` may be `.srt` or `.vtt`, in any language and in UTF-8, UTF-16 or CP949
(Korean Windows) encoding. `-` reads standard input. With several files, they are
concatenated into one timeline: a file that restarts at 0:00 (one recording per file)
is shifted to follow the previous one, a file whose timestamps already lie later (the
whole video's clock) keeps them, and a file that overlaps the previous one is shifted
past its end with a warning instead of quietly stacking two clocks.

| Option | Default | Meaning |
| --- | --- | --- |
| `-f`, `--format {md,txt,srt}` | `md` | Output format. |
| `-o`, `--output FILE` | stdout | Write here instead of stdout. |
| `--keep-tags` | off | Keep `[Music]`, `[박수]`, `(applause)` and similar tags. |
| `--no-dedupe` | off | Keep repeated caption lines (only tags and blank lines are cleaned). |
| `--no-speakers` | off | Drop `<v Speaker>` labels instead of writing `Speaker:` in the output. |
| `--pause-split SEC` | `1.5` | A pause this long ends a sentence even without punctuation (`0` disables it). |
| `--max-gap SEC` | `2.0` | A pause longer than this starts a new paragraph. |
| `--max-sentences N` | `4` | Sentences per paragraph (`0` = one paragraph). |
| `--width N` | no wrap | Wrap txt/md paragraphs at N columns. |
| `--srt-width N` | `84` | Wrap each SRT cue at N columns. |
| `--title TEXT` | file name | Markdown heading. |
| `--no-summary` | off | Do not print the summary to stderr. |

The summary goes to **stderr**, so `srt-vtt-clean talk.vtt > talk.txt` gives you just
the text.

### Formats

`md` — timestamped Markdown, one paragraph per line, each marked with its start time:

```markdown
# demo.en

**[00:02]** everyone asks me how do you keep a unity build small so the first thing is textures and audio you cut what you never load

**[00:10]** that alone halves most builds numbers in the next video
```

When the source has a WebVTT voice, the speaker is bold right after the timestamp:
`**[00:01]** **Anna:** Welcome to the panel.`

`txt` — plain paragraphs separated by a blank line:

```text
everyone asks me how do you keep a unity build small so the first thing is textures and audio you cut what you never load

that alone halves most builds numbers in the next video
```

With a WebVTT voice, the speaker leads the paragraph:

```text
Anna: Welcome to the panel. Today we talk about canvas DPI.

Ben: Thanks Anna. The first thing is the backing store.
```

`srt` — a clean subtitle file: one cue per sentence, no duplicated lines, no tags,
timings still matching the original audio.

```srt
1
00:00:02,149 --> 00:00:02,159
everyone asks me

2
00:00:02,159 --> 00:00:04,669
how do you keep a unity build small
```

### Examples

Korean lecture captions rarely contain a single `.` or `?`. Whisper still puts several sentences in one cue,
so the ending heuristic and the pauses do the splitting:

```console
$ cat 강의.srt                      # before: run-on cues, no punctuation
1
00:00:00,000 --> 00:00:04,800
오늘은 운영체제의 스케줄링에 대해 이야기하겠습니다 먼저 프로세스와 스레드의 차이부터 봅시다

2
00:00:07,800 --> 00:00:12,800
프로세스는 독립된 메모리 공간을 가집니다 스레드는 같은 주소 공간을 공유하죠

$ srt-vtt-clean 강의.srt -f srt    # after: one sentence per cue, times re-sliced
1
00:00:00,000 --> 00:00:02,645
오늘은 운영체제의 스케줄링에 대해 이야기하겠습니다

2
00:00:02,645 --> 00:00:04,800
먼저 프로세스와 스레드의 차이부터 봅시다

3
00:00:07,800 --> 00:00:10,483
프로세스는 독립된 메모리 공간을 가집니다

4
00:00:10,483 --> 00:00:12,800
스레드는 같은 주소 공간을 공유하죠
```

With `-f txt`, the 3-second silence between the two topics also starts a new paragraph
(`오늘은 … 봅시다` / `프로세스는 … 공유하죠`).

```console
# Readable notes from a YouTube auto-caption file
srt-vtt-clean "how it's made.en.vtt" --title "How it's made" -o notes.md

# Whisper Korean lecture, one paragraph per topic, wrapped at 90 columns
srt-vtt-clean 강의.srt -f txt --width 90 --max-gap 3 -o 강의.txt

# Interview recorded as separate parts, with two speakers
srt-vtt-clean part1.vtt part2.vtt -f md -o interview.md

# Clean subtitles to re-upload, keeping the original timeline
srt-vtt-clean raw.srt -f srt -o clean.srt

# Straight from Whisper, no manual step in between
whisper talk.wav --model small --output_format srt && srt-vtt-clean talk.srt -o talk.md

# Read a downloaded YouTube auto-caption file from stdin
cat captions.en.vtt | srt-vtt-clean - -f txt
```

## What it does

1. **Parse.** SRT blocks with indexes, WebVTT with `NOTE`, `STYLE` and cue settings,
   `<c>`, `<v Speaker>` and inline `<00:00:01.000>` tags, HTML entities, BOM, CRLF,
   `MM:SS.mmm` timestamps. A `<v Anna>` voice becomes the cue's speaker; a cue that
   carries two voices is split into two cues with the same timing.
2. **Strip noise tags.** Bracketed annotations that only describe sound — `[Music]`,
   `[Applause]`, `[웃음소리]`, `(music)` — are removed with their whole line if nothing
   else is left. Text that merely contains brackets, such as `See [Figure 2]`, is kept.
3. **De-duplicate.** Each new line is matched against the end of the text built so far.
   The longest shared run of words is dropped, so a cue that repeats the previous one
   (YouTube) or the previous one plus a few new words (rolling captions) contributes only
   the new words. Whole repeated cues disappear. A one-word match is ignored right after
   a sentence ends, so `Thank you.` followed by `Thank you all so much.` keeps both. A
   speaker change stops the matching, so the same words from two people stay two turns.
4. **Sentences.** Text is split on `.`, `!`, `?`, `…`, `。`, `！`, `？` while respecting
   abbreviations (`Dr.`, `e.g.`, `Mr.`) and decimals. Cues are first joined until a
   sentence ends or a pause of `--pause-split` seconds or more interrupts, so a sentence
   may span several short cues. When there is no punctuation at all — the normal
   Whisper Korean case — a Korean verb ending (`-니다`, `-습니다`, `-요`, `-죠`, `-까`,
   `-네`, `-군요`, …) after at least three words and twelve characters also ends the
   sentence. Each sentence inherits a slice of the time it covers, proportional to its
   length.
5. **Paragraphs.** A pause longer than `--max-gap`, `--max-sentences` sentences, or a
   change of speaker starts a new paragraph.

## Python

```python
from srt_vtt_clean.clean import dedupe, group_paragraphs, to_sentences
from srt_vtt_clean.parsers import parse
from srt_vtt_clean.render import render_markdown

cues = parse(open("talk.vtt", encoding="utf-8").read(), "talk.vtt")
segments = dedupe(cues)
sentences = to_sentences(segments, pause_split=1.5)
paragraphs = group_paragraphs(sentences, max_gap=2.0, max_sentences=4)
print(render_markdown(paragraphs, title="talk"))
```

`Paragraph.speaker`, `Sentence.speaker` and `CleanStats.speakers` carry the WebVTT
voice names; pass `speakers=False` to the renderers to leave them out.

## Limits

- De-duplication is word based. A caption that is rewritten rather than repeated (some
  live translators) is kept as written; run with `--no-dedupe` if you see it eating
  words.
- Korean sentence detection is a heuristic: an ending after a short fragment or inside
  a listed noun (`필요`, `중요`) is not treated as a sentence end, and a sentence that
  ends in a form outside the list joins the next one. Pauses do the rest of the work;
  `--pause-split` tunes how much silence counts.
- Quoted and mid-sentence endings still look final to the list: `"괜찮습니다" 라고
  말했습니다` splits after the quote, and `이게 문제입니다 그래서` splits before `그래서`.
  The splitter never parses quotation or clause structure, so a cut can land one word
  early; there is no switch to turn the ending heuristic off, so read quoted speech and
  adjust `--pause-split` / `--max-sentences` when the paragraphs come out wrong.
- Times are re-sliced between sentences, not re-aligned to the audio. Overlapping or
  reversed timestamps are repaired (a cue gets 0.5s, out-of-order cues are sorted) and
  reported on stderr rather than passed through silently.

## License

MIT — see [LICENSE](LICENSE).

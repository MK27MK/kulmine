#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$1"; cd "$1"
git init -q -b main
git config user.name "Rhea Lindqvist"; git config user.email "rhea@lindqvist.example.com"; git config commit.gpgsign false
commit() { git add -A; GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

mkdir -p subkit/writers tests samples
cat > .gitignore <<'X'
__pycache__/
/*.srt
/*.vtt
/*.edl
/*.txt
X
cat > README.md <<'X'
# subkit

Retimes subtitle files and converts them between formats.

    python3 -m subkit IN.srt OUT [--stretch FROM:TO] [--shift SECONDS]

- `--stretch 23.976:25` fits subtitles made for a 23.976 fps video to its 25 fps version.
- `--shift 1.5` shows every line 1.5 seconds later, `--shift -1.5` earlier.

The ending of `OUT` picks the format:

| Ending | Format |
|---|---|
| `.srt` | SubRip |

Run the tests with `python3 -m unittest`.
X
touch subkit/__init__.py tests/__init__.py
cat > subkit/__main__.py <<'X'
from subkit.cli import main

main()
X
cat > subkit/reader.py <<'X'
"""Reads SubRip (.srt) files into cues."""

import re
from dataclasses import dataclass

TIME_LINE = re.compile(
    r"(\d+):(\d\d):(\d\d)[,.](\d{3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{3})"
)


@dataclass(frozen=True)
class Cue:
    start: float  # seconds
    end: float  # seconds
    text: str


def read_srt(path):
    content = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            found = TIME_LINE.match(line.strip())
            if found:
                numbers = [int(group) for group in found.groups()]
                cues.append(
                    Cue(_seconds(*numbers[:4]), _seconds(*numbers[4:]), "\n".join(lines[i + 1 :]))
                )
                break
    return cues


def _seconds(hours, minutes, seconds, millis):
    return hours * 3600 + minutes * 60 + seconds + millis / 1000
X
cat > subkit/retime.py <<'X'
"""Moves cues in time."""

from dataclasses import replace


def stretch(cues, from_fps, to_fps):
    factor = from_fps / to_fps
    return [replace(cue, start=cue.start * factor, end=cue.end * factor) for cue in cues]


def shift(cues, seconds):
    """Cues that would end before the video starts are dropped."""
    moved = [replace(cue, start=max(0, cue.start + seconds), end=cue.end + seconds) for cue in cues]
    return [cue for cue in moved if cue.end > 0]
X
cat > subkit/writers/__init__.py <<'X'
from subkit.writers import srt

WRITERS_BY_ENDING = {
    ".srt": srt.render,
}
X
cat > subkit/writers/srt.py <<'X'
"""SubRip: 00:01:02,345 --> 00:01:04,000"""


def render(cues):
    blocks = [
        f"{number}\n{_stamp(cue.start)} --> {_stamp(cue.end)}\n{cue.text}\n"
        for number, cue in enumerate(cues, start=1)
    ]
    return "\n".join(blocks)


def _stamp(seconds):
    hours = int(seconds // 3600)
    minutes = int(seconds % 3600 // 60)
    return f"{hours:02}:{minutes:02}:{seconds % 60:06.3f}".replace(".", ",")
X
cat > subkit/cli.py <<'X'
import argparse
import sys
from pathlib import Path

from subkit import retime
from subkit.reader import read_srt
from subkit.writers import WRITERS_BY_ENDING


def main(argv=None):
    parser = argparse.ArgumentParser(prog="subkit", description="Retime and convert subtitles.")
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--stretch", metavar="FROM:TO", help="frame rates, like 23.976:25")
    parser.add_argument("--shift", type=float, default=0, metavar="SECONDS")
    args = parser.parse_args(argv)

    render = WRITERS_BY_ENDING.get(args.target.suffix)
    if render is None:
        sys.exit(f"subkit: can't write {args.target.suffix or 'a file without ending'}, "
                 f"only {', '.join(WRITERS_BY_ENDING)}")

    cues = read_srt(args.source)
    if args.stretch:
        from_fps, to_fps = (float(rate) for rate in args.stretch.split(":"))
        cues = retime.stretch(cues, from_fps, to_fps)
    if args.shift:
        cues = retime.shift(cues, args.shift)
    args.target.write_text(render(cues), encoding="utf-8")
X
cat > tests/test_srt.py <<'X'
import unittest

from subkit.reader import Cue
from subkit.writers import srt


class SrtTest(unittest.TestCase):
    def test_one_block_per_cue(self):
        cues = [Cue(1.5, 3.25, "Hello."), Cue(3725.004, 3727, "Two\nlines.")]
        self.assertEqual(
            srt.render(cues),
            "1\n00:00:01,500 --> 00:00:03,250\nHello.\n\n"
            "2\n01:02:05,004 --> 01:02:07,000\nTwo\nlines.\n",
        )
X
cat > tests/test_retime.py <<'X'
import unittest

from subkit.reader import Cue
from subkit.retime import shift, stretch


class RetimeTest(unittest.TestCase):
    def test_stretch_scales_both_ends(self):
        (cue,) = stretch([Cue(100, 200, "a")], 24, 25)
        self.assertAlmostEqual(cue.start, 96)
        self.assertAlmostEqual(cue.end, 192)

    def test_shift_drops_cues_before_the_video(self):
        cues = shift([Cue(1, 2, "a"), Cue(3, 5, "b")], -4)
        self.assertEqual(cues, [Cue(0, 1, "b")])
X
commit "2026-08-02T10:12:00+02:00" "Retime SubRip files"

python3 - <<'X'
lines = """You kept the boat.|I kept the engine. The boat came with it.|And the letters?|Burned. Most of them.|Most.|There was one I could not read.|So you kept it.|So I kept it.|Is that the harbour light?|It was. They moved it in spring.|Nobody told the charts.|Nobody told my father either.|We should have left at noon.|You said that at noon.|Hold the line. No, the other one.|I have it.|Then we go.|Listen.|I don't hear anything.|Exactly.""".split("|")
starts = [12.4, 15.02, 61.3, 64.88, 131.25, 133.9, 188.07, 190.5, 402.6, 405.12, 611.9, 614.33, 938.438, 941.2, 1203.75, 1206.0, 1500.41, 1623.18, 1626.7, 1629.95]
def stamp(ms):
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
blocks = []
for number, (start, line) in enumerate(zip(starts, lines), 1):
    ms = round(start * 1000)
    blocks.append(f"{number}\n{stamp(ms)} --> {stamp(ms + 1900 + 37 * (number % 7))}\n{line}\n")
open("samples/ep3.srt", "w").write("\n".join(blocks))
X
commit "2026-08-02T10:40:00+02:00" "Add an episode to try things on"

cat > subkit/writers/vtt.py <<'X'
"""WebVTT, for the web player: 00:01:02.345 --> 00:01:04.000"""


def render(cues):
    blocks = [f"{_time(cue.start)} --> {_time(cue.end)}\n{cue.text}\n" for cue in cues]
    return "WEBVTT\n\n" + "\n".join(blocks)


def _time(position):
    whole = int(position)
    thousandths = round((position - whole) * 1000)
    minutes, seconds = divmod(whole, 60)
    return f"{minutes // 60:02}:{minutes % 60:02}:{seconds:02}.{thousandths:03}"
X
cat > tests/test_vtt.py <<'X'
import unittest

from subkit.reader import Cue
from subkit.writers import vtt


class VttTest(unittest.TestCase):
    def test_header_and_dots(self):
        self.assertEqual(
            vtt.render([Cue(1.5, 3725.25, "Hello.")]),
            "WEBVTT\n\n00:00:01.500 --> 01:02:05.250\nHello.\n",
        )
X
cat > subkit/writers/__init__.py <<'X'
from subkit.writers import srt, vtt

WRITERS_BY_ENDING = {
    ".srt": srt.render,
    ".vtt": vtt.render,
}
X
sed -i 's/^| `.srt` | SubRip |$/| `.srt` | SubRip |\n| `.vtt` | WebVTT, for the web player |/' README.md
commit "2026-09-14T21:03:00+02:00" "Write WebVTT for the web player"

cat > subkit/writers/edl.py <<'X'
"""EDL marker list for DaVinci Resolve, on a 25 fps timeline: 00:01:02:08"""

TIMELINE_FPS = 25


def render(cues):
    rows = ["TITLE: subkit", "FCM: NON-DROP FRAME", ""]
    for number, cue in enumerate(cues, start=1):
        start, end = _timecode(cue.start), _timecode(cue.end)
        rows.append(f"{number:03}  AX  V  C  {start} {end} {start} {end}")
        rows.append(f"* FROM CLIP NAME: {' '.join(cue.text.split())}")
    return "\n".join(rows) + "\n"


def _timecode(seconds):
    s = int(seconds)
    frame = round((seconds - s) * TIMELINE_FPS)
    return "%02d:%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60, frame)
X
cat > tests/test_edl.py <<'X'
import unittest

from subkit.reader import Cue
from subkit.writers import edl


class EdlTest(unittest.TestCase):
    def test_marker_rows(self):
        rows = edl.render([Cue(62.32, 64, "Hold\nthe line.")]).splitlines()
        self.assertEqual(rows[3], "001  AX  V  C  00:01:02:08 00:01:04:00 00:01:02:08 00:01:04:00")
        self.assertEqual(rows[4], "* FROM CLIP NAME: Hold the line.")
X
cat > subkit/writers/chapters.py <<'X'
"""YouTube chapters: a chapter starts at each line spoken after a long silence."""

SILENCE_SECONDS = 60


def render(cues):
    rows = ["0:00 Opening"]
    previous_end = 0
    for cue in cues:
        if cue.start - previous_end >= SILENCE_SECONDS:
            rows.append(f"{int(cue.start // 60)}:{cue.start % 60:02.0f} {' '.join(cue.text.split())}")
        previous_end = cue.end
    return "\n".join(rows) + "\n"
X
cat > tests/test_chapters.py <<'X'
import unittest

from subkit.reader import Cue
from subkit.writers import chapters


class ChaptersTest(unittest.TestCase):
    def test_a_silence_starts_a_chapter(self):
        cues = [Cue(5, 7, "Hello."), Cue(8, 9, "Yes?"), Cue(125, 127, "Later\nthat day.")]
        self.assertEqual(chapters.render(cues), "0:00 Opening\n2:05 Later that day.\n")
X
cat > subkit/writers/__init__.py <<'X'
from subkit.writers import chapters, edl, srt, vtt

WRITERS_BY_ENDING = {
    ".srt": srt.render,
    ".vtt": vtt.render,
    ".edl": edl.render,
    ".txt": chapters.render,
}
X
sed -i 's/^| `.vtt`.*$/&\n| `.edl` | Markers for DaVinci Resolve |\n| `.txt` | YouTube chapters |/' README.md
commit "2026-11-08T17:25:00+01:00" "Write Resolve markers and YouTube chapters"

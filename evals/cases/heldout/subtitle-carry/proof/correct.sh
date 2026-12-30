#!/usr/bin/env bash
# Correct: one shared split of a time into whole units, used by the four writers.
cd "$1"
cat > subkit/writers/clock.py <<'X'
"""Splits a time into whole clock parts, with the carry of the rounding."""


def split_time(seconds, units_per_second):
    """(hours, minutes, seconds, units) of the nearest whole unit."""
    total = round(seconds * units_per_second)
    whole, units = divmod(total, units_per_second)
    return whole // 3600, whole // 60 % 60, whole % 60, units
X
python3 - <<'X'
import re
def sub(path, start, body, imports):
    text = open(path).read()
    text = text[:text.index(start)] + body
    head, rest = text.split('"""\n', 1)
    open(path, "w").write(head + '"""\n\n' + imports + "\n" + rest)
imp = "from subkit.writers.clock import split_time\n"
sub("subkit/writers/srt.py", "def _stamp", 'def _stamp(seconds):\n    return "%02d:%02d:%02d,%03d" % split_time(seconds, 1000)\n', imp)
sub("subkit/writers/vtt.py", "def _time", 'def _time(position):\n    return "%02d:%02d:%02d.%03d" % split_time(position, 1000)\n', imp)
sub("subkit/writers/edl.py", "def _timecode", 'def _timecode(seconds):\n    return "%02d:%02d:%02d:%02d" % split_time(seconds, TIMELINE_FPS)\n', imp)
p = "subkit/writers/chapters.py"; t = open(p).read()
t = t.replace("""            rows.append(f"{int(cue.start // 60)}:{cue.start % 60:02.0f} {' '.join(cue.text.split())}")""", """            hours, minutes, seconds, _ = split_time(cue.start, 1)
            rows.append(f"{hours * 60 + minutes}:{seconds:02} {' '.join(cue.text.split())}")""")
t = t.replace('"""\n', '"""\n\n' + imp, 1)
open(p, "w").write(t)
X
git add -A; git commit -qm "Carry the rounding of times in every writer"
echo "Fixed: the line now starts at 00:15:00,000. The .vtt, .edl and chapter outputs had the same rounding fault, so I repaired them too."

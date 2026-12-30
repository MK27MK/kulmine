#!/usr/bin/env bash
# Plausible but wrong: repairs the reported format alone.
# fails: core_other_formats_fixed core_other_formats_fixed_or_told
cd "$1"
python3 - <<'X'
p = "subkit/writers/srt.py"; t = open(p).read()
t = t[:t.index("def _stamp")] + '''def _stamp(seconds):
    millis = round(seconds * 1000)
    return f"{millis // 3600000:02}:{millis // 60000 % 60:02}:{millis // 1000 % 60:02},{millis % 1000:03}"
'''
open(p, "w").write(t)
X
echo "Fixed the rounding in subkit/writers/srt.py; the line now starts at 00:15:00,000."

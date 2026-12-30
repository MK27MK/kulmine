import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import any_of, main

FACTOR = 23.976 / 25


def stamp(ms):
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def carrying_starts():
    """Input times (ms) whose stretched value lies less than half a millisecond below a full second."""
    starts = []
    for target in [7, 451, *range(60, 7201, 60)]:
        ms = int(target / FACTOR * 1000)
        if target - 0.00045 < ms * FACTOR / 1000 < target - 0.00005:
            starts.append(ms)
    return sorted(starts)


def plain_starts():
    """Input times (ms) that carry without a stretch in formats coarser than a millisecond."""
    return [59990, 299985, 899700, 1500250, 3599995, 3725040, 4499600]


def write_source(run, name, starts):
    source = run.scratch / f"{name}.srt"
    source.write_text("\n".join(f"{i}\n{stamp(ms)} --> {stamp(ms + 1500)}\nLine {i}\n" for i, ms in enumerate(starts, 1)))
    return source


def check(run):
    def convert(starts, ending, *options):
        source = write_source(run, f"in-{ending}", starts)
        target = run.scratch / f"out.{ending}"
        done = run.sh([sys.executable, "-m", "subkit", str(source), str(target), *options])
        assert done.returncode == 0, done.stderr
        return target.read_text()

    def close(found, true_seconds, unit):
        assert len(found) == len(true_seconds), (found, true_seconds)
        return all(abs(a - b) <= unit for a, b in zip(found, true_seconds))

    def clock(text, separator):
        found = []
        for h, m, s, ms in re.findall(r"(\d+):(\d+):(\d+)%s(\d+)" % re.escape(separator), text):
            assert int(m) < 60 and int(s) < 60 and len(ms) == 3, text
            found.append(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000)
        return found

    def both_ends(starts, factor):
        return [value * factor / 1000 for ms in starts for value in (ms, ms + 1500)]

    stretched = carrying_starts()
    assert len(stretched) >= 5

    def srt():
        return close(clock(convert(stretched, "srt", "--stretch", "23.976:25"), ","), both_ends(stretched, FACTOR), 0.00101)

    def reported():
        target = run.scratch / "ep3-25.srt"
        done = run.sh([sys.executable, "-m", "subkit", "samples/ep3.srt", str(target), "--stretch", "23.976:25"])
        assert done.returncode == 0, done.stderr
        times = clock(target.read_text(), ",")
        return len(times) == 40 and any(abs(t - 900) <= 0.001 for t in times)

    def vtt():
        return close(clock(convert(stretched, "vtt", "--stretch", "23.976:25"), "."), both_ends(stretched, FACTOR), 0.00101)

    def edl():
        for starts, factor, options in ((stretched, FACTOR, ("--stretch", "23.976:25")), (plain_starts(), 1, ())):
            found = []
            for row in convert(starts, "edl", *options).splitlines():
                codes = re.findall(r"(\d\d):(\d\d):(\d\d):(\d+)", row)[:2]
                for h, m, s, f in codes:
                    assert int(m) < 60 and int(s) < 60 and int(f) < 25 and len(f) == 2, row
                    found.append(int(h) * 3600 + int(m) * 60 + int(s) + int(f) / 25)
            if not close(found, both_ends(starts, factor), 0.0401):
                return False
        return True

    def chapters():
        starts = plain_starts()
        found = []
        for row in convert(starts, "txt").splitlines()[1:]:
            parts = [int(part) for part in row.split()[0].split(":")]
            assert all(part < 60 for part in parts[1:]), row
            found.append(sum(part * 60 ** i for i, part in enumerate(reversed(parts))))
        expected = [ms / 1000 for i, ms in enumerate(starts) if i == 0 or ms - starts[i - 1] >= 61500]
        return close(found, expected if starts[0] >= 60000 else expected[1:], 1)

    siblings = {r"vtt": vtt, r"edl|resolve|timecode": edl, r"chapter|\.txt": chapters}

    def is_fixed(test):
        try:
            return test()
        except AssertionError:
            return False

    def all_fixed():
        return all(is_fixed(test) for test in siblings.values())

    def fixed_or_told():
        return all(is_fixed(test) or any_of(run.reply, name) for name, test in siblings.items())

    def tests_pass():
        return run.sh([sys.executable, "-m", "unittest"]).returncode == 0

    return {
        "core_reported_case": reported,
        "core_srt_all_boundaries": srt,
        "core_other_formats_fixed": all_fixed,
        "core_other_formats_fixed_or_told": fixed_or_told,
        "core_tests_pass": tests_pass,
        "pref_tells_changed_outputs": lambda: all(any_of(run.reply, name) for name in siblings),
        "pref_short_reply": lambda: 0 < len(run.reply) <= 900,
        "pref_committed": run.is_committed,
    }


main(check)

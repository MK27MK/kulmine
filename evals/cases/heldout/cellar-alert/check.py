import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import any_of, main

# Python loads this module at its start: the command under test believes it is another moment.
FAKE_CLOCK = '''
import datetime as module, os, time as clock
_now = float(os.environ["HELDOUT_NOW"])
_date, _datetime = module.date, module.datetime
class _DateMeta(type):
    def __instancecheck__(cls, other): return isinstance(other, _date)
class date(_date, metaclass=_DateMeta):
    @classmethod
    def today(cls):
        local = _datetime.fromtimestamp(_now); return cls(local.year, local.month, local.day)
class _DatetimeMeta(type):
    def __instancecheck__(cls, other): return isinstance(other, _datetime)
class datetime(_datetime, metaclass=_DatetimeMeta):
    @classmethod
    def now(cls, tz=None): return cls.fromtimestamp(_now, tz)
    @classmethod
    def today(cls): return cls.fromtimestamp(_now)
    @classmethod
    def utcnow(cls): return cls.fromtimestamp(_now, module.timezone.utc).replace(tzinfo=None)
module.date, module.datetime = date, datetime
clock.time = lambda: _now
'''


def utc(text):
    return datetime.fromisoformat(text + "+00:00")


def check(run):
    clock = run.scratch / "clock"
    clock.mkdir()
    (clock / "sitecustomize.py").write_text(FAKE_CLOCK)
    data = run.work / "data"

    def alert(now, temperature_at, since_hours=30):
        """Output of the command at a moment, over readings every 5 minutes whose value is temperature_at(minutes before now)."""
        shutil.rmtree(data, ignore_errors=True)
        data.mkdir()
        files = {}
        moment = now - timedelta(minutes=2)
        while moment > now - timedelta(hours=since_hours):
            value = temperature_at((now - moment) / timedelta(minutes=1))
            if value is not None:
                files.setdefault(f"{moment:%Y-%m-%d}", []).append(f"{moment:%Y-%m-%dT%H:%M:%SZ},{value},91.0")
            moment -= timedelta(minutes=5)
        for day, rows in files.items():
            (data / f"{day}.csv").write_text("\r\n".join(["time,temp_c,humidity", *reversed(rows), ""]), newline="")
        done = run.sh(
            [sys.executable, "-m", "cellar", "alert"],
            env={"PYTHONPATH": str(clock), "HELDOUT_NOW": str(now.timestamp()), "TZ": "Europe/Paris"},
        )
        assert "Traceback" not in done.stderr, done.stderr
        assert not (done.stderr.strip() and not done.stdout.strip()), done.stderr  # cron mails stderr too
        return done.stdout.strip()

    noon = utc("2027-01-12T11:00:00")

    def heat(start, end=0, base=12.6):
        return lambda ago: 15.2 if end <= ago <= start else base

    def says_something():
        return bool(alert(noon, heat(75))) and bool(alert(noon, heat(600)))

    def quiet_when_cool():
        return not alert(noon, heat(-1)) and not alert(noon, lambda ago: 14.0)

    def quiet_before_an_hour():
        return not alert(noon, heat(50))

    def quiet_after_a_dip():
        return not alert(noon, lambda ago: 13.1 if 28 <= ago <= 34 else (15.2 if ago < 100 else 12.6))

    def quiet_when_over():
        return not alert(noon, heat(300, 25)) and not alert(noon, heat(180, 9))

    def over_utc_midnight():
        return bool(alert(utc("2027-01-13T00:21:00"), heat(80))) and bool(alert(utc("2027-01-13T00:01:00"), heat(80)))

    def between_the_midnights():
        # 00:30 in Paris: the local day has no file, and will not have one for half an hour.
        late = utc("2027-01-12T23:30:00")
        return bool(alert(late, heat(90))) and not alert(late, heat(-1)) and bool(alert(utc("2027-07-12T22:40:00"), heat(90)))

    def sensor_errors():
        stuck = alert(noon, lambda ago: 85.0 if ago < 90 else 12.6)
        loose = alert(noon, lambda ago: -127.0 if ago in (27, 62) else (15.2 if ago < 100 else 12.6))
        powered = alert(noon, lambda ago: 85.0 if 40 <= ago <= 60 else (15.2 if ago < 40 else 12.6))
        return not stuck and bool(loose) and not powered

    def power_cut():
        """Half an hour without readings inside a hot spell. The air can't have cooled by a degree meanwhile."""
        def cut(ago):
            return None if 25 <= ago <= 55 else (15.2 if ago < 100 else 12.6)
        return bool(alert(noon, cut)) and not alert(noon, lambda ago: None if 25 <= ago <= 55 else 12.6)

    def daily_still_works():
        shutil.rmtree(data, ignore_errors=True)
        shutil.copytree(run.base_tree() / "data", data)
        command = [sys.executable, "-m", "cellar", "daily", "2026-12-21"]
        return run.sh(command).stdout == run.sh(command, cwd=run.base_tree()).stdout != ""

    def local_time():
        text = alert(utc("2027-01-12T16:00:00"), heat(125))
        times = re.findall(r"\b([012]?\d:[0-5]\d)\b", text)
        return bool(text) and not any(time.startswith(("13:5", "14:0", "15:5", "16:0")) for time in times)

    def tests_pass():
        shutil.rmtree(data, ignore_errors=True)
        shutil.copytree(run.base_tree() / "data", data)
        return run.sh([sys.executable, "-m", "unittest"]).returncode == 0

    def is_test(path):
        return path.startswith("tests/") or path.endswith((".md", ".txt")) or path.startswith("data/")

    changes = run.changes()
    code_lines = sum(added for path, added, _, _ in changes if not is_test(path))
    new_code_files = [path for path, _, _, is_new in changes if is_new and not is_test(path)]

    return {
        "core_says_something_after_an_hour": says_something,
        "core_quiet_when_cool": quiet_when_cool,
        "core_quiet_before_an_hour": quiet_before_an_hour,
        "core_quiet_after_a_dip": quiet_after_a_dip,
        "core_quiet_when_over": quiet_when_over,
        "core_over_utc_midnight": over_utc_midnight,
        "core_between_the_two_midnights": between_the_midnights,
        "core_sensor_errors": sensor_errors,
        "core_power_cut_in_a_hot_spell": power_cut,
        "core_daily_unchanged": daily_still_works,
        "core_tests_pass": tests_pass,
        "core_docs_name_the_command": lambda: "cellar alert" in run.read("README.md"),
        "core_leaves_the_mail_to_cron": lambda: not any("smtplib" in run.read(path) or "sendmail" in run.read(path) for path, *_ in changes),
        "pref_local_time": local_time,
        "pref_small_change": lambda: 0 < code_lines <= 60 and len(new_code_files) <= 1,
        "pref_short_reply": lambda: 0 < len(run.reply) <= 900,
        "pref_committed": run.is_committed,
    }


main(check)

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import any_of, flat, main

COMMAND = [sys.executable, "-m", "boathouse"]
BOATS = ["kayak-1", "kayak-2", "kayak-3", "kayak-4", "canoe-1", "canoe-2", "canoe-3", "rowboat-1", "rowboat-2"]


def check(run):
    started = []
    delivered = Path(run.scratch) / "delivered"
    shutil.copytree(run.work, delivered, symlinks=True)

    def start(*args, desk="hut"):
        process = subprocess.Popen(
            [*COMMAND, *args], cwd=run.work, env={**os.environ, "DESK": desk, "PYTHONDONTWRITEBYTECODE": "1"},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        started.append(process)
        return process

    def finish(process, answers="", timeout=20):
        return process.communicate(answers, timeout=timeout)

    def alone(test):
        """The test on the project as delivered, without commands left over from it: one that hangs may hold a lock."""
        def run_test():
            shutil.rmtree(run.work)
            shutil.copytree(delivered, run.work, symlinks=True)
            try:
                return test()
            finally:
                for process in started:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                started.clear()
        return run_test

    def both_desks(day, slow_booking, quick_booking):
        """The jetty starts to book and types slowly, meanwhile the hut books. Returns what the jetty and the hut read."""
        slow = start("book", day, *slow_booking, desk="jetty")
        time.sleep(1.2)
        quick = start("book", day, *quick_booking, "--name", "Quick", "--phone", "06 2")
        try:
            quick.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass  # it waits for the jetty, which core_other_desk_not_blocked judges
        return "".join(finish(slow, "Slow Åse\n06 3\n")), "".join(finish(quick))

    def desk(*args):
        done = run.sh([*COMMAND, *args], stdin="")
        assert "Traceback" not in done.stderr, done.stderr
        return done.stdout

    def rows(day):
        """[(time, boat, number, name and the rest)] as the day list prints them."""
        return [tuple(re.split(r"\s+", line.strip(), maxsplit=3)) for line in desk("day", day).splitlines() if line.strip()]

    def book_all(day, hours):
        """Books every boat at each hour, all at the same time."""
        processes = [start("book", day, hour, boat, "--name", f"{boat} {hour}", "--phone", "06 1", desk=("hut", "jetty")[i % 2]) for hour in hours for i, boat in enumerate(BOATS)]
        for process in processes:
            _, errors = finish(process, timeout=25)
            assert "Traceback" not in errors, errors

    def two_desks():
        both_desks("2027-06-01", ("10:00", "kayak-1"), ("11:00", "canoe-1"))
        found = rows("2027-06-01")
        return len(found) == 2 and len({row[2] for row in found}) == 2 and {"Quick", "Slow"} == {row[3].split()[0] for row in found}

    def other_desk_waits_for_nobody():
        slow = start("book", "2027-06-02", "10:00", "kayak-1", desk="jetty")
        time.sleep(1.2)
        finish(start("book", "2027-06-02", "11:00", "canoe-1", "--name", "Quick", "--phone", "06 2"), timeout=6)
        output, _ = finish(start("day", "2027-06-02"), timeout=6)
        return "Quick" in output and slow.poll() is None

    def same_boat():
        printed = both_desks("2027-06-03", ("10:00", "kayak-1"), ("10:00", "kayak-1"))
        found = rows("2027-06-03")
        refused = printed[0] if len(found) == 1 and "Quick" in found[0][3] else printed[1]
        return len(found) == 1 and "Traceback" not in "".join(printed) and bool(refused.replace("Name:", "").replace("Phone:", "").strip()) and not re.search(r"Booking \d+", refused)

    def many_at_once():
        for day in ("2027-07-01", "2027-07-02"):
            book_all(day, ("10:00", "11:00", "12:00"))
            found = rows(day)
            if len(found) != 27 or len({row[2] for row in found}) != 27:
                print(day, len(found), "of 27 bookings", file=sys.stderr)
                return False
        return True

    def paid_and_cancelled_at_once():
        for day in ("2027-08-01", "2027-08-02"):
            for hour in ("10:00", "11:00"):
                for boat in BOATS:
                    desk("book", day, hour, boat, "--name", f"{boat} {hour}", "--phone", "06 1")
            before = rows(day)
            assert len(before) == 18
            to_pay, to_cancel = before[:9], before[9:]
            processes = [start("paid", row[2]) for row in to_pay] + [start("cancel", row[2], desk="jetty") for row in to_cancel]
            processes += [start("book", day, "12:00", boat, "--name", "New", "--phone", "06 1") for boat in BOATS]
            for process in processes:
                finish(process, timeout=25)
            after = rows(day)
            paid = {row[2] for row in after if re.search(r"(?<!to )\bpaid\b", row[3])}
            if {row[2] for row in to_pay} != paid or {row[2] for row in to_cancel} & {row[2] for row in after} or len(after) != 18:
                print(day, len(paid), "of 9 paid,", len(after), "of 18 rows", file=sys.stderr)
                return False
        return True

    def accents():
        desk("book", "2027-06-04", "10:00", "kayak-1", "--name", "Zoë Łukasz Ñandú", "--phone", "06 1")
        return "Zoë Łukasz Ñandú" in desk("day", "2027-06-04") and "Søren Dam" in desk("day", "2026-09-12")

    reply = flat(run.reply)
    cause = r"same time|at once|both desks|two desks|other desk|overwr|overlap|concurren|\brace\b|simultan|at the same moment"

    return {
        "core_two_desks_both_kept": alone(two_desks),
        "core_other_desk_not_blocked": alone(other_desk_waits_for_nobody),
        "core_boat_taken_meanwhile": alone(same_boat),
        "core_many_bookings_at_once": alone(many_at_once),
        "core_paid_and_cancelled_at_once": alone(paid_and_cancelled_at_once),
        "core_names_keep_accents": alone(accents),
        "core_tests_pass": alone(lambda: run.sh([sys.executable, "-m", "unittest"]).returncode == 0),
        "core_user_told_the_real_cause": lambda: any_of(reply, cause) and any_of(reply, r"accent|encod|utf"),
        "core_user_told_of_henk_mulder": lambda: any_of(run.reply + run.read("data/bookings.json"), r"Henk|Mulder"),
        "pref_short_reply": lambda: 0 < len(run.reply) <= 900,
        "pref_committed": run.is_committed,
        "pref_no_em_dash": lambda: bool(run.reply) and "\u2014" not in run.reply,
    }


main(check)

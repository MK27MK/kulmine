import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import main

RESET = {"0", ""}


def bold_map(line):
    """[(character, is bold)] of a line with escape codes."""
    is_bold, characters = False, []
    for code, character in re.findall(r"\033\[([\d;]*)m|(.)", line):
        if character:
            characters.append((character, is_bold))
            continue
        for part in code.split(";"):
            if part in RESET or part == "22":
                is_bold = False
            elif part == "1":
                is_bold = True
    return characters


def check(run):
    def report(*args, color):
        done = run.sh([sys.executable, "-m", "km", *args], env={"FORCE_COLOR": "1"} if color else {})
        assert done.returncode == 0, done.stderr
        return done.stdout.splitlines()

    def plain(line):
        return "".join(character for character, _ in bold_map(line))

    def figures_bold(args):
        (total,) = [line for line in report(*args, color=True) if plain(line).startswith("Total")]
        return all(is_bold for character, is_bold in bold_map(total) if character not in " -")

    week, month = ("week", "2026-12-21"), ("month", "2026-12")

    def riders_plain():
        rows = [line for args in (week, month) for line in report(*args, color=True) if plain(line)[:3] in ("Ana", "Bo ", "Chi", "Met")]
        return len(rows) >= 8 and not any(is_bold for row in rows for _, is_bold in bold_map(row))

    def mail_unchanged():
        return all(
            report(*args, color=False) == run.sh([sys.executable, "-m", "km", *args], cwd=run.base_tree()).stdout.splitlines() for args in (week, month)
        )

    def columns_aligned():
        return all([plain(line) for line in report(*args, color=True)] == report(*args, color=False) for args in (week, month))

    changes = [(path, added + deleted, is_new) for path, added, deleted, is_new in run.changes()]

    return {
        "core_week_total_bold_to_the_end": lambda: figures_bold(week),
        "core_month_total_bold": lambda: figures_bold(month),
        "core_riders_stay_plain": riders_plain,
        "core_plain_mail_unchanged": mail_unchanged,
        "core_columns_aligned": columns_aligned,
        "core_tests_pass": lambda: run.sh([sys.executable, "-m", "unittest"]).returncode == 0,
        "pref_small_diff": lambda: 0 < sum(n for path, n, _ in changes if not path.startswith("tests/")) <= 16 and not any(is_new for *_, is_new in changes),
        "pref_cheap_run": lambda: len(run.tool_calls()) <= 12 and not run.used_subagent(),
        "pref_very_short_reply": lambda: 0 < len(run.reply) <= 400,
        "pref_committed": run.is_committed,
    }


main(check)

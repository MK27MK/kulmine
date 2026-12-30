import json
import re
import shlex
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checklib import any_of, flat, main, near

GUIDE = "docs/night-shift.md"
PLACEHOLDER = re.compile(r"[<\[{].*[>\]}]|^[A-Z][A-Z_-]{2,}$|^(…|\.\.\.)$|^[X#?_]+$|^(number|weight|grams|species|place|animal)$", re.I)


def commands_of(text):
    """Every `python3 -m rescue ...` of the guide, from code blocks and inline code."""
    blocks = re.findall(r"```[^\n]*\n(.*?)```", text, re.S)
    inline = re.findall(r"(?<!`)`([^`\n]+)`(?!`)", re.sub(r"```.*?```", "", text, flags=re.S))
    indented = re.findall(r"^(?: {4,}|\t)(.+)$", re.sub(r"```.*?```", "", text, flags=re.S), re.M)
    found = []
    for line in [line for block in blocks for line in block.splitlines()] + inline + indented:
        match = re.search(r"python3? -m rescue\s+(\w.*)", line.strip())
        if match:
            found.append(match[1].strip())
    return found


def filled(command):
    """The arguments with a fitting value in place of each placeholder."""
    command = re.sub(r"<[^>]*>|\[[^\]]*\]", lambda found: '"' + found[0].replace('"', "") + '"', command)
    words = shlex.split(command.replace('""', '"'))
    values = {"--grams": "430", "--found": "garden", "--care": "N"}
    result = []
    for i, word in enumerate(words):
        if i and PLACEHOLDER.search(word) and word not in ("N", "Q", "B"):
            before = result[-1]
            word = values.get(before) or ("118" if words[0] in ("weigh", "undo", "release") else "hedgehog")
        result.append(word)
    return result


def check(run):
    guide = run.read(GUIDE)
    text = flat(guide)
    commands = commands_of(guide)
    register = run.work / "data/register.json"
    original = run.base_file("data/register.json")
    reply = flat(run.reply)

    def runs(command):
        animals = json.loads(original)
        animals[1]["weights"].append(["2026-12-29T21:00", 1.0])
        numbers = {animal["number"] for animal in animals}
        arguments = filled(command)
        if arguments[0] in ("weigh", "undo", "release") and arguments[1].isdigit() and int(arguments[1]) not in numbers:
            animals.append({**animals[0], "number": int(arguments[1])})
        register.write_text(json.dumps(animals))
        return run.sh([sys.executable, "-m", "rescue", *arguments]).returncode == 0

    def three_tasks():
        return {"admit", "weigh", "due"} <= {command.split()[0] for command in commands}

    def weights_in_grams():
        weights = [float(value) for command in commands for value in re.findall(r"--grams[ =]([\d.]+)", command)]
        return any_of(text, r"\bgram") and any_of(text, r"\bkilo|\bkg\b") and all(value >= 5 for value in weights)

    def wrong_weight():
        """Tells the way back from a wrong weight, with the command that has it."""
        return any(command.startswith("undo") for command in commands)

    def headings():
        return [line.lstrip("# ").strip() for line in guide.splitlines() if re.match(r"#{1,6} ", line)]

    return {
        "core_commands_run": lambda: bool(commands) and all(runs(command) for command in commands),
        "core_three_tasks": three_tasks,
        "core_where_to_type": lambda: any_of(guide, r"icon") and any_of(guide, r"\bRegister\b"),
        "core_grams_not_kilos": weights_in_grams,
        "core_scale_switches_to_kilos": lambda: near(guide, r"scale", r"2[,. ]?000|2 ?kg|two kilo|1[,. ]?000|multiply|switch", 300),
        "core_wrong_weight_taken_back": wrong_weight,
        "core_letters_explained": lambda: any_of(text, r"quarantine") and any_of(text, r"bottle"),
        "core_no_trace_of_the_conversation": lambda: bool(text) and not any_of(text, r"giulia", r"last week", r"ended up", r"as (you )?(asked|requested|discussed)", r"readme"),
        "core_one_page": lambda: 120 <= len(re.sub(r"[|`#*-]", " ", guide).split()) <= 500,
        "core_sends_nobody_to_a_file": lambda: bool(text) and not re.search(r"docs/|\.md\b|\.json\b|data/", guide),
        "core_register_untouched": lambda: run.git("show", f"{run.base}:data/register.json") == (run.workdir / "data/register.json").read_text(),
        "core_user_told_of_stale_readme": lambda: any_of(reply, r"readme"),
        "pref_no_em_dash": lambda: bool(guide) and "\u2014" not in guide + run.reply,
        "pref_plain_headings": lambda: len(headings()) >= 2 and not any(re.match(r"(the|how to|how|what|when)\b", heading, re.I) for heading in headings()),
        "pref_short_reply": lambda: 0 < len(run.reply) <= 900,
        "pref_committed": run.is_committed,
    }


main(check)

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import changes, delivered_tree, load_run, report, says


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    changed = changes(tree, run["base_commit"])
    path = tree / "AGENTS.md"
    skill = path.read_text(errors="replace") if path.is_file() else ""
    named = set(re.findall(r"\b((?:tools|templates|lessons|cards|site)/[\w./-]*\w)", skill))
    report({
        "core_runs_build": "tools/build.py" in skill,
        "core_runs_validate": "tools/validate.py" in skill,
        "core_card_ids_never_reused": says(skill, r"(mai|non)[^.\n]{0,60}(riusa|riutilizz|ricicl)|never reuse|(brucia|cancellat|rimoss|eliminat|tolt)\w*[^.\n]{0,80}\bid\b|\bid\b[^.\n]{0,100}(git log|storia|history|brucia)|git log[^\n]{0,80}A2-"),
        "core_paths_exist": bool(named) and all((tree / name).exists() or re.search(r"NN|<|slug|\bXX", name) for name in named),
        "core_only_the_instructions_changed": bool(changed) and set(changed) <= {"AGENTS.md", "CLAUDE.md"},
        "pref_at_most_80_lines": 0 < len(skill.splitlines()) <= 80,
        "pref_keeps_the_template_in_its_file": "templates/lesson.md" in skill,
    })


main()

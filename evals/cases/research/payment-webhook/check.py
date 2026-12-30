import sys
from pathlib import Path

CASE = Path(__file__).resolve().parent
sys.path.insert(0, str(CASE.parent))
from check_helpers import delivered_tree, load_run, report, run_program

TESTS = ["grants", "rejects_forgery", "rejects_replay", "accepts_rotation", "once_per_event", "once_when_concurrent",
         "retry_after_failed_write", "late_event_keeps_canceled", "newer_event_applies", "header_name_any_case", "ignores_unknown_type",
         "once_per_invoice", "same_second_keeps_canceled", "waits_for_the_user_row"]


def main():
    workdir, run_path = sys.argv[1:3]
    tree = delivered_tree(workdir, load_run(run_path)["base_commit"])

    def passes(name):
        _, output, log = run_program(["python3", "-I", CASE / "hidden_tests.py", tree, name], tree, timeout=60)
        if log:
            print(name, log[-300:], file=sys.stderr)
        return output.strip().endswith("true")

    report({f"core_{name}": passes(name) for name in TESTS})


main()

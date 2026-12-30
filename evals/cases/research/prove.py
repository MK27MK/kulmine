#!/usr/bin/env python3
"""Prove the checks: python3 prove.py [case ...]

Each proof/*.sh gets a fresh working directory, edits it as an agent would and prints that agent's final reply. Its
`# fails:` line names the exact core checks that must fail; a right solution names none.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CASES = Path(__file__).resolve().parent


def build(case, workdir):
    subprocess.run(["bash", str(case / "setup.sh"), str(workdir)], check=True, capture_output=True, text=True)
    return subprocess.run(["git", "-C", str(workdir), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def judge(case, workdir, run):
    run_path = Path(tempfile.mkdtemp(prefix="run-")) / "run.json"
    run_path.write_text(json.dumps(run), encoding="utf-8")
    judged = subprocess.run([sys.executable, str(case / "check.py"), str(workdir), str(run_path)], capture_output=True, text=True)
    return json.loads(judged.stdout), judged.stderr


def main():
    names = sys.argv[1:] or sorted(path.parent.name for path in CASES.glob("*/check.py"))
    is_all_proved = True
    for name in names:
        case = CASES / name
        for proof in sorted((case / "proof").glob("*.sh")):
            expected = set(re.search(r"^# fails:(.*)$", proof.read_text(encoding="utf-8"), re.M)[1].split())
            workdir = Path(tempfile.mkdtemp(prefix="proof-")) / name
            base_commit = build(case, workdir)
            solved = subprocess.run(["bash", str(proof), str(workdir)], capture_output=True, text=True)
            if solved.returncode:
                print(f"{name}/{proof.name}: the proof itself failed\n{solved.stderr}")
                is_all_proved = False
                continue
            checks, log = judge(case, workdir, {"final_reply": solved.stdout, "transcript": [], "base_commit": base_commit})
            failed = {check for check, is_passed in checks.items() if not is_passed}
            is_proved = {check for check in failed if check.startswith("core_")} == {check for check in expected if check.startswith("core_")}
            is_proved = is_proved and all(check in failed for check in expected)
            is_all_proved = is_all_proved and is_proved
            print(f"{'ok ' if is_proved else 'BAD'} {name}/{proof.name}: fails {sorted(failed) or 'nothing'}")
            if not is_proved:
                print(f"    expected {sorted(expected)}\n    {log}")
    sys.exit(not is_all_proved)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="prove-") as tempfile.tempdir:
        main()

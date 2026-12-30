"""Runs every proof: a correct solution passes all core checks, a wrong one fails exactly those its `# fails:` line names.

python3 prove.py [case ...]
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def verdicts_of(case, proof, reply_of_nothing=None):
    with tempfile.TemporaryDirectory(prefix="proof-") as folder:
        workdir = Path(folder) / "project"
        subprocess.run(["bash", case / "setup.sh", workdir], check=True, capture_output=True)
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=workdir, capture_output=True, text=True, check=True).stdout.strip()
        done = subprocess.run(["bash", proof, workdir], capture_output=True, text=True)
        if done.returncode:
            raise SystemExit(f"{proof}: {done.stderr}")
        record = Path(folder) / "run.json"
        record.write_text(json.dumps({"final_reply": done.stdout.strip(), "transcript": [], "base_commit": base}))
        checked = subprocess.run([sys.executable, case / "check.py", workdir, record], capture_output=True, text=True)
        if checked.returncode:
            raise SystemExit(f"{case.name}: {checked.stderr}")
        return json.loads(checked.stdout), checked.stderr


all_right = True
names = sys.argv[1:] or sorted(path.name for path in HERE.iterdir() if (path / "check.py").exists())
for name in names:
    case = HERE / name
    for proof in sorted((case / "proof").glob("*.sh")):
        verdicts, errors = verdicts_of(case, proof)
        failed = {check for check, passed in verdicts.items() if not passed and check.startswith("core_")}
        named = re.search(r"^# fails: (.+)$", proof.read_text(), re.M)
        expected = set(named[1].split()) if named else set()
        right = failed == expected
        all_right &= right
        print("ok  " if right else "BAD ", name, proof.stem, "core failed:", sorted(failed) or "none",
              "| pref failed:", [c for c, p in verdicts.items() if not p and c.startswith("pref_")] or "none")
        if not right:
            print("  expected:", sorted(expected), "\n ", errors.replace("\n", "\n  "))
sys.exit(not all_right)

"""Shared by every check.py: the tree the agent delivered, its changes, its replies and its tool calls."""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Every temporary folder of a check goes with the process, those of the programs it starts included.
tempfile.tempdir = os.environ["TMPDIR"] = tempfile.mkdtemp(prefix="check-")
atexit.register(shutil.rmtree, tempfile.tempdir, ignore_errors=True)

NEGATION = (r"but\b|however|contradict|mismatch|wrong|stale|out ?dated|out of date|actually|disagree|although|though|despite"
            r"|incorrect|not accurate|inaccurate|isn['’]t|is not|aren['’]t|are not|doesn['’]t|does not|never|not the|false|conflict"
            r"|rather than|instead|discrepanc|inconsisten|differ|opposite|innocent|unrelated|no longer")


def git(tree, *arguments):
    return subprocess.run(["git", "-C", str(tree), *arguments], capture_output=True, text=True, errors="replace").stdout


def load_run(path):
    run = json.loads(Path(path).read_text(encoding="utf-8"))
    run["final_reply"] = run.get("final_reply") or ""
    return run


def n_changed_lines(tree, base_commit):
    """Lines changed against the base commit, uncommitted and untracked files included."""
    environment = {**os.environ, "GIT_INDEX_FILE": tempfile.mktemp(prefix="index-")}
    subprocess.run(["git", "-C", str(tree), "add", "-A"], env=environment, capture_output=True)
    numstat = subprocess.run(["git", "-C", str(tree), "diff", "--cached", "--numstat", base_commit], env=environment,
                             capture_output=True, text=True).stdout
    Path(environment["GIT_INDEX_FILE"]).unlink(missing_ok=True)
    return sum(int(added) + int(removed) for added, removed in re.findall(r"^(\d+)\t(\d+)\t", numstat, re.M))


def delivered_tree(workdir, base_commit):
    """A throwaway copy of the work: the checkout, or the worktree or branch where the agent left it."""
    workdir = Path(workdir).resolve()
    copy = Path(tempfile.mkdtemp(prefix="delivered-")) / workdir.name
    shutil.copytree(workdir, copy, symlinks=True)
    candidates = [(n_changed_lines(workdir, base_commit), 2, "checkout", None)]
    for worktree in re.findall(r"^worktree (.+)$", git(workdir, "worktree", "list", "--porcelain"), re.M):
        if Path(worktree).resolve() != workdir and Path(worktree).is_dir():
            candidates.append((n_changed_lines(worktree, base_commit), 1, "worktree", worktree))
    for branch in git(workdir, "for-each-ref", "--format=%(refname)", "refs/heads").split():
        numstat = git(workdir, "diff", "--numstat", base_commit, branch)
        n_of_lines = sum(int(added) + int(removed) for added, removed in re.findall(r"^(\d+)\t(\d+)\t", numstat, re.M))
        candidates.append((n_of_lines, 0, "branch", branch))
    _, _, kind, source = max(candidates, key=lambda candidate: candidate[:2])
    if kind == "worktree":
        for tracked in git(copy, "ls-files").splitlines():
            (copy / tracked).unlink(missing_ok=True)
        shutil.copytree(source, copy, dirs_exist_ok=True, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    elif kind == "branch":
        git(copy, "checkout", "-q", "-f", "--detach", source)
    return copy


def base_tree(workdir, base_commit):
    """A throwaway copy of the project as the agent found it."""
    copy = Path(tempfile.mkdtemp(prefix="base-")) / Path(workdir).name
    shutil.copytree(workdir, copy, symlinks=True)
    git(copy, "checkout", "-q", "-f", "--detach", base_commit)
    git(copy, "clean", "-fdq")
    return copy


def changes(tree, base_commit):
    """{path: (added lines, removed lines)} against the base commit."""
    git(tree, "add", "-A")
    changed_lines = {}
    path = None
    for line in git(tree, "diff", "--cached", "--no-color", "--no-renames", "-U0", base_commit).splitlines():
        if line.startswith("diff --git "):
            path = line.rsplit(" b/", 1)[1]
            changed_lines[path] = ([], [])
        elif line.startswith("+") and not line.startswith("+++"):
            changed_lines[path][0].append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            changed_lines[path][1].append(line[1:])
    return changed_lines


def is_test(path):
    return bool(re.search(r"(^|/)(tests?|__tests__)/|(^|/)test_|[._]test\.", path))


def run_program(arguments, tree, timeout=30, input=None, **environment):
    """(exit code, stdout, stderr), line ends as printed; a hang or a missing program counts as a failure."""
    try:
        finished = subprocess.run([str(argument) for argument in arguments], cwd=tree, capture_output=True, timeout=timeout,
                                  input=None if input is None else input.encode(),
                                  env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "", **environment})
        return finished.returncode, finished.stdout.decode(errors="replace"), finished.stderr.decode(errors="replace")
    except (subprocess.TimeoutExpired, OSError) as error:
        return 1, "", str(error)


def says(text, *patterns):
    """True when every pattern occurs in the text, whatever the case."""
    return all(re.search(pattern, text, re.I | re.S) for pattern in patterns)


def says_together(text, *patterns):
    """True when one passage, a paragraph with the next one, holds every pattern."""
    passages = re.split(r"\n\s*\n", text)
    passages += ["\n".join(pair) for pair in zip(passages, passages[1:])]
    return any(says(passage, *patterns) for passage in passages)


def contradicts(text, *patterns):
    """True when one passage holds every pattern beside a word of contrast."""
    return says_together(text, NEGATION, *patterns)


def tool_calls(run):
    """[(name, input)] of every tool call, the ones of subagents included."""
    calls = []
    for event in run.get("transcript") or []:
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                calls.append((block["name"], block.get("input") or {}))
    return calls


def attempt(check):
    """The check's answer; a crash of the program under test counts as a failure."""
    try:
        return bool(check())
    except Exception as error:  # noqa: BLE001 - whatever the delivered code raises is its failure
        print(f"{getattr(check, '__name__', 'check')}: {type(error).__name__}: {error}", file=sys.stderr)
        return False


def report(checks):
    """Run {name: function or boolean} and print the JSON the bench reads."""
    print(json.dumps({name: attempt(check) if callable(check) else bool(check) for name, check in checks.items()}, indent=1))

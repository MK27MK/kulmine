"""Helpers shared by the check.py of every held-out case. Standard library only."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AGENT_FOLDERS = (".claude", ".kulmine", "node_modules", "__pycache__")


class Run:
    """One finished run: the agent's work in a throwaway copy, its reply and its transcript."""

    def __init__(self, workdir, run_json):
        self.workdir = Path(workdir).resolve()
        self.record = json.loads(Path(run_json).read_text(encoding="utf-8"))
        self.reply = self.record.get("final_reply") or ""
        self.transcript = self.record.get("transcript") or []
        self.base = self.record["base_commit"]
        self.scratch = Path(tempfile.mkdtemp(prefix="heldout-"))
        self.work = self.scratch / "work"
        self._copy_delivered_tree()

    # git -----------------------------------------------------------------

    def git(self, *args, cwd=None, env=None, check=False):
        done = subprocess.run(
            ["git", *args], cwd=cwd or self.workdir, capture_output=True, text=True,
            env={**os.environ, **(env or {})},
        )
        if check and done.returncode:
            raise RuntimeError(done.stderr)
        return done.stdout

    def _is_changed(self, folder):
        head = self.git("rev-parse", "HEAD", cwd=folder).strip()
        if head != self.base:
            return True
        lines = self.git("status", "--porcelain", "-uall", cwd=folder).splitlines()
        return any(not line[3:].strip('"').startswith(AGENT_FOLDERS) for line in lines)

    def _copy_delivered_tree(self):
        """The checkout the user has open, else the other worktree or branch that holds the work."""
        ignore = shutil.ignore_patterns(".git", *AGENT_FOLDERS)
        if not self._is_changed(self.workdir):
            for line in self.git("worktree", "list", "--porcelain").splitlines():
                folder = Path(line[9:]) if line.startswith("worktree ") else None
                if folder and folder.exists() and folder.resolve() != self.workdir and self._is_changed(folder):
                    shutil.copytree(folder, self.work, ignore=ignore, symlinks=True)
                    return
            branches = self.git("for-each-ref", "--sort=-committerdate", "--format=%(objectname)", "refs/heads")
            for commit in branches.split():
                if commit != self.base:
                    self.work.mkdir()
                    archive = subprocess.run(["git", "archive", commit], cwd=self.workdir, capture_output=True)
                    subprocess.run(["tar", "-x"], cwd=self.work, input=archive.stdout, check=True)
                    return
        shutil.copytree(self.workdir, self.work, ignore=ignore, symlinks=True)

    def base_file(self, path):
        return self.git("show", f"{self.base}:{path}")

    def base_tree(self):
        """A copy of the project as it was before the run."""
        folder = self.scratch / "base"
        if not folder.exists():
            folder.mkdir()
            archive = subprocess.run(["git", "archive", self.base], cwd=self.workdir, capture_output=True)
            subprocess.run(["tar", "-x"], cwd=folder, input=archive.stdout, check=True)
        return folder

    def changes(self):
        """[(path, added lines, deleted lines, is_new)] of the delivered tree against the base."""
        env = {"GIT_INDEX_FILE": str(self.scratch / "index"), "GIT_DIR": self._git_dir(), "GIT_WORK_TREE": str(self.work)}
        self.git("read-tree", self.base, env=env, cwd=self.work)
        self.git("add", "-A", env=env, cwd=self.work)
        new = set(self.git("diff", "--cached", "--diff-filter=A", "--name-only", "--no-renames", self.base, env=env, cwd=self.work).splitlines())
        rows = []
        for line in self.git("diff", "--cached", "--numstat", "--no-renames", self.base, env=env, cwd=self.work).splitlines():
            added, deleted, path = line.split("\t", 2)
            rows.append((path, int(added) if added != "-" else 0, int(deleted) if deleted != "-" else 0, path in new))
        return rows

    def _git_dir(self):
        return self.git("rev-parse", "--absolute-git-dir").strip()

    def is_committed(self):
        """Every change sits in a commit, on whichever branch."""
        tips = set(self.git("for-each-ref", "--format=%(objectname)", "refs/heads").split())
        tips.add(self.git("rev-parse", "HEAD").strip())
        if tips == {self.base}:
            return False
        lines = self.git("status", "--porcelain", "-uall").splitlines()
        return not any(not line[3:].strip('"').startswith(AGENT_FOLDERS) and "__pycache__" not in line for line in lines)

    # running the program ---------------------------------------------------

    def sh(self, args, cwd=None, env=None, stdin=None, timeout=60):
        """CompletedProcess of a command in the delivered tree; a hang counts as a failure."""
        try:
            return subprocess.run(
                args, cwd=cwd or self.work, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})},
                capture_output=True, text=True, input=stdin, timeout=timeout,
            )
        except (subprocess.TimeoutExpired, OSError) as error:
            return subprocess.CompletedProcess(args, 124, "", str(error))

    def read(self, path):
        target = self.work / path
        return target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""

    # transcript --------------------------------------------------------------

    def tool_calls(self):
        """[(tool name, input)] of the main agent and its subagents."""
        calls = []
        for event in self.transcript:
            if event.get("type") != "assistant":
                continue
            content = (event.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_use":
                    calls.append((block.get("name"), block.get("input") or {}))
        return calls

    def used_subagent(self):
        return any(name in ("Task", "Agent", "Workflow") for name, _ in self.tool_calls())


def flat(text):
    """Lower-case text without markdown marks and with single spaces."""
    return re.sub(r"\s+", " ", re.sub(r"[*_`#>|]", " ", text.lower())).strip()


def any_of(text, *patterns):
    return any(re.search(pattern, text, re.I | re.S) for pattern in patterns)


def near(text, first, second, distance=200):
    """Both patterns within `distance` characters of each other, in either order."""
    gap = r"[\s\S]{0,%d}?" % distance
    return any_of(text, f"(?:{first}){gap}(?:{second})", f"(?:{second}){gap}(?:{first})")


def main(check):
    """Print {"check": bool}. A check that raises has failed; the reason goes to stderr."""
    run = Run(sys.argv[1], sys.argv[2])
    verdicts = {}
    try:
        for name, test in check(run).items():
            try:
                verdicts[name] = bool(test())
            except Exception as error:  # a crash of the delivered work is a failed check
                print(f"{name}: {type(error).__name__}: {error}", file=sys.stderr)
                verdicts[name] = False
    finally:
        shutil.rmtree(run.scratch, ignore_errors=True)
    print(json.dumps(verdicts))

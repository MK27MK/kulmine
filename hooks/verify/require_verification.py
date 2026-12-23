#!/usr/bin/env python3
"""Keep the session from delivering code that a separate verifier has not used and passed.

The author of a change promotes it when it judges it (Self-grading in `docs/common-ai-errors.md`), so the verdict
belongs to the plugin's `kulmine:verifier` subagent, which runs the app and never sees the diff. Code decides when a
verdict is needed and records it, chosen by `hook_event_name`:

- `SessionStart`: remembers the commit the session starts from and the code changes already in the working tree.
- `UserPromptSubmit`: remembers the content of the changed code files as the turn starts.
- `Stop`: blocks the end of a turn that changed code while that code has no `Verdict: PASS` from the verifier for
  its current content. A turn that changed no code ends freely, even after an earlier turn left code unverified. A project without `.claude/skills/verify/SKILL.md` is asked once per session to record one,
  and is verified without it afterwards. Lets the turn end while background work or a scheduled wakeup is pending
  (the session is paused, not delivering), and after
  `MAX_ROUNDS` failed verdicts since the last pass, so that a defect the author cannot fix reaches the user
  instead of looping.
- `SubagentStart` (verifier only): quotes the user's latest requests in the verifier's context, so the prompt the
  author wrote for it cannot narrow what it checks.
- `SubagentStop` (verifier only): records its verdict against the current code, or sends it back when its report
  has no verdict line.

Code is every file `is_code` accepts that differs from the starting commit, committed or not; a turn asks for a
verdict only on the files this session's own tool calls wrote (`written_by_session`), since several sessions may
share one checkout. State lives in
`$CLAUDE_PLUGIN_DATA/verify/`, one file per session. Silent with `KULMINE_VERIFY=off`, in a session whose switch file
`verify/off/<session>` exists (written by the toggle above the prompt, `verification_toggle.tsx`), and outside a plugin
install (the vendored copy in cloud sessions has no verifier agent).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from transcript import is_writing_tool, typed_text  # noqa: E402

VERIFIER = "kulmine:verifier"
MAX_ROUNDS = 3
N_OF_REQUESTS = 3
SKILL = Path(".claude") / "skills" / "verify" / "SKILL.md"
VERDICT = re.compile(r"^\W*verdict\W+(pass|fail)\b", re.I | re.M)
# Files whose change can alter what the running program does; docs, pages, harness files and data are left out.
CODE_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".css", ".scss", ".sass",
    ".rs", ".go", ".java", ".kt", ".kts", ".swift", ".m", ".mm", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs",
    ".rb", ".php", ".ex", ".exs", ".dart", ".scala", ".sql", ".sh", ".html",
}
CODE_NAMES = {"package.json", "pyproject.toml", "Cargo.toml", "go.mod", "Package.swift", "Gemfile", "Dockerfile"}
NOT_CODE_DIRS = {".claude", ".kulmine", ".github", "docs", "vendor", "node_modules"}
# Git commands that change working-tree files without naming them.
TREE_REWRITE = re.compile(r"\bgit\s+(checkout|switch|merge|rebase|reset|pull|stash|apply|am|cherry-pick|revert|restore)\b")

RUN_REASON = (
    "kulmine: this session changed the code ({files}) and no separate verifier has used the result yet. Before you "
    "deliver it, start the `kulmine:verifier` agent with the user's request as its prompt, word for word, and "
    "nothing about what you changed or how you checked it, and wait for its verdict. Fix every defect it reports "
    "and start it again; the hook records its verdict, so don't report a pass yourself."
)
FAIL_REASON = (
    "kulmine: the verifier found defects in the current code (round {round} of {max_rounds}):\n\n{report}\n\n"
    "Fix them, then start `kulmine:verifier` again with the user's request. After round {max_rounds} the turn may "
    "end: then the page you deliver opens with the defects still open and their screenshots, never with \"done\"."
)
SKILL_REASON = (
    "kulmine: this session changed the code ({files}), and the project has no `.claude/skills/verify/SKILL.md`, the "
    "recipe a verifier needs to use the app. Run `/verify` so it records one, then add to it: every top-level screen "
    "to open on each run; the main user flows; a smoke script that opens every screen and fails on a console error, "
    "a failed request, a loading state visible for over 30 s, an empty chart or table where data exists, or text "
    "that overflows its box; for changes to data, a check comparing old and new output on a sample. Every bug the "
    "user finds after a delivery becomes one more flow there. Then start `kulmine:verifier` with the user's request."
)
MAX_NO_VERDICT_BLOCKS = 2
NO_VERDICT_REASON = (
    "kulmine: your report has no verdict line. End it with `Verdict: PASS` if you found no defect and ran every flow "
    "the request touches, `Verdict: FAIL` otherwise."
)
CONTEXT = (
    "kulmine: the user's latest requests in this session, quoted from the transcript. Verify the work against them; "
    "where the prompt you were given narrows or rephrases them, these win.\n\n{requests}"
)


def git(root: Path, *args: str) -> str | None:
    try:
        completed = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout if completed.returncode == 0 else None


def repo_root(cwd: Path) -> Path | None:
    top = git(cwd, "rev-parse", "--show-toplevel")
    return Path(top.strip()) if top else None


def is_code(path: str) -> bool:
    parts = Path(path).parts
    if not parts or any(part in NOT_CODE_DIRS for part in parts[:-1]):
        return False
    return Path(path).suffix in CODE_SUFFIXES or parts[-1] in CODE_NAMES


def changed_code(root: Path, base_commit: str) -> list[str]:
    """Code files that differ from `base_commit` in the working tree, committed or not, untracked included."""
    tracked = git(root, "diff", "--name-only", base_commit, "--") or ""
    untracked = git(root, "ls-files", "--others", "--exclude-standard") or ""
    return sorted({path for path in (tracked + untracked).splitlines() if path and is_code(path)})


def file_hashes(root: Path, paths: list[str]) -> dict[str, str]:
    """The content hash of each of `paths`, by path; a deleted file hashes as "<deleted>"."""
    hashes = {}
    for path in paths:
        try:
            hashes[path] = hashlib.sha256((root / path).read_bytes()).hexdigest()
        except OSError:
            hashes[path] = "<deleted>"
    return hashes


def fingerprint(root: Path, paths: list[str]) -> str:
    """A hash of the names and contents of `paths`; "" for no path."""
    if not paths:
        return ""
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.encode() + b"\0")
        try:
            digest.update((root / path).read_bytes())
        except OSError:
            digest.update(b"<deleted>")
        digest.update(b"\0")
    return digest.hexdigest()


def data_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".kulmine") / "verify"


def safe_name(session: str) -> str:
    return re.sub(r"[^\w-]", "_", session)


def state_path(session: str) -> Path:
    return data_dir() / (safe_name(session) + ".json")


def is_switched_off(session: str) -> bool:
    """True while the user has turned verification off for this session with the toggle above the prompt."""
    return (data_dir() / "off" / safe_name(session)).exists()


def load(session: str) -> dict:
    try:
        return json.loads(state_path(session).read_text())
    except (OSError, ValueError):
        return {}


def save(session: str, state: dict) -> None:
    path = state_path(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state))


def start(root: Path, session: str) -> dict:
    """The session's starting point: its commit and the code changes it found in the working tree."""
    state = load(session)
    if state.get("root") == str(root):
        return state
    head = (git(root, "rev-parse", "HEAD") or "").strip()
    state = {"root": str(root), "base_commit": head, "turn_start": file_hashes(root, changed_code(root, head)),
             "verdicts": [], "skill_asked": False}
    save(session, state)
    return state


def current(root: Path, state: dict) -> tuple[list[str], str]:
    paths = changed_code(root, state["base_commit"]) if state.get("base_commit") else []
    return paths, fingerprint(root, paths)


def changed_in_turn(root: Path, state: dict, paths: list[str]) -> list[str]:
    """The code files whose content differs from the one they had when the turn started."""
    turn_start = state.get("turn_start", {})
    now = file_hashes(root, paths)
    return sorted(path for path in set(now) | set(turn_start) if now.get(path, "<clean>") != turn_start.get(path))


def written_by_session(root: Path, transcript_path: str | None, paths: list[str]) -> list[str]:
    """The `paths` this session's own tool calls wrote: a file an `Edit`, `Write` or `NotebookEdit` call names, or a
    file a writing shell command names by path or file name. A git command that rewrites the working tree claims every
    path. Another session working in the same checkout writes the rest. Without a readable transcript, every path."""
    entries = read_entries(transcript_path)
    if not entries:
        return paths
    written_files, commands = set(), []
    for entry in entries:
        for block in (entry.get("message") or {}).get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use" or not is_writing_tool(block):
                continue
            tool_input = block.get("input") or {}
            file_path = tool_input.get("file_path") or tool_input.get("notebook_path")
            if file_path:
                written_files.add(str((root / file_path).resolve()) if not os.path.isabs(file_path)
                                  else str(Path(file_path).resolve()))
            elif block.get("name") == "Bash":
                commands.append(str(tool_input.get("command", "")))
    if any(TREE_REWRITE.search(command) for command in commands):
        return paths
    return [path for path in paths if str((root / path).resolve()) in written_files
            or any(path in command or Path(path).name in command for command in commands)]


def rounds_since_pass(state: dict) -> int:
    n_of_rounds = 0
    for verdict in reversed(state.get("verdicts", [])):
        if verdict["verdict"] == "pass":
            break
        n_of_rounds += 1
    return n_of_rounds


def listing(paths: list[str]) -> str:
    shown = ", ".join(f"`{path}`" for path in paths[:5])
    return shown + (f" and {len(paths) - 5} more" if len(paths) > 5 else "")


def stop_decision(root: Path, state: dict, event: dict) -> str | None:
    """The reason to keep the turn going, or None to let it end."""
    if event.get("background_tasks") or event.get("session_crons"):
        return None
    paths, code = current(root, state)
    turn_paths = written_by_session(root, event.get("transcript_path"), changed_in_turn(root, state, paths))
    if not code or not turn_paths:
        return None
    verdicts = state.get("verdicts", [])
    if any(v["verdict"] == "pass" and v["code"] == code for v in verdicts):
        return None
    n_of_failed_rounds = rounds_since_pass(state)
    if n_of_failed_rounds >= MAX_ROUNDS:
        return None
    if not (root / SKILL).is_file() and not state.get("skill_asked"):
        state["skill_asked"] = True
        return SKILL_REASON.format(files=listing(turn_paths))
    last = verdicts[-1] if verdicts else None
    if last and last["verdict"] == "fail" and last["code"] == code:
        return FAIL_REASON.format(round=n_of_failed_rounds, max_rounds=MAX_ROUNDS, report=last["report"])
    return RUN_REASON.format(files=listing(turn_paths))


def read_entries(path: str | None) -> list[dict]:
    if not path:
        return []
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def user_requests(transcript_path: str | None) -> list[str]:
    """The last `N_OF_REQUESTS` messages the user typed in the main session, oldest first."""
    requests = []
    for entry in reversed(read_entries(transcript_path)):
        if (entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary")
                or entry.get("isVisibleInTranscriptOnly")):
            continue
        typed = typed_text((entry.get("message") or {}).get("content"))
        if typed and typed.strip() and not typed.lstrip().startswith("<"):
            requests.append(typed.strip())
            if len(requests) == N_OF_REQUESTS:
                break
    return list(reversed(requests))


def report_of(event: dict) -> str:
    """The verifier's report: its SubagentHandback message when it used one, else its last message."""
    for entry in reversed(read_entries(event.get("agent_transcript_path"))):
        for block in (entry.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "SubagentHandback":
                return str((block.get("input") or {}).get("message", ""))
    return str(event.get("last_assistant_message") or "")


def block(reason: str) -> None:
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))


def add_context(event_name: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}},
                     ensure_ascii=False))


def main() -> None:
    if os.environ.get("KULMINE_VERIFY") == "off" or not os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or not event.get("session_id") or is_switched_off(event["session_id"]):
        return
    name = event.get("hook_event_name", "")
    root = repo_root(Path(event.get("cwd") or os.getcwd()))
    if root is None:
        return
    session = event["session_id"]
    state = start(root, session)
    if name == "UserPromptSubmit":
        state["turn_start"] = file_hashes(root, current(root, state)[0])
        save(session, state)
    elif name == "Stop":
        reason = stop_decision(root, state, event)
        save(session, state)
        if reason:
            block(reason)
    elif name == "SubagentStart" and event.get("agent_type") == VERIFIER:
        requests = user_requests(event.get("transcript_path"))
        if requests:
            quoted = "\n\n".join("> " + request.replace("\n", "\n> ") for request in requests)
            add_context(name, CONTEXT.format(requests=quoted))
    elif name == "SubagentStop" and event.get("agent_type") == VERIFIER:
        report = report_of(event)
        verdicts = VERDICT.findall(report)
        if not verdicts:
            # Counted per verifier run: `stop_hook_active` resets each time the verifier calls a tool.
            agent = str(event.get("agent_id") or event.get("agent_transcript_path") or "verifier")
            n_of_blocks_by_agent = state.setdefault("no_verdict_blocks", {})
            if n_of_blocks_by_agent.get(agent, 0) < MAX_NO_VERDICT_BLOCKS:
                n_of_blocks_by_agent[agent] = n_of_blocks_by_agent.get(agent, 0) + 1
                save(session, state)
                block(NO_VERDICT_REASON)
            return
        _, code = current(root, state)
        state.setdefault("verdicts", []).append(
            {"verdict": verdicts[-1].lower(), "code": code, "report": report.strip()[-4000:], "at": time.time()}
        )
        save(session, state)


if __name__ == "__main__":
    main()

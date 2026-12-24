#!/usr/bin/env python3
"""Hand every session and subagent the agent's profile of the user: their writing style and the edge of their
knowledge in each field, as the agent keeps it in its own branch of the KB.

`SessionStart` and `SubagentStart`: finds the notes of the agent's branch (`ai`, committed) whose frontmatter holds
`kulmine: profile` and puts their text in the context, with the instruction to write and explain from it. The agent
chooses the note's name and folder; the field is how this hook finds it. With no KB, no AI copy or no such note it
says only where to start one, so the agent builds the profile the first time a session shows something about the
user. Silent with no KB connected.

In a cloud session `SessionStart` first opens the KB the project's config names (`cloud_kb.open_kb`), and
where the session cannot reach its repository yet, asks the agent to attach it. `PostToolUse` on the session's
`add_repo` tool then opens the KB and hands over the profile. It happens here and not in a hook of its own, because
Claude Code runs the hooks of one event at the same time and the profile needs the KB.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import ai_copy  # noqa: E402
import cloud_kb  # noqa: E402
import kb  # noqa: E402

FIELD = "kulmine: profile"
# The hook cuts a profile that grows past this many characters: it enters every session, and a long one costs every turn.
MAX_CHARACTERS = 6000
CONTEXT = ("Your profile of the user, from your branch of their KB ({paths}): how they write and how far their "
           "knowledge goes in each field. Write chat and pages in their style, start each explanation at the edge it "
           "records, and update the note in your branch when a session shows it is wrong or out of date.\n\n{text}")
MISSING = ("You keep no profile of the user yet. When a session shows how the user writes or how far their knowledge "
           "goes in a field, start one in your branch of their KB (`kulmine kb ai path` prints its folder): any "
           f"note whose frontmatter holds `{FIELD}`, which every later session receives at its start.")


def profile_notes(connected_kb: Path) -> list[str]:
    """The notes of the agent's branch whose frontmatter marks them as its profile of the user, by path."""
    if not ai_copy.is_repository(connected_kb) or not ai_copy.ai_branches(connected_kb):
        return []
    listing = ai_copy.git(connected_kb, "grep", "-l", "-F", "-e", FIELD, ai_copy.AI_BRANCH, "--", "*.md",
                          *(f":(exclude,literal){folder}" for folder in ai_copy.excluded_folders(connected_kb)),
                          check=False) or ""
    paths = [line.split(":", 1)[1] for line in listing.splitlines() if ":" in line]
    return [path for path in paths if FIELD in (kb.FRONTMATTER.match(note_text(connected_kb, path)) or [""])[0]]


def note_text(connected_kb: Path, path: str) -> str:
    return ai_copy.git(connected_kb, "show", f"{ai_copy.AI_BRANCH}:{path}", check=False) or ""


def context(connected_kb: Path) -> str:
    # A KB outside git has no branch for the agent yet: `kulmine kb ai path` says to run `git init` when needed.
    if not ai_copy.is_repository(connected_kb):
        return ""
    paths = profile_notes(connected_kb)
    if not paths:
        return MISSING
    body = "\n\n".join(kb.FRONTMATTER.sub("", note_text(connected_kb, path)).strip() for path in paths)
    if len(body) > MAX_CHARACTERS:
        body = body[:MAX_CHARACTERS] + "\n\n[cut: the profile runs past its budget; shorten it in your branch]"
    return CONTEXT.format(paths=", ".join(paths), text=body)


def profile_context() -> str:
    """The profile in the KB connected on this computer, or the way to start one, "" when there is no KB to read."""
    connected_kb = kb.connected()
    try:
        return context(connected_kb.resolve()) if connected_kb else ""
    except (OSError, ai_copy.Invalid):
        return ""


ADD_REPO = "__add_repo"
ATTACH = ("The user's KB is the GitHub repository {repository}, which this cloud session has not attached yet. "
          "The user named it in the project's `.kulmine/config.json` so that you attach it at the start of every cloud "
          "session: before you answer the first message, call the `add_repo` tool with that repository (its name ends in "
          "`__add_repo`; load it with ToolSearch when it is deferred). kulmine then clones and connects the KB by "
          "itself: skip the clone that the tool's result asks for. When the tool is missing or refuses, go on without "
          "the KB and tell the user in one line that they can ask you to clone {repository} into the session.")
OPENED = ("kulmine cloned the user's KB to {folder} and connected it, so the clone that `add_repo` asks for is done: do "
          "not clone it again. Read the user's notes there, and write only in your own branch, in {copy}.")
NOT_CLONED = ("kulmine could not clone the user's KB: {error}\nClone it to {folder} as `add_repo` says, then run "
              "`kulmine kb connect {folder}`.")
NOT_OPENED = "kulmine could not open the KB in this cloud session: {error}"
NOT_SENT = ("kulmine opened the user's KB, but could not bring your branch `ai` level with GitHub, so what you write "
            "there is lost when this cloud session ends: {error}\nThe user has been told how to give Claude access.")
# The same failures in the words of the user, who sees them in the session.
NOT_CLONED_FOR_USER = "kulmine could not clone your KB: {error}\nThe agent now tries on its own."
NOT_SENT_FOR_USER = ("kulmine opened your KB, but cannot save the agent's notes to GitHub, so the ones written in this "
                     "session are lost when it ends. To let it save them, give the Claude GitHub App access to "
                     "{repository} at https://github.com/apps/claude/installations/select_target\nGitHub's answer: {error}")


def open_cloud_kb(project: Path, is_attached: bool) -> tuple[str, str]:
    """Open the KB in a cloud session, and return what to tell the agent and what to tell the user, "" for nothing.
    `is_attached` when the session has just attached the KB's repository."""
    try:
        repository = cloud_kb.configured_repository(project)
        folder = cloud_kb.open_kb(project)
    except cloud_kb.OutOfReach as error:
        if is_attached:
            return (NOT_CLONED.format(error=error, folder=cloud_kb.folder_of(project, repository)),
                    NOT_CLONED_FOR_USER.format(error=error))
        return ATTACH.format(repository=repository), ""
    except (OSError, kb.Invalid, ai_copy.Invalid) as error:
        return NOT_OPENED.format(error=error), NOT_OPENED.format(error=error)
    if folder is None:
        return "", ""
    opened = OPENED.format(folder=folder, copy=ai_copy.copy_path(folder)) if is_attached else ""
    try:
        ai_copy.sync(folder)
    except ai_copy.Invalid as error:
        return (f"{opened}\n\n{NOT_SENT.format(error=error)}".strip(),
                NOT_SENT_FOR_USER.format(error=error, repository=repository))
    return opened, ""


def is_kb_attached(payload: dict, project: Path) -> bool:
    """Whether the tool call just finished attached the KB's repository to the session."""
    try:
        repository = cloud_kb.configured_repository(project)
    except ai_copy.Invalid:
        return False
    return (bool(repository) and str(payload.get("tool_name") or "").endswith(ADD_REPO)
            and repository.split("/")[1].casefold() in json.dumps(payload.get("tool_input")).casefold())


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "")
    except (OSError, ValueError, AttributeError):
        return
    if event not in ("SessionStart", "SubagentStart", "PostToolUse"):
        return
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())
    if event == "PostToolUse" and not (cloud_kb.is_cloud_session() and is_kb_attached(payload, project)):
        return
    instruction = warning = ""
    if event != "SubagentStart" and cloud_kb.is_cloud_session():
        instruction, warning = open_cloud_kb(project, is_attached=event == "PostToolUse")
    profile = profile_context()
    if not (instruction or profile):
        return
    hook_reply: dict[str, object] = {"hookSpecificOutput": {
        "hookEventName": event, "additionalContext": "\n\n".join(filter(None, [instruction, profile]))}}
    if warning:
        hook_reply["systemMessage"] = warning
    print(json.dumps(hook_reply, ensure_ascii=False))


if __name__ == "__main__":
    main()

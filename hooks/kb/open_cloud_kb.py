#!/usr/bin/env python3
"""Open the user's KB in a cloud session. Silent on the user's computer.

`SessionStart` opens the KB the project's config names (`cloud_kb.open_kb`), and where the session cannot reach its
repository yet, asks the agent to attach it. `PostToolUse` on the session's `add_repo` tool then opens the KB. The
message the agent is working on came before the KB, when `search_kb.py` had nothing to search, so its notes come with
that answer, or after the `kulmine kb connect` the agent runs when it had to clone the KB itself.
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]),
                str(Path(__file__).resolve().parents[2] / "app")]
import ai_copy  # noqa: E402
import cloud_kb  # noqa: E402
import kb  # noqa: E402
import records  # noqa: E402
import search_kb  # noqa: E402
import show_kb_skills  # noqa: E402
from settings import is_cloud_session  # noqa: E402
from transcript import entries_of, typed_words  # noqa: E402

ADD_REPO = "__add_repo"
CONNECT = re.compile(r"\bkb\s+connect\b")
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
LATE_NOTES = "The user sent the message you are working on before the KB was here, so its notes come now.\n{notes}"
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
    # The user's approvals, comments and corrections, to have them ready before the session asks for them.
    if records.folder(folder):
        records.sync_and_record(folder)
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


def late_notes(payload: dict) -> str:
    """The notes on the message the agent is working on, as `search_kb.py` lists them at each message; "" when none is on
    its subject or no KB is connected."""
    connected_kb = kb.connected()
    if connected_kb is None:
        return ""
    message, _ = typed_words(entries_of(payload.get("transcript_path")))
    notes = search_kb.context(connected_kb, message)
    return LATE_NOTES.format(notes=notes) if notes else ""


def session_kb_skills() -> str:
    """The KB skills of the KB, which `show_kb_skills.py` lists at the start of a session on the user's computer."""
    connected_kb = kb.connected()
    return show_kb_skills.listed_kb_skills(connected_kb) if connected_kb else ""


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "")
    except (OSError, ValueError, AttributeError):
        return
    if event not in ("SessionStart", "PostToolUse") or not is_cloud_session():
        return
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())
    is_attached = event == "PostToolUse" and is_kb_attached(payload, project)
    is_connected_by_agent = (payload.get("tool_name") == "Bash"
                             and bool(CONNECT.search(str((payload.get("tool_input") or {}).get("command") or ""))))
    if event == "PostToolUse" and not is_attached and not is_connected_by_agent:
        return
    instruction, warning = ("", "") if is_connected_by_agent else open_cloud_kb(project, is_attached)
    instruction = "\n\n".join(filter(None, [instruction, session_kb_skills(),
                                             late_notes(payload) if event == "PostToolUse" else ""]))
    if not instruction:
        return
    hook_reply: dict[str, object] = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": instruction}}
    if warning:
        hook_reply["systemMessage"] = warning
    print(json.dumps(hook_reply, ensure_ascii=False))


if __name__ == "__main__":
    main()

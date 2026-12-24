"""The user's words and the agent's work in a turn, read from Claude Code's transcript, for the hooks that check them.

A transcript is one JSON entry per line. The user's typed words are the `user` entries that are not tool results, meta
notes or compaction summaries, plus the messages queued while the turn ran; pasted blocks, reminders and attachments
inside them are not the user's own words (`NOT_TYPED`).
"""

from __future__ import annotations

import json
import re

# A block of code, indented when it belongs to a list item.
FENCE = re.compile(r"^[ \t]*```.*?^[ \t]*```[ \t]*$", re.M | re.S)
# Text that reached the prompt without being the user's own words: a pasted block, a reminder, a command they ran and its
# output, an element picked on a page, a message of the app. Each sits in a tag whose name has a hyphen or an underscore,
# which no HTML element has. `command-args` holds the words typed after a slash command.
NOT_TYPED = re.compile(r"<(attachment|(?!command-args\b)[a-z]+(?:[-_][a-z]+)+)\b[^>]*>.*?</\1\b[^>]*>", re.S)

WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
WRITE_MCP = re.compile(r"^mcp__.*__(bulk_?)?(save|create|update|upsert|delete|edit|write|post|publish|submit|upload|send|merge)", re.I)
WRITE_SHELL = re.compile(
    r"\bgit\s+(commit|push|merge|rebase|reset|checkout|switch)\b|\bsed\s+-i|\b(rm|mv|cp|tee|mkdir|touch)\s"
    r"|>>?\s*(?!/dev/null)[\w./~$\"']"
)


def queued_prompt(entry: dict) -> str | None:
    """The words of a message the user typed while the turn ran, which the transcript stores as an attachment."""
    attachment = entry.get("attachment") if entry.get("type") == "attachment" else None
    if not isinstance(attachment, dict) or attachment.get("type") != "queued_command":
        return None
    if attachment.get("commandMode", "prompt") != "prompt":
        return None
    if (attachment.get("origin") or {}).get("kind", "human") != "human":
        return None
    prompt = attachment.get("prompt")
    return prompt if isinstance(prompt, str) and prompt.strip() else None


def typed_text(content) -> str | None:
    """The words the user typed in a transcript `user` entry, or None for tool results and injected messages."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list) or any(block.get("type") == "tool_result" for block in content):
        return None
    texts = [block.get("text", "") for block in content if block.get("type") == "text"]
    return "\n".join(texts) if texts else None


def is_writing_tool(tool_use: dict) -> bool:
    name = tool_use.get("name", "")
    tool_input = tool_use.get("input") or {}
    if name in WRITE_TOOLS or WRITE_MCP.match(name):
        return True
    if name == "Bash":
        return bool(WRITE_SHELL.search(str(tool_input.get("command", ""))))
    return False


def is_typed_entry(entry: dict) -> bool:
    """Whether a transcript entry is a message the user typed. Claude Code also writes as user entries the meta notes,
    the compaction summary, the notification of a finished background task or scheduled task, and a plugin command;
    an entry with an `origin` is typed only when its kind is `human`, and an entry without one only when it has words
    outside the blocks of `NOT_TYPED`."""
    if (entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary")
            or entry.get("isVisibleInTranscriptOnly")):
        return False
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind"):
        return origin["kind"] == "human"
    typed = typed_text((entry.get("message") or {}).get("content"))
    return typed is not None and bool(NOT_TYPED.sub("", typed).strip())


def turn_id(path: str | None) -> str | None:
    """The id of the message the user typed to open the current turn, or None without a readable transcript. Hooks
    that keep state per turn key it on this id: `stop_hook_active` and Claude Code's own block count reset at every
    tool call, the id only at the user's next message."""
    try:
        with open(path or "", encoding="utf-8") as transcript:
            entries = [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return None
    for n_of_entry in range(len(entries) - 1, -1, -1):
        entry = entries[n_of_entry]
        typed = typed_text((entry.get("message") or {}).get("content")) if is_typed_entry(entry) else None
        if typed and typed.strip():
            return str(entry.get("uuid") or entry.get("promptId") or n_of_entry)
    return None


def read_turn(path: str | None) -> tuple[str, str, bool]:
    """From the transcript: the user's words this turn, the final text after the last tool call, and whether the turn
    wrote. The words are the prompt that opened the turn followed by each message the user sent while it ran."""
    if not path:
        return "", "", False
    try:
        with open(path, encoding="utf-8") as transcript:
            entries = [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return "", "", False
    prompt, mid_turn_prompts, final_parts, has_written, is_final_text = "", [], [], False, True
    failed_ids = {block.get("tool_use_id") for entry in entries
                  for block in ((entry.get("message") or {}).get("content") or [])
                  if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error")}
    for entry in reversed(entries):
        content = (entry.get("message") or {}).get("content")
        mid_turn_prompt = queued_prompt(entry)
        if mid_turn_prompt:
            mid_turn_prompts.append(mid_turn_prompt)
            continue
        if is_typed_entry(entry):
            typed = typed_text(content)
            if typed is not None and typed.strip():
                prompt = typed
                break
            continue
        if entry.get("type") != "assistant" or not isinstance(content, list):
            continue
        tool_uses = [block for block in content if block.get("type") == "tool_use"]
        if tool_uses:
            is_final_text = False
            has_written = has_written or any(is_writing_tool(tool_use) and tool_use.get("id") not in failed_ids
                                             for tool_use in tool_uses)
        elif is_final_text:
            final_parts.extend(block.get("text", "") for block in reversed(content) if block.get("type") == "text")
    user_words = "\n\n".join([prompt, *reversed(mid_turn_prompts)]).strip()
    return user_words, "\n\n".join(reversed(final_parts)), has_written

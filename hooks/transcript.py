"""The user's words and the agent's work in a turn, read from Claude Code's transcript, for the hooks that check them.

A transcript is one JSON entry per line. The user's typed words are the `user` entries that are not tool results, meta
notes or compaction summaries, plus the messages queued while the turn ran; pasted blocks, reminders and attachments
inside them are not the user's own words (`own_words`).
"""

from __future__ import annotations

import json
import re

# A block of code, indented when it belongs to a list item.
FENCE = re.compile(r"^[ \t]*```.*?^[ \t]*```[ \t]*$", re.M | re.S)
# Claude Code, its app and other sessions add blocks to the user's words: pasted text, a reminder, a command and its
# output, an element picked on a page, a report. Each stands on lines of its own, in one of the two tags named here or in
# one with a hyphen in its name. `command-name` and `command-args` hold a slash command the user typed.
ADDED_TAG = re.compile(
    r"(?:^|(?<=>))[ \t]*<(attachment|pasted_content|(?!command-(?:name|args)\b)[a-z]+(?:-[a-z]+)+)\b([^<>]*)>", re.M)
END_OF_BLOCK = re.compile(r"[ \t]*(?=<|$)", re.M)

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


def own_words(text: str) -> str:
    """The words the user typed in `text`, without the blocks added to them (`ADDED_TAG`)."""
    kept, end, missing = [], 0, set()
    for tag in ADDED_TAG.finditer(text):
        name, attributes = tag.groups()
        # Pasted text may hold any tag: its closing tag repeats the id of the opening one.
        closing_tag = f"</{name}{attributes if name == 'pasted_content' else ''}>"
        if tag.start() < end or closing_tag in missing:
            continue
        closed_at = text.find(closing_tag, tag.end())
        if closed_at < 0:
            missing.add(closing_tag)
        elif END_OF_BLOCK.match(text, closed_at + len(closing_tag)):
            kept.append(text[end:tag.start()])
            end = closed_at + len(closing_tag)
    return "".join([*kept, text[end:]])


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


def origin_kind(entry: dict) -> str | None:
    """Who sent a transcript entry, as Claude Code names it: `human`, `task-notification`, `plugin` and others."""
    origin = entry.get("origin")
    return origin.get("kind") if isinstance(origin, dict) else None


def opens_turn(entry: dict) -> bool:
    """Whether the agent starts a turn at this transcript entry: at a message the user typed, or at a report of another
    session or of the app. The other user entries continue a turn: the meta notes, the compaction summary, and those of
    another origin, like the notification of a finished background task, which older versions leave without an origin."""
    if (entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary")
            or entry.get("isVisibleInTranscriptOnly") or origin_kind(entry) not in (None, "human")):
        return False
    text = (typed_text((entry.get("message") or {}).get("content")) or "").strip()
    return bool(text) and not text.startswith("<task-notification>")


def is_typed_entry(entry: dict) -> bool:
    """Whether a transcript entry is a message the user typed: a report opens a turn too, with no origin and no words
    outside its blocks."""
    return opens_turn(entry) and (origin_kind(entry) == "human"
                                  or bool(own_words(typed_text(entry["message"]["content"])).strip()))


def turn_id(path: str | None) -> str | None:
    """The id of the message that opened the current turn, or None without a readable transcript. Hooks that keep state
    per turn key it on this id: `stop_hook_active` and Claude Code's own block count reset at every tool call, the id
    only at the next message."""
    try:
        with open(path or "", encoding="utf-8") as transcript:
            entries = [json.loads(line) for line in transcript if line.strip()]
    except (OSError, ValueError):
        return None
    for n_of_entry in range(len(entries) - 1, -1, -1):
        entry = entries[n_of_entry]
        if opens_turn(entry):
            return str(entry.get("uuid") or entry.get("promptId") or n_of_entry)
    return None


def read_turn(path: str | None) -> tuple[str, str, bool]:
    """From the transcript: the user's words this turn, the final text after the last tool call, and whether the turn
    wrote. The words are the prompt that opened the turn, none when a report opened it, followed by each message the user
    sent while it ran."""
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
        if opens_turn(entry):
            prompt = typed_text(content) if is_typed_entry(entry) else ""
            break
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

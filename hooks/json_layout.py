"""The text of a JSON file after a change, in the layout its author gave it. `json.dumps` would write the whole file again in a
layout of its own, and git would show a change in lines that say the same as before."""

from __future__ import annotations

import json
import re
from typing import NamedTuple

BETWEEN_TOKENS = re.compile(r"[\s,:]*")
FIRST_INDENT = re.compile(r"\s*\n([ \t]+)")
DEFAULT_INDENT = "  "
DECODER = json.JSONDecoder()


class Member(NamedTuple):
    """A key of an object with its content, and their places in the text."""

    key: str
    content: object
    start: int
    content_start: int
    end: int


def next_token(text: str, position: int) -> int:
    return BETWEEN_TOKENS.match(text, position).end()


def members_of(object_text: str) -> list[Member]:
    members = []
    position = next_token(object_text, object_text.index("{") + 1)
    while object_text[position] != "}":
        key, key_end = DECODER.raw_decode(object_text, position)
        content_start = next_token(object_text, key_end)
        content, end = DECODER.raw_decode(object_text, content_start)
        members.append(Member(key, content, position, content_start, end))
        position = next_token(object_text, end)
    return members


def json_text(content: object, indent: str, outer_indent: str) -> str:
    """The content as JSON text, for a line that starts with `indent` in an object that starts at `outer_indent`."""
    inner_indent = indent[len(outer_indent):] or DEFAULT_INDENT
    return json.dumps(content, ensure_ascii=False, indent=inner_indent).replace("\n", f"\n{indent}")


def updated(object_text: str, new_content: dict, outer_indent: str = "") -> str:
    """The text of a JSON object after its content becomes `new_content`. A key with the same content keeps its text, and a new key
    goes last, so a key added and then removed leaves the text as it was. `outer_indent` starts the line of the object's key."""
    members = members_of(object_text)
    opening, closing = object_text.index("{") + 1, object_text.rindex("}")
    found_indent = FIRST_INDENT.match(object_text, opening)
    indent = found_indent[1] if found_indent else outer_indent + DEFAULT_INDENT

    def text_after_change(member: Member) -> str:
        text, new = object_text[member.content_start:member.end], new_content[member.key]
        if new == member.content:
            return text
        if isinstance(new, dict) and isinstance(member.content, dict):
            return updated(text, new, indent)
        return json_text(new, indent, outer_indent) if "\n" in text else json.dumps(new, ensure_ascii=False)

    # The text of each key with its content, and the separator before it.
    entries = [(object_text[members[place - 1].end:member.start] if place else "",
                object_text[member.start:member.content_start] + text_after_change(member))
               for place, member in enumerate(members) if member.key in new_content]
    is_one_line = bool(members) and "\n" not in object_text[opening:closing]
    known_keys = {member.key for member in members}
    for key in new_content:
        if key not in known_keys:
            text = json.dumps(new_content[key], ensure_ascii=False) if is_one_line else json_text(new_content[key], indent, outer_indent)
            entries.append((", " if is_one_line else f",\n{indent}", f"{json.dumps(key, ensure_ascii=False)}: {text}"))
    if not entries:
        return object_text[:opening] + object_text[closing:]
    before = object_text[:members[0].start] if members else f"{object_text[:opening]}\n{indent}"
    after = object_text[members[-1].end:] if members else f"\n{outer_indent}{object_text[closing:]}"
    return before + entries[0][1] + "".join(separator + entry for separator, entry in entries[1:]) + after

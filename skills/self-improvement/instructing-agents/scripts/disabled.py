"""Parts of a project's markdown files that the person disabled in kulmine's web app: each is cut out of its file, so
agents and hooks no longer read it, and kept here to put back where it was when the person enables it again.

The store is `disabled.json`, beside the approvals (`app/records.py`), `{"parts": [...]}`, in the order the parts were disabled. A part holds its file,
the exact text cut out, and the text around it (`before`, `after`, up to CONTEXT (200) characters each) that finds its place
again after the file changed. A place is found when the text around it occurs exactly once in the file, trying shorter
contexts down to 20 characters (the smallest of CONTEXT_STEPS); parts disabled later are put back first, in memory, so neighbouring parts
find each other's text. A part whose place is no longer found is lost: the person picks a line for it. In `approvals` it keeps
the approvals of its text for its return (`carried_approvals.py`). The collection
of the user's corrections, `app/corrections.py`, lists each disabled part with the time `at` which the user disabled it.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "app"))
import records  # noqa: E402

STORE = "disabled.json"
CONTEXT = 200
CONTEXT_STEPS = (200, 120, 80, 40, 20)


class Invalid(Exception):
    pass


class Changed(Exception):
    pass


class Lost(Exception):
    pass


def store_file(root: Path) -> Path:
    return records.review_file(root, STORE)


def read(root: Path) -> dict:
    try:
        state = json.loads(store_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state.setdefault("parts", [])
    return state


def write(root: Path, state: dict, atomic) -> None:
    atomic(store_file(root), json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def source_of(root: Path, path: str) -> str:
    """The file's text with its own line endings, and a write keeps those line endings."""
    return (root / path).read_bytes().decode("utf-8")


def offset(source: str, place: dict) -> int:
    """The character offset of `{line, column}`, both as the page counts them: lines from 1, columns from 0. The line
    after the last one, column 0, is the end of the file."""
    lines = source.split("\n")
    line, column = int(place.get("line") or 0), int(place.get("column") or 0)
    if line == len(lines) + 1 and column == 0:
        return len(source)
    if not 1 <= line <= len(lines) or not 0 <= column <= len(lines[line - 1].rstrip("\r")):
        raise Changed("The file changed meanwhile. Try again on the new text.")
    return sum(len(text) + 1 for text in lines[:line - 1]) + column


def shown(text: str) -> str:
    """The text as the page shows it: trailing spaces and the line breaks at either end dropped."""
    return "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")


def occurrences(text: str, pattern: str) -> list[int]:
    found, start = [], text.find(pattern)
    while start >= 0:
        found.append(start)
        start = text.find(pattern, start + 1)
    return found


def anchor(source: str, part: dict) -> int | None:
    """Where the part goes in `source`: the one place where its text before and after occur together; else, when one
    side changed, the one place where the other side occurs. None when the text around it occurs nowhere, in several
    places, when each side alone points to a different place (text was put between them), or when a span inside a
    line is placed from one side and the rest of its line changed."""
    before, after = part["before"], part["after"]
    at_start, at_end = len(before) < CONTEXT, len(after) < CONTEXT
    for size in CONTEXT_STEPS:
        head, tail = before[-size:], after[:size]
        places = occurrences(source, head + tail) if head + tail else [0]
        if at_start and size >= len(before):
            places = [place for place in places if place == 0]
        if at_end and size >= len(after):
            places = [place for place in places if place + len(head) + len(tail) == len(source)]
        if len(places) == 1:
            return places[0] + len(head)
        if len(places) > 1:
            return None
    after_head, before_tail = one_side(source, before, at_start, True), one_side(source, after, at_end, False)
    if after_head is not None and before_tail is not None:
        place = after_head if after_head == before_tail else None
    else:
        place = after_head if before_tail is None else before_tail
    if place is None or part["whole_line"]:
        return place
    # A span's place is its line: placed from one side, it needs the rest of that line as it was.
    line_before, line_after = before[before.rfind("\n") + 1:], after.split("\n", 1)[0]
    line_start = source.rfind("\n", 0, place) + 1
    line_end = source.find("\n", place)
    line_end = len(source) if line_end < 0 else line_end
    return place if source[line_start:place] == line_before and source[place:line_end] == line_after else None


def one_side(source: str, context: str, at_edge: bool, is_before: bool) -> int | None:
    """The offset right after the `before` context, or right before the `after` context, when it occurs once in
    `source`; context shorter than CONTEXT must still meet the file's start or end. A side with fewer than 20
    characters (the smallest of CONTEXT_STEPS) of text other than spaces and line breaks places nothing alone."""
    if len("".join(context.split())) < CONTEXT_STEPS[-1]:
        return None
    for size in CONTEXT_STEPS:
        piece = context[-size:] if is_before else context[:size]
        if len("".join(piece.split())) < CONTEXT_STEPS[-1]:
            return None
        places = occurrences(source, piece)
        if at_edge and size >= len(context):
            places = [place for place in places if (place == 0 if is_before else place + len(piece) == len(source))]
        if len(places) == 1:
            return places[0] + len(piece) if is_before else places[0]
        if len(places) > 1:
            return None
    return None


def placed(source: str, parts: list[dict]) -> dict[str, tuple[int, int] | None]:
    """Each part's offset in `source` and its rank among parts at the same offset (its offset with every part put
    back), or None when it is lost. The parts disabled later go back first, in memory, so a part whose context held an
    earlier-disabled neighbour finds it."""
    virtual = source
    spans: list[list] = []  # [part id, start in `virtual`, length], for the parts put back so far
    for part in reversed(parts):
        start = anchor(virtual, part)
        if start is None:
            spans.append([part["id"], None, 0])
            continue
        for span in spans:
            if span[1] is not None and span[1] >= start:
                span[1] += len(part["text"])
        virtual = virtual[:start] + part["text"] + virtual[start:]
        spans.append([part["id"], start, len(part["text"])])
    offsets: dict[str, tuple[int, int] | None] = {}
    for part_id, start, _ in spans:
        if start is None:
            offsets[part_id] = None
            continue
        # The real offset leaves out every part put back before it; a part inside another one goes where that one goes.
        real_offset = start
        for other_id, other_start, length in spans:
            if other_start is None or other_id == part_id:
                continue
            if other_start + length <= start:
                real_offset -= length
            elif other_start < start:
                real_offset -= start - other_start
        offsets[part_id] = (real_offset, start)
    return offsets


def refresh_contexts(source: str, parts: list[dict], offsets: dict[str, tuple[int, int]], newer: list[dict]) -> None:
    """Take the context of each part in `newer` again from `source`, where `offsets` places every part. A part's
    context reads the file as it was when the part was disabled: with the parts disabled after it put back."""
    virtual = source
    put_back: list[tuple[int, int, int]] = []  # offset in `source`, rank, length of each part put back so far
    for part in reversed(parts):
        if part["id"] not in offsets:
            continue
        real_offset, rank = offsets[part["id"]]
        start = real_offset + sum(length for other_offset, other_rank, length in put_back
                                  if other_offset < real_offset or (other_offset == real_offset and other_rank < rank))
        if part in newer:
            part["before"], part["after"] = virtual[max(0, start - CONTEXT):start], virtual[start:start + CONTEXT]
        virtual = virtual[:start] + part["text"] + virtual[start:]
        put_back.append((real_offset, rank, len(part["text"])))


def is_in_text(source: str, part: dict) -> bool:
    """Whether the file still has the part at its place: every branch and computer shares the disabled parts, and another one may
    have the file as it was before."""
    return part["before"][-CONTEXT_STEPS[-1]:] + part["text"] + part["after"][:CONTEXT_STEPS[-1]] in source


def file_parts(state: dict, path: str) -> list[dict]:
    return [part for part in state["parts"] if part["path"] == path]


def disable(root: Path, path: str, start: dict, end: dict, text: str, atomic) -> tuple[dict, int]:
    """Cut the text between `start` and `end` out of the file and keep it; returns the part and the offset it was at. `text`
    is what the page showed there; Changed when the file no longer holds it. A whole-line part takes its line break; a part
    inside a line takes one of the spaces around it, so no double space is left."""
    source = source_of(root, path)
    first, last = offset(source, start), offset(source, end)
    if last <= first:
        raise Invalid("Select some text to disable.")
    if shown(source[first:last]) != shown(text):
        raise Changed(f"{path} changed meanwhile. Try again on the new text.")
    whole_line = (first == 0 or source[first - 1] == "\n") and (last == len(source) or source[last - 1] == "\n")
    if whole_line and last == len(source) and not source.endswith("\n") and first > 0:
        first -= 1
    elif not whole_line and first > 0 and source[first - 1] == " ":
        if last < len(source) and source[last] == " ":
            last += 1
        elif last == len(source) or source[last] in "\r\n":
            first -= 1
    part = {"id": uuid.uuid4().hex[:8], "path": path, "text": source[first:last], "whole_line": whole_line,
            "before": source[max(0, first - CONTEXT):first], "after": source[last:last + CONTEXT],
            "line": source.count("\n", 0, first) + 1, "at": datetime.now(timezone.utc).isoformat()}
    state = read(root)
    atomic(root / path, source[:first] + source[last:])
    state["parts"].append(part)
    write(root, state, atomic)
    return part, first


def line_column(source: str, offset: int) -> dict:
    """The `{line, column}` of a character offset, as `offset` reads it."""
    return {"line": source.count("\n", 0, offset) + 1, "column": offset - (source.rfind("\n", 0, offset) + 1)}


def enable(root: Path, part_id: str, atomic, after_line: int | None = None, line_text: str | None = None) -> tuple[dict, int]:
    """Put a part back in its file and forget it; returns where its text now is, as `{start, end}` in lines and columns and as
    the offset of its start. Without `after_line` the part goes where its context says, Lost
    when it is lost; with it, after that line, and that line must still read `line_text`."""
    state = read(root)
    part = next((part for part in state["parts"] if part["id"] == part_id), None)
    if part is None:
        raise Invalid("This part is already enabled.")
    try:
        source = source_of(root, part["path"])
    except OSError:
        raise Invalid(f"{part['path']} is no longer in the project.")
    text = part["text"]
    parts = file_parts(state, part["path"])
    offsets = placed(source, parts)
    if after_line is None:
        if offsets[part_id] is None:
            raise Lost(f"The place of this part in {part['path']} is gone. Choose a new place.")
        place = offsets[part_id][0]
    else:
        lines = source.split("\n")
        if not 0 <= after_line <= len(lines) or (after_line and shown(lines[after_line - 1]) != shown(line_text or "")):
            raise Changed(f"{part['path']} changed meanwhile. Try again on the new text.")
        if part["whole_line"]:
            text = text.strip("\n") + "\n"
            place = offset(source, {"line": after_line + 1, "column": 0}) if after_line < len(lines) else len(source)
            if place == len(source) and source and not source.endswith("\n"):
                text = "\n" + text.rstrip("\n")
        else:
            place = offset(source, {"line": max(after_line, 1), "column": len(lines[max(after_line, 1) - 1].rstrip("\r"))})
            text = (" " if place and source[place - 1] not in " \n" else "") + text.strip()
    atomic(root / part["path"], source[:place] + text + source[place:])
    inserted = {"start": line_column(source[:place] + text, place), "end": line_column(source[:place] + text, place + len(text))}
    # The parts disabled after this one read a file without it: their context now has it back.
    rank = offsets[part_id][1] if offsets[part_id] else -1
    moved = {}
    for other in parts:
        if other is part or offsets[other["id"]] is None:
            continue
        other_offset, other_rank = offsets[other["id"]]
        after_part = other_offset > place or (other_offset == place and other_rank > rank)
        moved[other["id"]] = (other_offset + len(text) if after_part else other_offset, other_rank)
    remaining = [other for other in parts if other is not part]
    refresh_contexts(source[:place] + text + source[place:], remaining, moved, remaining[parts.index(part):])
    state["parts"].remove(part)
    write(root, state, atomic)
    return inserted, place


def without_part(earlier_text: str, part: dict) -> str:
    """An earlier text of the place of a part, without the part. A text that occurs several times goes where the text before
    it is most like the part's own `before`; an absent one changes nothing."""
    cut_text = shown(part["text"]) if part["whole_line"] else part["text"]
    starts = occurrences(earlier_text, cut_text) if cut_text else []
    if part["whole_line"]:
        starts = [start for start in starts if earlier_text[:start][-1:] in ("", "\n")
                  and earlier_text[start + len(cut_text):][:1] in ("", "\n")]
    if not starts:
        return earlier_text
    start = max(starts, key=lambda start: len(os.path.commonprefix([earlier_text[:start][::-1], part["before"][::-1]])))
    # A whole line goes with its line break.
    return earlier_text[:start] + earlier_text[start + len(cut_text) + (1 if part["whole_line"] else 0):]


def keep_approvals(root: Path, part_id: str, approvals: dict, atomic) -> None:
    """Keep on a part the approvals that its text had in the file, which `carried_approvals.py` makes and reads."""
    state = read(root)
    for part in state["parts"]:
        if part["id"] == part_id:
            part["approvals"] = approvals
    write(root, state, atomic)


def layout(root: Path, path: str, source: str) -> tuple[list[dict], list[dict]]:
    """The file's disabled parts as the page draws them: those with a place, at it and in the file's order (a whole-line part
    after line `after_line`, one inside a line at `line` and `column`), and those that lost it."""
    parts = [part for part in file_parts(read(root), path) if not is_in_text(source, part)]
    offsets = placed(source, parts)
    found, lost = [], []
    for part in sorted(parts, key=lambda part: offsets[part["id"]] or (0, 0)):
        place = offsets[part["id"]][0] if offsets[part["id"]] else None
        entry = {"id": part["id"], "text": shown(part["text"]), "whole_line": part["whole_line"]}
        if place is None:
            lost.append({**entry, "line": part["line"]})
            continue
        line = source.count("\n", 0, place) + 1
        if part["whole_line"]:
            found.append({**entry, "after_line": line - 1 if place == 0 or source[place - 1] == "\n" else line})
        else:
            found.append({**entry, "line": line, "column": place - (source.rfind("\n", 0, place) + 1)})
    return found, lost

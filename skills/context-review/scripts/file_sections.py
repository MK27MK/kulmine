"""A markdown file split into sections, one per heading, plus the text before the first heading. Standard library only,
Python 3.9 or later."""

from __future__ import annotations

import re
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
FENCE = re.compile(r"^[ \t]*(```|~~~)")
SEPARATOR = " › "
TOP = "(top of the file)"


@dataclass
class Section:
    """`level` is the number of `#` of the heading, 0 for the top of the file. `parent` is the key of the section above it in
    the outline, None without one."""
    key: str
    heading: str
    line: int
    text: str
    level: int
    parent: str | None

    @property
    def is_top(self) -> bool:
        return self.key == TOP


def normal(text: str) -> str:
    """The text with trailing spaces and blank lines at either end dropped, so they never count as a change."""
    return "\n".join(line.rstrip() for line in text.strip("\n").splitlines()).strip()


def sections(source: str) -> list[Section]:
    """The file split at every heading outside a code block; the text before the first heading when it has any."""
    lines = source.split("\n")
    starts: list[tuple[int, int, str]] = []
    fence = None
    for number, line in enumerate(lines):
        opening = FENCE.match(line)
        if opening:
            fence = None if fence == opening[1] else (fence or opening[1])
            continue
        heading = None if fence else HEADING.match(line)
        if heading:
            starts.append((number, len(heading[1]), heading[2]))
    found_sections: list[Section] = []
    first = starts[0][0] if starts else len(lines)
    if normal("\n".join(lines[:first])):
        found_sections.append(Section(TOP, TOP, 1, normal("\n".join(lines[:first])), 0, None))
    trail: list[tuple[int, str, str]] = []
    n_of_sections_by_key: dict[str, int] = {}
    for index, (number, level, title) in enumerate(starts):
        trail = [ancestor for ancestor in trail if ancestor[0] < level]
        key = SEPARATOR.join([*(name for _, name, _ in trail), title])
        n_of_sections_by_key[key] = n_of_sections_by_key.get(key, 0) + 1
        if n_of_sections_by_key[key] > 1:
            key = f"{key} ({n_of_sections_by_key[key]})"
        end = starts[index + 1][0] if index + 1 < len(starts) else len(lines)
        found_sections.append(Section(key, title, number + 1, normal("\n".join(lines[number:end])), level,
                                      trail[-1][2] if trail else None))
        trail.append((level, title, key))
    return found_sections


def line_ranges(found_sections: list[Section], n_of_lines: int) -> list[tuple[int, int]]:
    """For each section the number of its first line in the file, its heading included, and of the line after its last."""
    ends = [*(section.line for section in found_sections[1:]), n_of_lines + 1]
    return [(section.line, end) for section, end in zip(found_sections, ends)]


def section_lines(source: str) -> list[list[tuple[int, str]]]:
    """For each section of `sections(source)`, in the same order, the lines the page shows under its heading: each
    line's number in the file and its text without trailing spaces, the blank lines at either end left out."""
    found_sections = sections(source)
    lines = source.split("\n")
    bodies = []
    for section, (first, end) in zip(found_sections, line_ranges(found_sections, len(lines))):
        body = [(number, lines[number - 1].rstrip()) for number in range(first if section.is_top else first + 1, end)]
        while body and not body[0][1]:
            body.pop(0)
        while body and not body[-1][1]:
            body.pop()
        bodies.append(body)
    return bodies


def line_numbers(source_lines: list[str], first: int, end: int) -> list[int]:
    """The number in the file of each line of a section's `text`. The function `normal` makes that text from the lines `first`
    to `end`: it drops the blank lines above and breaks a line at a form feed too."""
    text = "\n".join(source_lines[first - 1:end - 1])
    number = first + len(text) - len(text.lstrip("\n"))
    numbers: list[int] = []
    for line in text.strip("\n").splitlines(keepends=True):
        if numbers or line.strip():
            numbers.append(number)
        number += line.endswith("\n")
    return numbers

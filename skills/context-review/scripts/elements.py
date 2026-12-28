"""The elements of a section of a markdown file, each one approved on its own (`approvals.py`), and the comparison of a
section with its approved text, element by element.

An element is a run of whole lines of a section, without its heading: a `paragraph`, an `item` of a list (its own lines, up
to its first nested item), a `row` of a table (the first with the delimiter line under it), a block of `code`, a `quote`, a
block of `html` or a `property` of the YAML front matter. The nested items of an item, and the blocks after the first of
them, are its children, one level (`depth`) deeper. A line that only divides (`---`), a link reference definition
(`[name]: address`) and invisible tags (`<div align="center">`) belong to the element before them, or to the next one
when none is before.

Two elements are equal when their kind, their depth and their `meaning` are: the meaning is the text without trailing spaces,
the padding of table cells, the number of an ordered item and the indentation of the list around it. Standard library only,
Python 3.9 or later.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from html import unescape

from file_sections import normal

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
RULE = re.compile(r"^ {0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$")
DEFINITION = re.compile(r"^ {0,3}\[(?!\^)[^\]]+\]:[ \t]*\S")
QUOTE = re.compile(r"^ {0,3}>")
INDENTED_HEADING = re.compile(r"^ {0,3}#{1,6}(?:\s|$)")
LIST_ITEM = re.compile(r"^(?P<margin> {0,3})(?P<marker>[-+*]|\d{1,9}[.)])(?:(?P<gap>[ \t]+)(?P<words>.*)|$)")
DELIMITER_ROW = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
CELL_BORDER = re.compile(r"(?<!\\)\|")
PROPERTY = re.compile(r"^(?!-(?:\s|$))[^\s#\]}]")
FORMULA = "$$"

# The ways an HTML block begins (CommonMark, "HTML blocks"): raw text, whose tag ends it; marks with an end of their own; the
# tags of a block; and any other tag alone on its line, which never interrupts a paragraph.
RAW_HTML = re.compile(r"^ {0,3}<(script|pre|style|textarea)(?:[\s>]|$)", re.IGNORECASE)
HTML_END_BY_BEGINNING = {"<!--": "-->", "<?": "?>", "<![CDATA[": "]]>", "<!": ">"}
BLOCK_TAG = re.compile(
    r"^ {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div"
    r"|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu"
    r"|menuitem|nav|noframes|ol|optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)"
    r"(?:\s|/?>|$)", re.IGNORECASE)
LONE_TAG = re.compile(
    r"^ {0,3}(?:<[a-z][a-z0-9-]*(?:\s+[a-z_:][\w.:-]*(?:\s*=\s*(?:[^\s\"'=<>`]+|'[^']*'|\"[^\"]*\"))?)*\s*/?>"
    r"|</[a-z][a-z0-9-]*\s*>)\s*$", re.IGNORECASE)
TAG = re.compile(r"<!--.*?-->|<(?P<slash>/?)(?P<name>[a-z][a-z0-9-]*)(?:\"[^\"]*\"|'[^']*'|[^>\"'])*>",
                 re.IGNORECASE | re.DOTALL)
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
# The tags that are invisible by themselves.
UNSEEN_TAGS = {"a", "article", "aside", "br", "center", "div", "footer", "header", "hr", "main", "nav", "p", "section", "span", "wbr"}
# The tags inside a line of text; the drawn page puts nothing between their text and the text beside them.
INLINE_TAGS = {"a", "abbr", "b", "bdo", "cite", "code", "del", "dfn", "em", "i", "ins", "kbd", "mark", "q", "s", "samp", "small",
               "span", "strike", "strong", "sub", "sup", "time", "tt", "u", "var", "wbr"}
IMAGE_ALT = re.compile(r"\salt\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.IGNORECASE)

# The least share of words that an element and its rewritten version share.
LEAST_SHARED_WORDS = 0.4
LONGEST_NAME = 60
# The line above each element of an approved text whose markdown alone would read otherwise, such as a row without its table.
# An `unapproved` element is there only to tell apart two equal ones, of which a person approved one.
BOUNDARY = "<!-- {state} {kind}, depth {depth}, margin {margin} -->"
BOUNDARY_LINE = re.compile(r"^<!-- (?P<state>approved|unapproved) (?P<kind>\w+), depth (?P<depth>\d+), margin (?P<margin>\d+) -->$")


@dataclass
class Line:
    number: int
    text: str


@dataclass
class Block:
    """A piece of markdown while it is read. `above` and `below` hold its dividing lines, definitions and invisible tags."""
    kind: str
    lines: list[Line]
    meaning: str
    margin_columns: int = 0
    above: list[Line] = field(default_factory=list)
    below: list[Line] = field(default_factory=list)
    children: list[Block] = field(default_factory=list)

    def last_inside(self) -> Block:
        return self.children[-1].last_inside() if self.children else self


@dataclass(frozen=True)
class Element:
    """`first` and `last` are its lines in the text it comes from, counted from 0. `margin_columns` is the width that the
    list around it takes at the left of its lines. `is_approved` is no for an `unapproved` element of an approved text."""
    kind: str
    depth: int
    first: int
    last: int
    text: str
    meaning: str
    margin_columns: int
    name: str
    is_approved: bool = True

    @property
    def key(self) -> tuple[str, int, str]:
        return self.kind, self.depth, self.meaning


@dataclass(frozen=True)
class Comparison:
    """An element of a section beside its approved version: `approved` when they are equal, `changed` when a similar one was
    approved, `new` without an approved version, `removed` when only the approved version is left."""
    id: str
    status: str
    current: Element | None
    approved: Element | None


@dataclass(frozen=True)
class ApprovedText:
    """An approved text as people read it, and its elements."""
    text: str
    elements: tuple[Element, ...]


# ---------------------------------------------------------------------------------------------------------------------
# Reading markdown.

def indentation_of(text: str) -> int:
    return len(text) - len(text.lstrip(" "))


def with_spaces(text: str) -> str:
    """The line with the tabs of its indentation as spaces."""
    words = text.lstrip(" \t")
    return text[:len(text) - len(words)].expandtabs(4) + words


def cells(row_text: str) -> list[str]:
    inner_text = row_text.strip()
    pieces = CELL_BORDER.split(inner_text[1:] if inner_text.startswith("|") else inner_text)
    if len(pieces) > 1 and not pieces[-1].strip():
        pieces.pop()
    return [piece.strip() for piece in pieces]


def is_table_start(lines: list[Line], index: int) -> bool:
    if index + 1 >= len(lines) or not CELL_BORDER.search(lines[index].text):
        return False
    delimiter_text = lines[index + 1].text
    return bool(DELIMITER_ROW.match(delimiter_text)) and len(cells(delimiter_text)) == len(cells(lines[index].text))


def html_beginning(text: str) -> str | None:
    """The mark that begins a comment, an instruction, a declaration or a CDATA block, None for any other line."""
    words = text.lstrip(" ")
    if indentation_of(text) > 3:
        return None
    return next((beginning for beginning in HTML_END_BY_BEGINNING
                 if words.startswith(beginning) and (beginning != "<!" or words[2:3].isalpha())), None)


def interrupts_paragraph(lines: list[Line], index: int) -> bool:
    """Whether the line begins a block of its own right under a line of a paragraph."""
    text = lines[index].text
    list_item = LIST_ITEM.match(text)
    is_list_start = bool(list_item and (list_item["words"] or "").strip()
                         and (not list_item["marker"][0].isdigit() or list_item["marker"][:-1] == "1"))
    return bool(is_list_start or FENCE.match(text) or QUOTE.match(text) or RULE.match(text) or INDENTED_HEADING.match(text)
                or RAW_HTML.match(text) or BLOCK_TAG.match(text) or html_beginning(text) or is_table_start(lines, index))


def next_blank(lines: list[Line], index: int) -> int:
    while index < len(lines) and lines[index].text.strip():
        index += 1
    return index


def without_code(lines: list[Line]) -> str:
    """The text of an HTML block with spaces in place of its markdown code, where a tag is only an example. Markdown begins
    after a blank line and ends at the next line that begins HTML."""
    line_texts: list[str] = []
    is_html, fence_mark = True, None
    for index, line in enumerate(lines):
        text = line.text.lstrip()
        if fence_mark:
            fence_mark = None if closes_fence(text, fence_mark) else fence_mark
            text = ""
        elif not text.strip():
            is_html = False
        elif not is_html:
            is_after_blank = not lines[index - 1].text.strip()
            is_html = bool(RAW_HTML.match(text) or BLOCK_TAG.match(text) or html_beginning(text)
                           or is_after_blank and LONE_TAG.match(text))
            if not is_html and (fence := FENCE.match(text)):
                fence_mark, text = fence[1], ""
            elif not is_html:
                text = CODE_SPAN.sub(lambda code: " " * len(code[0]), text)
        line_texts.append(text)
    return "\n".join(line_texts)


def html_end(lines: list[Line], index: int) -> int:
    """The index after the HTML block that begins at `index`: after the line that closes the outermost tag opened on its first
    line, blank lines included, or at the next blank line when that tag never closes."""
    text = "\n".join(line.text for line in lines[index:])
    raw_tag, beginning = RAW_HTML.match(text), html_beginning(lines[index].text)
    if raw_tag or beginning:
        end_mark = f"</{raw_tag[1].lower()}>" if raw_tag else HTML_END_BY_BEGINNING[beginning]
        end = text.lower().find(end_mark.lower(), indentation_of(text) + len(beginning or ""))
        return next_blank(lines, index) if end < 0 else index + text.count("\n", 0, end) + 1
    text = without_code(lines[index:])
    open_tags: list[str] = []
    n_of_lines = 0  # up to the line that closed the last open tag
    for tag in TAG.finditer(text):
        n_of_lines_above = text.count("\n", 0, tag.start())
        if not open_tags and n_of_lines_above >= max(n_of_lines, 1):
            break
        name = (tag["name"] or "").lower()
        if not name or name in VOID_TAGS or tag[0].endswith("/>"):
            continue
        if not tag["slash"]:
            open_tags.append(name)
        elif name in open_tags:
            # It closes the tags inside it that were left open too.
            del open_tags[len(open_tags) - 1 - open_tags[::-1].index(name):]
            n_of_lines = text.count("\n", 0, tag.end()) + 1 if not open_tags else n_of_lines
    return index + n_of_lines if n_of_lines and not open_tags else next_blank(lines, index)


def is_unseen(lines: list[Line]) -> bool:
    text = "\n".join(line.text for line in lines)
    return not TAG.sub(lambda tag: "" if (tag["name"] or "").lower() in UNSEEN_TAGS else tag[0], text).strip()


def closes_fence(text: str, fence_mark: str) -> bool:
    fence = FENCE.match(text)
    return bool(fence and fence[1].startswith(fence_mark) and not fence[2].strip())


def fence_end(lines: list[Line], index: int) -> int:
    fence_mark = FENCE.match(lines[index].text)[1]
    return next((line_index + 1 for line_index in range(index + 1, len(lines))
                 if closes_fence(lines[line_index].text, fence_mark)), len(lines))


def paragraph_end(lines: list[Line], index: int) -> int:
    first_words = lines[index].text.lstrip()
    if first_words.startswith(FORMULA) and FORMULA not in first_words[len(FORMULA):]:
        # A formula on lines of its own holds lines of any form, up to its closing mark.
        index = next((line_index for line_index in range(index + 1, len(lines)) if FORMULA in lines[line_index].text), index)
    index += 1
    while index < len(lines) and lines[index].text.strip() and not interrupts_paragraph(lines, index):
        index += 1
    return index


def without_blank_end(lines: list[Line]) -> list[Line]:
    last = len(lines)
    while last and not lines[last - 1].text.strip():
        last -= 1
    return lines[:last]


def item_block(lines: list[Line], index: int, margin_columns: int) -> tuple[Block, int]:
    """The list item that begins at `index`, with its children, and the index after it."""
    list_item = LIST_ITEM.match(lines[index].text)
    marker, words = list_item["marker"], list_item["words"] or ""
    n_of_gap_columns = len((list_item["gap"] or " ").expandtabs(4))
    if not words.strip() or n_of_gap_columns > 4:
        # The text begins right after the marker: with more spaces it is indented code.
        words, n_of_gap_columns = " " * (n_of_gap_columns - 1) + words, 1
    width = len(list_item["margin"]) + len(marker) + n_of_gap_columns
    content, end, fence_mark = [Line(lines[index].number, words)], index + 1, None
    while end < len(lines):
        line, line_above = lines[end], content[-1].text
        if fence_mark:
            fence_mark = None if closes_fence(line_above, fence_mark) else fence_mark
        elif fence := FENCE.match(line_above):
            fence_mark = fence[1]
        if not line.text.strip():
            content.append(Line(line.number, ""))
        elif indentation_of(line.text) >= width:
            content.append(Line(line.number, line.text[width:]))
        elif line_above.strip() and not fence_mark and not LIST_ITEM.match(line.text) and not interrupts_paragraph(lines, end):
            # A line of a paragraph may leave out the indentation of its item.
            content.append(Line(line.number, line.text.lstrip()))
        else:
            break
        end += 1
    inner_blocks = blocks(content, margin_columns + width, is_in_item=True)
    n_of_own_blocks = next((position for position, block in enumerate(inner_blocks) if block.kind == "item"), len(inner_blocks))
    last_number = max((line.number for block in inner_blocks[:n_of_own_blocks] for line in (*block.lines, *block.below)),
                      default=content[0].number)
    own_lines = [line for line in content if line.number <= last_number]
    # The number of an ordered item changes with the items above it.
    meaning = "\n".join([f"{'#' + marker[-1] if marker[0].isdigit() else marker} {own_lines[0].text.strip()}",
                         *(line.text.rstrip() for line in own_lines[1:])])
    return Block("item", own_lines, meaning, margin_columns, children=inner_blocks[n_of_own_blocks:]), end


def table_blocks(lines: list[Line], index: int, margin_columns: int) -> tuple[list[Block], int]:
    alignments = [re.sub("-+", "-", cell) for cell in cells(lines[index + 1].text)]
    found = [Block("row", lines[index:index + 2], " | ".join(cells(lines[index].text)) + "\n" + " | ".join(alignments), margin_columns)]
    end = index + 2
    while end < len(lines) and lines[end].text.strip() and not interrupts_paragraph(lines, end):
        found.append(Block("row", [lines[end]], " | ".join(cells(lines[end].text)), margin_columns))
        end += 1
    return found, end


def blocks(lines: list[Line], margin_columns: int = 0, is_in_item: bool = False) -> list[Block]:
    """The blocks of some lines, in order. The first line of an item belongs to it even when it reads as a nested item."""
    found: list[Block] = []
    lines_above: list[Line] = []
    index = 0
    while index < len(lines):
        text = lines[index].text
        if not text.strip():
            index += 1
            continue
        if RULE.match(text) or DEFINITION.match(text):
            (found[-1].last_inside().below if found else lines_above).append(lines[index])
            index += 1
            continue
        if LIST_ITEM.match(text) and not (is_in_item and index == 0):
            new_block, end = item_block(lines, index, margin_columns)
            new_blocks = [new_block]
        elif is_table_start(lines, index):
            new_blocks, end = table_blocks(lines, index, margin_columns)
        else:
            kind, end = "paragraph", index + 1
            if FENCE.match(text):
                kind, end = "code", fence_end(lines, index)
            elif indentation_of(text) > 3:
                kind = "code"
                while end < len(lines) and (not lines[end].text.strip() or indentation_of(lines[end].text) > 3):
                    end += 1
            elif QUOTE.match(text):
                kind = "quote"
                while end < len(lines) and lines[end].text.strip() and (
                        QUOTE.match(lines[end].text) or not interrupts_paragraph(lines, end)):
                    end += 1
            elif RAW_HTML.match(text) or BLOCK_TAG.match(text) or html_beginning(text) or LONE_TAG.match(text):
                kind, end = "html", html_end(lines, index)
            elif not INDENTED_HEADING.match(text):
                end = paragraph_end(lines, index)
            block_lines = without_blank_end(lines[index:end])
            if kind == "html" and is_unseen(block_lines):
                (found[-1].last_inside().below if found else lines_above).extend(block_lines)
                index = end
                continue
            new_blocks = [Block(kind, block_lines, meaning_of(kind, block_lines), margin_columns)]
        new_blocks[0].above, lines_above = lines_above, []
        found += new_blocks
        index = end
    if lines_above:
        # A section of dividing lines, definitions and invisible tags.
        found.append(Block("paragraph", lines_above, meaning_of("paragraph", lines_above), margin_columns))
    return found


def meaning_of(kind: str, lines: list[Line]) -> str:
    if kind == "paragraph":
        return "\n".join(line.text.strip() for line in lines)
    fence = FENCE.match(lines[0].text) if kind == "code" else None
    if fence and len(lines) > 1 and closes_fence(lines[-1].text, fence[1]):
        # A block left open to the end of its section reads like a closed one.
        lines = without_blank_end(lines[:-1])
    return "\n".join(line.text.rstrip() for line in lines)


def property_blocks(lines: list[Line]) -> tuple[list[Block], int]:
    """The properties of the YAML front matter at the start of a file, with its `---` lines above the first and below the last,
    and the number of its lines: none without a front matter."""
    if lines[0].text.rstrip() != "---":
        return [], 0
    last = next((index for index in range(1, len(lines)) if lines[index].text.rstrip() in ("---", "...")), None)
    if last is None:
        return [], 0
    lines_by_property: list[list[Line]] = []
    for line in lines[1:last]:
        if lines_by_property and not (PROPERTY.match(line.text) and any(PROPERTY.match(above.text) for above in lines_by_property[-1])):
            lines_by_property[-1].append(line)
        else:
            lines_by_property.append([line])
    found = [Block("property", property_lines, meaning_of("property", without_blank_end(property_lines)))
             for property_lines in lines_by_property or [[]]]
    found[0].above, found[-1].below = [lines[0]], [lines[last]]
    return found, last + 1


@lru_cache(maxsize=4096)
def elements(text: str, is_top_of_file: bool) -> tuple[Element, ...]:
    """The elements of a section's text without its heading, in order, each item before its children."""
    source_lines = text.split("\n")
    lines = [Line(number, with_spaces(line)) for number, line in enumerate(source_lines)]
    properties, n_of_property_lines = property_blocks(lines) if is_top_of_file else ([], 0)
    found: list[Element] = []

    def add(block: Block, depth: int) -> None:
        numbers = [line.number for line in (*block.above, *block.lines, *block.below)]
        first, last = numbers[0], numbers[-1]
        found.append(Element(block.kind, depth, first, last, "\n".join(source_lines[first:last + 1]), whole_meaning(block),
                             block.margin_columns, name_of(block)))
        for child in block.children:
            add(child, depth + 1)

    for block in [*properties, *blocks(lines[n_of_property_lines:])]:
        add(block, 0)
    return tuple(found)


def whole_meaning(block: Block) -> str:
    """The meaning of a block with the dividing lines and the definitions that belong to it. A property
    leaves out the `---` lines around the front matter, so that one more property at the end leaves the one above as it was."""
    if block.kind == "property":
        return block.meaning
    parts, number_above = [*(line.text.strip() for line in block.above), block.meaning], block.lines[-1].number
    for line in block.below:
        # Right under a paragraph `---` makes it a heading; after a blank line it divides.
        parts.append(("\n" if line.number > number_above + 1 else "") + line.text.strip())
        number_above = line.number
    return "\n".join(parts)


# ---------------------------------------------------------------------------------------------------------------------
# The name of an element on a button and in a message.

def name_of(block: Block) -> str:
    """The first words of a block as plain text, or its text as written when it has no words."""
    line_texts = [line.text for line in block.lines if line.text.strip()]
    if block.kind in ("item", "quote"):
        # Its first paragraph alone.
        line_texts = [line.text for line in block.lines[:next_blank(block.lines, 0)]]
    elif block.kind == "html":
        # A tag may take several lines.
        line_texts = without_tags("\n".join(line_texts)).split("\n")
    if block.kind == "code" and line_texts and FENCE.match(line_texts[0]):
        line_texts = [text for text in line_texts[1:2] if not FENCE.match(text)] or line_texts[:1]
    elif block.kind == "row":
        line_texts = [", ".join(filter(None, cells(line_texts[0])))]
    words = one_line(line_texts if block.kind == "code" else (unescape(plain_words(line_text)) for line_text in line_texts))
    words = words or one_line(line.text for line in (*block.above, *block.lines))
    if len(words) <= LONGEST_NAME:
        return words
    shown_words = words[:LONGEST_NAME - 1]
    last_space = shown_words.rfind(" ")
    return (shown_words[:last_space] if last_space > LONGEST_NAME // 2 else shown_words).rstrip(" ,;:.") + "…"


def one_line(line_texts) -> str:
    return " ".join(" ".join(line_texts).split())


def words_of_tag(tag: re.Match) -> str:
    """The text that stands for a tag in a name: the description of an image, and the tag itself where HTML has no such tag."""
    name = (tag["name"] or "").lower()
    if name == "img":
        alt = IMAGE_ALT.search(tag[0])
        return f" {alt[1] or alt[2] or ''} " if alt else " "
    if name in INLINE_TAGS:
        return ""
    is_known = name in VOID_TAGS or name in ("picture", "script", "style", "pre", "ruby", "rt", "rp") or BLOCK_TAG.match(f"<{name}>")
    return " " if is_known else tag[0]


def without_tags(text: str) -> str:
    """The text without its tags. A tag in a code span is an example, and stays."""
    pieces, end = [], 0
    for code in CODE_SPAN.finditer(text):
        pieces += [TAG.sub(words_of_tag, text[end:code.start()]), code[0]]
        end = code.end()
    return "".join([*pieces, TAG.sub(words_of_tag, text[end:])])


def plain_words(text: str) -> str:
    text = re.sub(r"^\s*(?:>\s*)*(?:(?:[-*+]|\d{1,9}[.)])\s+)?(?:\[[ xX]\]\s+)?(?:#+\s+)?", "", text)
    text = re.sub("<!--|-->", " ", without_tags(text))
    text = re.sub(r"!\[([^\[\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"!?\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # A sign without its pair, as in `src/**`, stays.
    return re.sub(r"(?<![\w/*])(`+|\*\*|__|~~|\*|_)(?=\S)(.*?\S)\1(?!\w)", r"\2", text)


# ---------------------------------------------------------------------------------------------------------------------
# The approved text of a section: the whole text, or some of its elements under its heading.

def split_heading(text: str, is_top_of_file: bool) -> tuple[str, str]:
    """The heading line of a section's text, "" at the top of a file, and the text under it."""
    if is_top_of_file:
        return "", text
    heading, _, body = text.partition("\n")
    return heading, body


def element_from(text: str, kind: str, depth: int, margin_columns: int) -> Element:
    """One element from its own lines, which alone may read as another kind: a row outside its table is a paragraph."""
    lines = [with_spaces(line) for line in text.split("\n")]
    text_without_list = "\n".join(line[min(margin_columns, indentation_of(line)):] for line in lines)
    if kind == "property":
        found = elements(f"---\n{text_without_list}\n---", True)
    else:
        found = elements(text_without_list, False)
        if kind == "row" and found and found[0].kind != "row":
            n_of_cells = len(cells(lines[0]))
            found = elements(f"|{' |' * n_of_cells}\n|{' - |' * n_of_cells}\n{text_without_list}", False)[1:]
    is_read_back = len(found) == 1 and found[0].kind == kind
    return Element(kind, depth, 0, len(lines) - 1, text, found[0].meaning if is_read_back else text_without_list, margin_columns,
                   found[0].name if is_read_back else one_line(lines)[:LONGEST_NAME])


def own_text(element: Element) -> str:
    """The lines of an element for an approved text, which writes the `---` lines around the front matter anew."""
    if element.kind != "property":
        return element.text
    lines = element.text.split("\n")
    lines = lines[1:] if lines[0].rstrip() == "---" else lines
    return "\n".join(lines[:-1] if lines and lines[-1].rstrip() in ("---", "...") else lines)


@lru_cache(maxsize=4096)
def read_approved(text: str, is_top_of_file: bool) -> ApprovedText:
    heading, body = split_heading(text, is_top_of_file)
    n_of_heading_lines = 0 if is_top_of_file else 1
    if not BOUNDARY_LINE.match(body.lstrip("\n").partition("\n")[0]):
        return ApprovedText(text, tuple(moved(element, n_of_heading_lines) for element in elements(body, is_top_of_file)))
    pieces: list[tuple[re.Match, list[str]]] = []
    for line in body.lstrip("\n").split("\n"):
        if boundary := BOUNDARY_LINE.match(line):
            pieces.append((boundary, []))
        else:
            pieces[-1][1].append(line)
    shown_lines, found = [heading] * n_of_heading_lines, []
    for index, (boundary, piece_lines) in enumerate(pieces):
        if index + 1 < len(pieces):
            piece_lines.pop()  # the blank line above the next boundary
        element = element_from("\n".join(piece_lines), boundary["kind"], int(boundary["depth"]), int(boundary["margin"]))
        if boundary["state"] == "unapproved":
            found.append(replace(element, is_approved=False))
            continue
        shown_lines += [""] if shown_lines else []
        found.append(moved(element, len(shown_lines)))
        shown_lines += piece_lines
    return ApprovedText("\n".join(shown_lines), tuple(found))


def moved(element: Element, n_of_lines: int) -> Element:
    return replace(element, first=element.first + n_of_lines, last=element.last + n_of_lines)


def write_approved(heading: str, kept_elements: list[Element]) -> str:
    """The approved text that holds these elements under `heading` ("" at the top of a file): plain markdown when it reads back
    as the same elements, otherwise each one under a line that says its kind."""
    body, kind_above = "", ""
    for element in kept_elements:
        is_same_block = element.kind == kind_above and element.kind in ("item", "row", "property")
        if kind_above == "property" and not is_same_block:
            body += "\n---"
        if kind_above:
            body += "\n" if is_same_block else "\n\n"
        if element.kind == "property" and not is_same_block:
            body += "---\n"
        body += own_text(element)
        kind_above = element.kind
    body += "\n---" if kind_above == "property" else ""
    plain_text = "\n\n".join(filter(None, (heading, body)))
    # The store reads its texts through `normal`, which drops the indentation of the first line.
    plain_elements = read_approved(normal(plain_text), not heading).elements
    if all(element.is_approved for element in kept_elements) and [
            element.key for element in plain_elements] == [element.key for element in kept_elements]:
        return plain_text
    return "\n\n".join([*filter(None, [heading]), *(
        BOUNDARY.format(state="approved" if element.is_approved else "unapproved", kind=element.kind, depth=element.depth,
                        margin=element.margin_columns) + "\n" + own_text(element) for element in kept_elements)])


# ---------------------------------------------------------------------------------------------------------------------
# The comparison of a section with its approved text.

@lru_cache(maxsize=1024)
def compare(text: str, approved_text: str, is_top_of_file: bool) -> tuple[Comparison, ...]:
    """The comparison of a section's `text` with its approved text. `first` and `last` count the lines from the heading of
    each text."""
    return compare_elements(read_approved(text, is_top_of_file).elements,
                            read_approved(approved_text, is_top_of_file).elements if approved_text else ())


def compare_elements(current_elements: tuple[Element, ...], approved_elements: tuple[Element, ...]) -> tuple[Comparison, ...]:
    """Each element beside its approved version, in their order, a removed one where it stood."""
    pairs: list[tuple[Element | None, Element | None]] = []

    def add_gap(current_gap: tuple[Element, ...], approved_gap: tuple[Element, ...]) -> None:
        next_current = next_approved = 0
        for current_index, approved_index in [*similar_pairs(current_gap, approved_gap), (len(current_gap), len(approved_gap))]:
            pairs.extend((None, element) for element in approved_gap[next_approved:approved_index])
            pairs.extend((element, None) for element in current_gap[next_current:current_index])
            pairs.extend(zip(current_gap[current_index:current_index + 1], approved_gap[approved_index:approved_index + 1]))
            next_current, next_approved = current_index + 1, approved_index + 1

    next_current = next_approved = 0
    for current_index, approved_index in equal_pairs(current_elements, approved_elements):
        add_gap(current_elements[next_current:current_index], approved_elements[next_approved:approved_index])
        pairs.append((current_elements[current_index], approved_elements[approved_index]))
        next_current, next_approved = current_index + 1, approved_index + 1
    add_gap(current_elements[next_current:], approved_elements[next_approved:])
    pairs = [(current, approved if approved and approved.is_approved else None) for current, approved in pairs
             if current or approved.is_approved]

    # The loop counts the removed ones after all the others, so that an id never moves from one to the other.
    n_of_equal_by_words: Counter = Counter()
    ids_by_position = {}
    for position in sorted(range(len(pairs)), key=lambda position: pairs[position][0] is None):
        element = pairs[position][0] or pairs[position][1]
        words = f"{element.kind}\n{element.meaning}"
        n_of_equal_by_words[words] += 1
        digest = hashlib.sha256(words.encode("utf-8", "surrogatepass")).hexdigest()[:12]
        ids_by_position[position] = digest if n_of_equal_by_words[words] == 1 else f"{digest}-{n_of_equal_by_words[words]}"
    return tuple(Comparison(ids_by_position[position], status_of(current, approved), current, approved)
                 for position, (current, approved) in enumerate(pairs))


def status_of(current: Element | None, approved: Element | None) -> str:
    if current is None:
        return "removed"
    if approved is None:
        return "new"
    return "approved" if current.key == approved.key else "changed"


def equal_pairs(current_elements: tuple[Element, ...], approved_elements: tuple[Element, ...]) -> list[tuple[int, int]]:
    """The indexes of the longest common subsequence of two lists of elements."""
    current_keys, approved_keys = [element.key for element in current_elements], [element.key for element in approved_elements]
    n_of_shortest = min(len(current_keys), len(approved_keys))
    n_of_first = next((index for index in range(n_of_shortest) if current_keys[index] != approved_keys[index]), n_of_shortest)
    n_of_last = next((back for back in range(n_of_shortest - n_of_first)
                      if current_keys[-1 - back] != approved_keys[-1 - back]), n_of_shortest - n_of_first)
    middle_pairs = best_alignment([
        [float(current_key == approved_key) for approved_key in approved_keys[n_of_first:len(approved_keys) - n_of_last]]
        for current_key in current_keys[n_of_first:len(current_keys) - n_of_last]])
    return [*((index, index) for index in range(n_of_first)),
            *((current_index + n_of_first, approved_index + n_of_first) for current_index, approved_index in middle_pairs),
            *((len(current_keys) - back, len(approved_keys) - back) for back in range(n_of_last, 0, -1))]


def similar_pairs(current_gap: tuple[Element, ...], approved_gap: tuple[Element, ...]) -> list[tuple[int, int]]:
    """The indexes of the elements rewritten in place: of the same kind, with enough of the same words."""
    if not current_gap or not approved_gap:
        return []
    current_words, approved_words = ([set(re.findall(r"\w+", element.meaning.casefold())) for element in gap]
                                     for gap in (current_gap, approved_gap))

    def likeness(current_index: int, approved_index: int) -> float:
        current, approved = current_gap[current_index], approved_gap[approved_index]
        if current.kind != approved.kind or not approved.is_approved:
            return 0
        if current.meaning == approved.meaning:
            return 1
        n_of_words = len(current_words[current_index]) + len(approved_words[approved_index])
        n_of_shared_words = len(current_words[current_index] & approved_words[approved_index])
        share = 2 * n_of_shared_words / n_of_words if n_of_words else 0
        return share if share >= LEAST_SHARED_WORDS else 0

    return best_alignment([[likeness(current_index, approved_index) for approved_index in range(len(approved_gap))]
                           for current_index in range(len(current_gap))])


def best_alignment(likenesses: list[list[float]]) -> list[tuple[int, int]]:
    """The pairs of row and column of a table of likenesses, both rising, with the greatest sum, never with a likeness of 0."""
    n_of_rows, n_of_columns = len(likenesses), len(likenesses[0]) if likenesses else 0
    # The greatest sum from each row and column to the end.
    sums = [[0.0] * (n_of_columns + 1) for _ in range(n_of_rows + 1)]
    for row in range(n_of_rows - 1, -1, -1):
        sums_here, sums_below = sums[row], sums[row + 1]
        for column in range(n_of_columns - 1, -1, -1):
            sums_here[column] = max(sums_below[column], sums_here[column + 1])
            if likenesses[row][column]:
                sums_here[column] = max(sums_here[column], sums_below[column + 1] + likenesses[row][column])
    pairs, row, column = [], 0, 0
    while row < n_of_rows and column < n_of_columns:
        likeness = likenesses[row][column]
        if likeness and sums[row][column] == sums[row + 1][column + 1] + likeness:
            pairs.append((row, column))
            row, column = row + 1, column + 1
        elif sums[row][column] == sums[row + 1][column]:
            row += 1
        else:
            column += 1
    return pairs

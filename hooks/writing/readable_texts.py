"""Find the texts a person reads inside a JSON file, the strings of a code file and the attributes of an HTML page.

A label, a tooltip or an error message lives in a string of the code, and a description may live in a JSON file: the
writing rules hold there as in a document. `readable_texts` returns them line by line and leaves out the rest:

- JSON keys, and the values of `UNREAD_KEYS`, which a program runs or which quote somebody;
- Python docstrings, raw strings, regular expressions, and the strings of a test, which are its material;
- a list of words the code splits (`LIST_OF_WORDS`);
- every line without the shape of a sentence (`is_sentence`): a selector, a command, a path, a style, a single word.

The files are read with small scanners, never parsed: an edit can leave a file broken for a moment, and a hook has no
parser for JavaScript.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import NamedTuple

JSON_SUFFIXES = {".json", ".jsonc"}
SCRIPT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
HTML_SUFFIXES = {".html", ".htm"}
# The values a program runs, and the words of somebody else, which the agent copies as they are.
UNREAD_KEYS = {"command", "pattern", "matcher", "regex", "query", "prompt", "input", "quote", "transcript"}
TEST_FOLDERS = {"test", "tests", "__tests__", "evals", "fixtures"}

JSON_STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"(\s*:)?')
PYTHON_STRING = re.compile(r"""(?P<prefix>\b[A-Za-z]{1,2})?(?P<quote>\"{3}|'{3}|"|')""")
PYTHON_COMMENT = re.compile(r"#[^\n]*")
SCRIPT_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
SCRIPT_REGEX = re.compile(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*")
SCRIPT_BLOCK = re.compile(r"<script\b(?![^>]*\btype=\"application/)[^>]*>(.*?)</script>", re.S | re.I)
STRING_BODY_BY_QUOTE = {
    '"""': re.compile(r'(?:[^\\]|\\.)*?(?=""")', re.S), "'''": re.compile(r"(?:[^\\]|\\.)*?(?=''')", re.S),
    '"': re.compile(r'(?:[^"\\\n]|\\.)*(?=")', re.S), "'": re.compile(r"(?:[^'\\\n]|\\.)*(?=')", re.S)}
# After one of these, a slash opens a regular expression; after a name or a closing bracket it divides.
BEFORE_REGEX = set("(,=:[!&|?{};+>") | {""}
# After one of these, a triple-quoted string at the start of a line is an argument or a value, not a docstring.
BEFORE_VALUE = set("(,=+[{%")
# Strings with only this between them make one text.
JOINT = re.compile(r"[\s+\\]*")
# The call after a string of words the code takes one by one, such as the stop words of a search.
LIST_OF_WORDS = re.compile(r"\s*\)?\s*\.split\(")
ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|(.))", re.S)
# The value put in a sentence, which stands there as a noun would.
PYTHON_VALUE = re.compile(r"\{[^{}\n;]*\}|%[sd]")

READ_ATTRIBUTE = re.compile(r"""\b(?:aria-label|aria-description|aria-roledescription|data-tip|title|placeholder|alt|label)="""
                            r"""(?:"([^"<>]*)"|'([^'<>]*)')""", re.I)
UNSEEN_MARKUP = re.compile(r"<!--.*?-->|<(style|svg)\b.*?</\1>|/\*.*?\*/", re.S | re.I)
INLINE_TAG = re.compile(r"</?(?:a|abbr|b|bdi|code|em|i|kbd|mark|q|s|small|span|strong|sub|sup|time|u|var)\b[^<>]*>", re.I)
ANY_TAG = re.compile(r"<[^<>]*>?")
JSX_TEXT = re.compile(r">([^<>{}]+)<")

INLINE_CODE = re.compile(r"`[^`\n]*`")
WORD = re.compile(r"[^\W\d_][\w'’-]*")
PLAIN_TOKEN = re.compile(r"[\"'“‘«(]*(?:[^\W\d_][\w'’-]*(?:/[^\W\d_]+)?|\d[\d.,:]*%?)[\"'”’»).,:;!?…]*|[—–&…]")
CODE_SIGN = re.compile(r"[{}<>=\\|]|&&|::|\$\w|;\s*$|(?:^|\s)--?[A-Za-z]")
MIN_SHARE_OF_PLAIN_TOKENS = 0.6


class Readable(NamedTuple):
    """A string of a file, with the place of its source."""
    start: int
    end: int
    text: str


def unescaped(source: str) -> str:
    """A string's text, from its source in Python or JavaScript."""
    text_by_letter = {"n": "\n", "t": " ", "r": "", "\n": ""}
    return ESCAPE.sub(lambda escape: chr(int(escape[1], 16)) if escape[1] else text_by_letter.get(escape[2], escape[2]), source)


def last_sign_before(code: str, position: int) -> str:
    while position > 0 and code[position - 1].isspace():
        position -= 1
    return code[position - 1:position]


def starts_its_line(code: str, position: int) -> bool:
    return not code[code.rfind("\n", 0, position) + 1:position].strip()


def json_strings(source: str) -> list[Readable]:
    strings, key = [], ""
    for match in JSON_STRING.finditer(source):
        try:
            text = json.loads(f'"{match[1]}"')
        except ValueError:
            text = match[1]
        if match[2]:
            key = text
        elif key not in UNREAD_KEYS:
            strings.append(Readable(match.start(), match.end(), text))
    return strings


def python_strings(code: str) -> list[Readable]:
    strings, position = [], 0
    next_token = re.compile(r"#|" + PYTHON_STRING.pattern)
    while token := next_token.search(code, position):
        if token[0] == "#":
            position = PYTHON_COMMENT.match(code, token.start()).end()
            continue
        body = STRING_BODY_BY_QUOTE[token["quote"]].match(code, token.end())
        if not body:
            position = token.end()
            continue
        position = body.end() + len(token["quote"])
        is_docstring = len(token["quote"]) == 3 and starts_its_line(code, token.start()) \
            and last_sign_before(code, token.start()) not in BEFORE_VALUE
        if not is_docstring and "r" not in (token["prefix"] or "").lower():
            strings.append(Readable(token.start(), position, PYTHON_VALUE.sub(" it ", unescaped(body[0]))))
    return strings


def template_string(code: str, start: int) -> tuple[Readable, list[Readable]]:
    """The template string that opens at `start`, with a noun in place of each value, and the strings inside its values."""
    text, inner_strings, position = "", [], start + 1
    while position < len(code) and code[position] != "`":
        if code[position] == "\\":
            text += unescaped(code[position:position + 2])
            position += 2
        elif code.startswith("${", position):
            value_strings, closing = script_strings(code, position + 2, is_value=True)
            inner_strings += value_strings
            text += " it "
            position = closing + 1
        else:
            text += code[position]
            position += 1
    return Readable(start, position + 1, text), inner_strings


def script_strings(code: str, position: int = 0, is_value: bool = False) -> tuple[list[Readable], int]:
    """The strings of JavaScript or TypeScript from `position` on, and the place the reading stopped at: the end, or the
    closing brace of a value of a template string."""
    strings, depth = [], 0
    next_token = re.compile(r"[\"'`/{}]")
    while token := next_token.search(code, position):
        sign, position = token[0], token.start()
        if sign == "}" and is_value and not depth:
            return strings, position
        if sign in "{}":
            depth += 1 if sign == "{" else -1
        elif sign == "`":
            template, inner_strings = template_string(code, position)
            strings += [template, *inner_strings]
            position = template.end
            continue
        elif sign == "/":
            comment_or_regex = SCRIPT_COMMENT.match(code, position)
            if not comment_or_regex and last_sign_before(code, position) in BEFORE_REGEX:
                comment_or_regex = SCRIPT_REGEX.match(code, position)
            if comment_or_regex:
                position = comment_or_regex.end()
                continue
        elif body := STRING_BODY_BY_QUOTE[sign].match(code, position + 1):
            strings.append(Readable(position, body.end() + 1, unescaped(body[0])))
            position = body.end() + 1
            continue
        position += 1
    return strings, len(code)


def joined(strings: list[Readable], code: str) -> list[Readable]:
    """The strings, with each run of them that the code joins into one text as one."""
    texts: list[Readable] = []
    for string in sorted(strings):
        last = texts[-1] if texts else None
        if last and string.start >= last.end and JOINT.fullmatch(code, last.end, string.start):
            texts[-1] = Readable(last.start, string.end, last.text + string.text)
        else:
            texts.append(string)
    return texts


def strings_of(suffix: str, source: str) -> list[Readable]:
    if suffix in JSON_SUFFIXES:
        return json_strings(source)
    if suffix == ".py":
        return joined(python_strings(source), source)
    if suffix in SCRIPT_SUFFIXES:
        jsx_texts = JSX_TEXT.finditer(source) if suffix in {".tsx", ".jsx"} else ()
        return joined(script_strings(source)[0], source) + [Readable(*match.span(), match[1]) for match in jsx_texts]
    if suffix in HTML_SUFFIXES:
        scripts = [string._replace(start=block.start(1) + string.start, end=block.start(1) + string.end)
                   for block in SCRIPT_BLOCK.finditer(source) for string in joined(script_strings(block[1])[0], block[1])]
        attributes = READ_ATTRIBUTE.finditer(SCRIPT_BLOCK.sub(lambda block: " " * len(block[0]), source))
        return scripts + [Readable(*match.span(), html.unescape(match[1] or match[2] or "")) for match in attributes]
    return []


def is_sentence(line: str) -> bool:
    """Whether a line reads as words for a person: two or more, with few signs of code among them."""
    line = INLINE_CODE.sub(" ", line)
    tokens = line.split()
    if len(WORD.findall(line)) < 2 or CODE_SIGN.search(line):
        return False
    return sum(bool(PLAIN_TOKEN.fullmatch(token)) for token in tokens) / len(tokens) >= MIN_SHARE_OF_PLAIN_TOKENS


def lines_of(text: str) -> list[str]:
    """The lines a person reads in a string that may hold HTML: its words and the attributes that show as text."""
    text = UNSEEN_MARKUP.sub("\n", text)
    attributes = [match[1] or match[2] or "" for match in READ_ATTRIBUTE.finditer(text)]
    words = ANY_TAG.sub("\n", INLINE_TAG.sub("", text)) if "<" in text else text
    return [html.unescape(line).strip() for part in (words, *attributes) for line in part.split("\n")]


def is_test(file: Path) -> bool:
    return file.name.startswith("test_") or ".test." in file.name or ".spec." in file.name \
        or not TEST_FOLDERS.isdisjoint(file.parts)


def readable_texts(file_path: str, added_text: str, file_text: str = "") -> list[str]:
    """The lines a person reads in the strings of `added_text`, a part of the file at `file_path`. An edit can start and end
    in the middle of a string: with `file_text`, the whole file after the edit, the strings the edit touches count whole."""
    file = Path(file_path)
    if is_test(file):
        return []
    start = file_text.find(added_text) if added_text else -1
    source, end = (file_text, start + len(added_text)) if start >= 0 else (added_text, len(added_text))
    return [line for string in strings_of(file.suffix.lower(), source) if string.end > max(start, 0) and string.start < end
            and not LIST_OF_WORDS.match(source, string.end) for line in lines_of(string.text) if is_sentence(line)]

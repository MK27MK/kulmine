"""The text of one note of the knowledge base (KB), taken apart and put back together: its id, the fields of its
frontmatter, its body and the links it holds.

A note keeps the same id wherever it is moved and whatever it is called, in the user's version of the KB and in the
agent's: a line `id: k7f3m2q9x4ab` in the frontmatter of a markdown note, `<meta name="kulmine:id">` in an HTML page. The
open Agent Skills format gives a skill (`kb.is_skill_file`) a closed list of fields, and `metadata` for any other: its
`description` is its summary, and its `metadata` holds the id and the aliases. A field `id` in a skill comes from elsewhere
(`ids_of`), and goes at the next write of the id.
Every function returns the text it leaves alone exactly as it was. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import html
import json
import re
import secrets
import unicodedata
import urllib.parse
from collections.abc import Callable

import kb

ID_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
ID_LENGTH = 12
OWN_ID = re.compile(rf"[{ID_ALPHABET}]{{{ID_LENGTH}}}")
# The first line of a field: its key at the start of the line. The lines under it belong to the same field.
FIELD = re.compile(r"^([^\s#:-][^:]*?)\s*:(?:\s|$)")
# The parts of a note the user edits and compares one by one, besides its body. `properties` holds the other fields as
# they are written.
INDEX_PARTS = ("summary", "aliases", "properties")
PARTS = (*INDEX_PARTS, "body")

HTML_ID = re.compile(r"""<meta\s+name=["']kulmine:id["']\s+content=["']([^"']+)["']\s*/?>\n?""", re.I)
HTML_START = re.compile(r"<head[^>]*>\n?|<!doctype[^>]*>\n?", re.I)
HTML_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
NOT_WORDS = re.compile(r"<!--.*?-->|<(script|style|head|template)\b.*?</\1>|<[^>]+>", re.S | re.I)

CODE = re.compile(r"^(?P<fence>`{3,}|~{3,}).*?^(?P=fence)`*~*[ \t]*$|`[^`\n]+`", re.S | re.M)
# A wikilink or an embed: its opening, the note it names, and the rest (a heading, an alias, the closing brackets).
WIKILINK = re.compile(r"(!?\[\[)([^\]|#^\\\n]+)([^\]\n]*\]\])")
# A markdown link or image to a file of the KB, `[text](Folder/Note.md#Heading)`.
MARKDOWN_LINK = re.compile(
    r"(?P<opening>!?\[[^\]\n]*\]\()(?P<address><[^>\n]+>|[^)\s]+)(?P<closing>\)|\s+\"[^\"\n]*\"\))")
# A picture or a link in HTML, `<img src="Folder/chart.png">`: its opening up to the address, the address and the quote.
HTML_LINK = re.compile(
    r"""(?P<opening><(?:a|img)\s(?:[^<>"']|"[^"]*"|'[^']*')*?(?<=\s)(?:href|src)\s*=\s*["'])(?P<address>[^"'<>\n]+)"""
    r"""(?P<closing>["'])""", re.I)
WEB_ADDRESS = re.compile(r"^(?:[a-z][a-z\d+.-]*:|//|#)", re.I)


def new_id() -> str:
    return "".join(secrets.choice(ID_ALPHABET) for _ in range(ID_LENGTH))


# ---------------------------------------------------------------------------------------------------------------------
# The frontmatter: fields in the order the user wrote them, each with its own lines.

def split_fields(text: str) -> tuple[list[tuple[str, list[str]]], str]:
    """The fields of the note's frontmatter, each `(key, lines)`, and the note's body. A note without frontmatter has no
    fields. The marks of an editor for Windows (a byte order mark, two characters for a line end) go, since a frontmatter
    is found without them."""
    if text.startswith(("\ufeff", "---\r\n")):
        text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    match = kb.FRONTMATTER.match(text)
    if not match:
        return [], text
    fields: list[tuple[str, list[str]]] = []
    for line in match.group(1).split("\n"):
        key = FIELD.match(line)
        if key or not fields:
            fields.append((key.group(1).strip().casefold() if key else "", [line]))
        else:
            fields[-1][1].append(line)
    return fields, text[match.end():]


def join_fields(fields: list[tuple[str, list[str]]], body: str) -> str:
    if not fields:
        return body
    return "---\n" + "\n".join(line for _, lines in fields for line in lines) + "\n---\n" + body


def with_field(fields: list[tuple[str, list[str]]], key: str, lines: list[str]) -> list[tuple[str, list[str]]]:
    """`fields` with the lines of `key` replaced where they were, added first when there were none, or removed when
    `lines` is empty."""
    if any(name == key for name, _ in fields):
        return [(name, lines if name == key else old) for name, old in fields if name != key or lines]
    return [(key, lines), *fields] if lines else fields


def metadata_of(fields: list[tuple[str, list[str]]]) -> dict[str, str]:
    """The entries of a skill's `metadata`, strings by the format."""
    lines = next((lines for key, lines in fields if key == "metadata"), [])
    return {entry.group(1): kb.unquote(entry.group(2)) for line in lines[1:] if (entry := kb.METADATA_ENTRY.match(line))}


def with_metadata(fields: list[tuple[str, list[str]]], **new_text_by_key: str) -> list[tuple[str, list[str]]]:
    """`fields` with these entries of `metadata`, each where it was or else last; an empty text removes its entry."""
    old_lines = next((lines for key, lines in fields if key == "metadata"), ["metadata:"])
    lines, missing_text_by_key = old_lines[:1], dict(new_text_by_key)
    for line in old_lines[1:]:
        entry = kb.METADATA_ENTRY.match(line)
        key = entry.group(1) if entry else ""
        if key not in new_text_by_key:
            lines.append(line)
        elif text := missing_text_by_key.pop(key, ""):
            lines.append(f"  {key}: {scalar(text)}")
    lines += [f"  {key}: {scalar(text)}" for key, text in missing_text_by_key.items() if text]
    if len(lines) == 1:
        lines = []
    return with_field(fields, "metadata", lines) if any(key == "metadata" for key, _ in fields) or not lines \
        else [*fields, ("metadata", lines)]


def skill_name(name: str) -> str:
    """`name` as the name of a skill: small letters, digits and single hyphens, 64 at most."""
    letters = "".join(character for character in unicodedata.normalize("NFKD", name.casefold())
                      if not unicodedata.combining(character))
    return re.sub(r"[\W_]+", "-", letters).strip("-")[:64].rstrip("-")


NAME_DESCRIPTION = "Use when asked to: {name}."
AUTHOR_USER = "user"


def as_skill(path: str, text: str, old_name: str = "") -> str:
    """The text of a note in the form of the skill at `path`, whose `description` says when to use it by the note's name
    alone. The fields the format lacks go into `metadata`, and so does the author when the user wrote the note: the
    `summary` of the agent's opens with "Know-how". A skill comes back as it was."""
    fields, body = split_fields(text)
    if {"name", "description"} <= {key for key, _ in fields}:
        return text
    frontmatter = kb.frontmatter(text)
    is_agents = str(frontmatter.get("summary") or "").casefold().startswith("know-how")
    metadata = {"author": "" if is_agents else AUTHOR_USER, "aliases": joined_aliases(frontmatter.get("aliases") or []),
                "id": id_of("", text)}
    for key, lines in fields:
        if key and key not in ("summary", "aliases", "id"):
            entries = [lines[0].partition(":")[2].strip().strip("[]"), *(line.strip().removeprefix("- ") for line in lines[1:])]
            metadata[re.sub(r"[^\w-]+", "-", key)] = ", ".join(kb.unquote(entry) for entry in entries if entry)
    skill_fields = [("name", [f"name: {path.split('/')[-2]}"]),
                    ("description", [f"description: {scalar(NAME_DESCRIPTION.format(name=old_name or kb.note_name(path)))}"])]
    return join_fields(with_metadata(skill_fields, **metadata), body)


def as_plain_note(text: str) -> str:
    """The text of a skill in the form of any other note: its description as `summary`, and the entries of its `metadata` as
    fields. Its name stays in the file's name."""
    fields, body = split_fields(text)
    own_text_by_key = kb.frontmatter(text)
    metadata_by_key = {key: entry for key, entry in metadata_of(fields).items()
                       if key not in ("id", "aliases") and (key, entry) != ("author", AUTHOR_USER)}
    plain_fields = [(key, [f"{key}: {scalar(entry)}"]) for key, entry in metadata_by_key.items()]
    plain_fields += [field for field in fields if field[0] not in ("name", "description", "metadata")]
    plain_text = join_fields(plain_fields, body)
    for part in ("aliases", "summary"):
        plain_text = with_part("", plain_text, part, own_text_by_key.get(part) or ([] if part == "aliases" else ""))
    note_id = metadata_of(fields).get("id", "")
    return with_id("", plain_text, note_id) if note_id else plain_text


def fitted(path: str, text: str, old_path: str = "") -> str:
    """The text of a note that comes to `path` from `old_path`, in the form of its new place: the form of a skill, with the
    name of its folder, or the one of any other note."""
    if not kb.is_skill_file(path):
        return as_plain_note(text) if kb.is_skill_file(old_path) else text
    skill_text = as_skill(path, text, kb.note_name(old_path) if old_path else "")
    if old_path and part_of(path, skill_text, "summary") == NAME_DESCRIPTION.format(name=kb.note_name(old_path)) \
            and kb.is_skill_file(old_path):
        # The default description follows the rename.
        skill_text = with_part(path, skill_text, "summary", NAME_DESCRIPTION.format(name=kb.note_name(path)))
    fields, body = split_fields(skill_text)
    name_field = ("name", [f"name: {path.split('/')[-2]}"])
    return skill_text if name_field in fields else join_fields(with_field(fields, *name_field), body)


def joined_aliases(aliases: object) -> str:
    """The aliases as the one string `metadata` has room for."""
    return ", ".join(" ".join(str(alias).replace(",", " ").split()) for alias in aliases if str(alias).strip())  # type: ignore[union-attr]


def scalar(value: str) -> str:
    """`value` as YAML reads it back unchanged."""
    return json.dumps(value, ensure_ascii=False)


def is_html(path: str) -> bool:
    return path.casefold().endswith((".html", ".htm"))


def ids_of(path: str, text: str) -> list[str]:
    """The ids written in the note, its own first. A skill has its own in `metadata`: the field `id` counts only without
    it, since an older kulmine added one to skills, and a note that becomes a skill may bring its own."""
    if is_html(path):
        match = HTML_ID.search(text)
        return [html.unescape(match.group(1))] if match else []
    fields = split_fields(text)[0]
    metadata_id = metadata_of(fields).get("id", "") if kb.is_skill_file(path) else ""
    field_id = next((kb.unquote(lines[0].partition(":")[2]) for key, lines in fields if key == "id"), "")
    return [note_id for note_id in (metadata_id, field_id) if note_id]


def id_of(path: str, text: str) -> str:
    """The note's id; "" when it has none."""
    return next(iter(ids_of(path, text)), "")


def with_id(path: str, text: str, note_id: str) -> str:
    """The note's text with this id, in place of the one it had."""
    if is_html(path):
        bare = HTML_ID.sub("", text, count=1)
        start = max((match.end() for match in HTML_START.finditer(bare[:4000])), default=0)
        return f'{bare[:start]}<meta name="kulmine:id" content="{html.escape(note_id)}">\n{bare[start:]}'
    fields, body = split_fields(text)
    other_fields = [field for field in fields if field[0] != "id"]
    if kb.is_skill_file(path):
        return join_fields(with_metadata(other_fields, id=note_id), body)
    return join_fields([("id", [f"id: {note_id}"]), *other_fields], body)


def own_keys(path: str) -> tuple[str, ...]:
    """The fields of a note with a part of their own, or none to show: a skill's `name` is the one of its folder."""
    return ("id", "summary", "aliases", *(("name", "description") if kb.is_skill_file(path) else ()))


def part_of(path: str, text: str, part: str) -> object:
    """One of `PARTS`: `summary` a string, `aliases` a list of names, `properties` the other fields' lines, `body` the
    text under the frontmatter, for an HTML page all of it."""
    if is_html(path):
        return HTML_ID.sub("", text, count=1) if part == "body" else [] if part == "aliases" else ""
    fields, body = split_fields(text)
    if part == "body":
        return body
    if part == "properties":
        if kb.is_skill_file(path):
            fields = with_metadata(fields, id="", aliases="")
        return "\n".join(line for key, lines in fields if key not in own_keys(path) for line in lines)
    frontmatter = kb.frontmatter(text)
    if part == "aliases":
        return [str(alias) for alias in frontmatter.get("aliases") or []]  # type: ignore[union-attr]
    return str(frontmatter.get("summary") or "")


def with_part(path: str, text: str, part: str, value: object) -> str:
    """The note's text with one part replaced, and the rest exactly as it was. Raises kb.Invalid for properties that would
    break the frontmatter."""
    if part_of(path, text, part) == value:
        return text
    if is_html(path):
        return with_id(path, str(value), id_of(path, text)) if id_of(path, text) else str(value)
    fields, body = split_fields(text)
    if part == "body":
        # Without fields above it, a body that opens like a frontmatter becomes one: the user is writing the fields.
        return join_fields(fields, str(value))
    if part == "summary":
        summary, key = " ".join(str(value).split()), "description" if kb.is_skill_file(path) else "summary"
        return join_fields(with_field(fields, key, [f"{key}: {scalar(summary)}"] if summary else []), body)
    if part == "aliases":
        aliases = [" ".join(str(alias).split()) for alias in value if str(alias).strip()]  # type: ignore[union-attr]
        if kb.is_skill_file(path):
            return join_fields(with_metadata(fields, aliases=joined_aliases(aliases)), body)
        lines = ["aliases:", *(f"  - {scalar(alias)}" for alias in aliases)] if aliases else []
        return join_fields(with_field(fields, "aliases", lines), body)
    lines = [line for line in str(value).split("\n") if line.strip()]
    if any(line.strip() == "---" for line in lines) or lines and not FIELD.match(lines[0]):
        raise kb.Invalid("Write each property on its own line, as name: value.")
    kept = [field for field in fields if field[0] in own_keys(path)]
    typed_fields = split_fields("---\n" + "\n".join(lines) + "\n---\n")[0] if lines else []
    changed_fields = [*kept, *typed_fields]
    if kb.is_skill_file(path):
        metadata = metadata_of(fields)
        changed_fields = with_metadata([*kept, *(field for field in typed_fields if field[0] not in own_keys(path))],
                                       aliases=metadata.get("aliases", ""), id=metadata.get("id", ""))
    return join_fields(changed_fields, body)


def words_of_html(text: str) -> str:
    """The words a reader sees on an HTML page, its title first."""
    title = HTML_TITLE.search(text)
    words = NOT_WORDS.sub(" ", text)
    return html.unescape(" ".join(f"{title.group(1) if title else ''}\n{words}".split()))


# ---------------------------------------------------------------------------------------------------------------------
# Links. A rename rewrites them and a copy into the other version of the KB translates them.

def rewritten_links(text: str, renamed: Callable[[str], str | None]) -> str:
    """The text with each link to a file of the KB naming what `renamed(target)` returns; None leaves the link as it is,
    and so does a link inside code."""
    words_start = 0

    def wikilink(match: re.Match) -> str:
        opening, written, rest = match.groups()
        target = written.strip()
        name = renamed(target)
        if name is None or name == target:
            return match.group(0)
        if opening == "[[" and (kb.skill_of_link(name) or kb.skill_of_link(target)):
            line = text[text.rfind("\n", 0, words_start + match.start()) + 1:]
            rest = with_link_name(rest, target, name, is_in_table=line.lstrip(" \t").startswith("|"))
        return f"{opening}{name}{rest}"

    def link_by_address(match: re.Match) -> str:
        written = match["address"].strip("<>")
        if WEB_ADDRESS.match(written):
            return match.group(0)
        address, mark, heading = written.partition("#")
        target = urllib.parse.unquote(address)
        name = renamed(target)
        if name is None or name == target:
            return match.group(0)
        if target.casefold().endswith(".md") and not name.casefold().endswith(".md"):
            name += ".md"
        return f"{match['opening']}{urllib.parse.quote(name, safe='/')}{mark}{heading}{match['closing']}"

    def in_words(words: str) -> str:
        return HTML_LINK.sub(link_by_address, MARKDOWN_LINK.sub(link_by_address, WIKILINK.sub(wikilink, words)))

    pieces = []
    for code in CODE.finditer(text):
        pieces += [in_words(text[words_start:code.start()]), code.group(0)]
        words_start = code.end()
    return "".join([*pieces, in_words(text[words_start:])])


def with_link_name(rest: str, old_target: str, new_target: str, is_in_table: bool) -> str:
    """The rest of a link whose note was or becomes a skill, with the name to show: the file of every skill is called `SKILL`.
    A link that showed the skill's own name follows it to the new one."""
    old_skill, new_skill = kb.skill_of_link(old_target), kb.skill_of_link(new_target)
    heading, separator, alias = rest.removesuffix("]]").partition("|")
    if separator:
        shown_note, *shown_headings = alias.split(" > ")
        if not old_skill or skill_name(shown_note) != old_skill:
            return rest
        if new_skill:
            # A link that shows the name with its hyphens keeps them.
            new_shown_note = new_skill if "-" in shown_note else new_skill.replace("-", " ")
            return f"{heading}|{' > '.join([new_shown_note, *shown_headings])}]]"
        return heading.removesuffix("\\") + "]]"
    if old_skill:
        return rest
    shown_names = [old_target.split("/")[-1], *filter(None, heading.split("#"))]
    return f"{heading}{chr(92) if is_in_table else ''}|{' > '.join(shown_names)}]]"


def link_targets(text: str) -> list[str]:
    """The files of the KB the text links or embeds, as written, once each."""
    targets: list[str] = []

    def collect(target: str) -> None:
        if target not in targets:
            targets.append(target)

    rewritten_links(text, collect)
    return targets


SHOWN_LINK = re.compile(r"!?\[\[([^\]|#^\\\n]+)[^\]|\n]*?(?:\\?\|([^\]\n]*))?\]\]")


def with_shown_names(text: str) -> str:
    """The text with the shown name of each [[link]] in its place."""
    return SHOWN_LINK.sub(lambda link: link.group(2) or kb.skill_of_link(link.group(1)) or link.group(1).split("/")[-1], text)


def without_links(text: str) -> str:
    """The words of the text as a reader sees them, each link by its shown name, without case or spacing: two texts equal
    here differ in their links alone."""
    return " ".join(with_shown_names(text).split()).casefold()


MARKDOWN_LINK_OR_IMAGE = re.compile(r"!?\[([^\]\n]*)\]\([^)\n]*\)")
TABLE_RULE = re.compile(r"^[ \t]*\|?(?:[ \t]*:?-+:?[ \t]*\|)+[ \t:-]*$", re.MULTILINE)
LINE_MARK = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|>[ \t]?|[-*+][ \t]+(?:\[[ xX]\][ \t]+)?|\d+[.)][ \t]+|(?:```|~~~).*$)", re.MULTILINE)
WORD_MARK = re.compile(r"\*{1,3}|~~|==|`|\$|\||(?<!\w)_+|_+(?!\w)")


def words_of_markdown(text: str) -> str:
    """The words of a note's body without the markdown around them, for a search."""
    shown_text = MARKDOWN_LINK_OR_IMAGE.sub(r"\1", with_shown_names(text))
    return WORD_MARK.sub("", LINE_MARK.sub("", TABLE_RULE.sub("", shown_text)))

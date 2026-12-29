"""Find the headings and labels that open with an article ("The run") or end in a possessive without its noun ("The project's").

`label_faults` reads the labels of a file: the headings, the table headers, the `title` and the bold openings of
Markdown; the headings, buttons, form labels and table headers of HTML, with its `aria-label` attributes; and in code and
JSON the same HTML, and a string whose key or variable names a label (`title: "…"`, `TITLE = "…"`).

Code sees the shape of a label, not its grammar, so it sends back only a sure noun phrase. The model judge has the same rule,
from the writing rules in `rules.md`, and decides the rest:

- a label that may hold a verb passes: "The build failed", "The tests pass" (`is_noun_phrase`);
- a proper name keeps its article: "The Hague", "A Tale of Two Cities" (`is_proper_name`);
- the articles are the English ones: an Italian heading reads well with its own. "A" is an Italian preposition too, so it
  counts only in a text with more English words than Italian ones (`is_english`).
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from readable_texts import ANY_TAG, HTML_SUFFIXES, SCRIPT_BLOCK, UNSEEN_MARKUP, is_test, strings_of
from transcript import FENCE

MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdx"}
JSX_SUFFIXES = {".tsx", ".jsx"}
# A value in JSX markup, read as a pronoun: "The {name}" may be any text.
JSX_VALUE = re.compile(r"\{[^{}]*\}")

FRONTMATTER_TITLE = re.compile(r"\A---\n(?:(?!---\n).*\n)*?title:[ \t]*[\"']?([^\"'\n]+)")
MARKDOWN_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t#]*$", re.M)
MARKDOWN_TABLE_HEADER = re.compile(r"^[ \t]*(\S.*\|.*)\n[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t:|-]*)?$", re.M)
# "**Cache.** It expires…": a bold opening is a label when a colon or a full stop closes it.
BOLD_OPENING = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?\*\*([^*\n]+?)(?:[:.]\*\*|\*\*:)", re.M)
LABEL_TAG = re.compile(r"<(h[1-6]|title|button|label|legend|summary|th|dt|option|figcaption|caption)\b[^<>]*>(.*?)</\1>",
                       re.S | re.I)
LABEL_ATTRIBUTE = re.compile(r"""\b(?:aria-label|label)=(?:"([^"<>]*)"|'([^'<>]*)')""", re.I)
# The code before a string that is a label: `title: `, `"aria-label": `, `PAGE_TITLE = `.
LABEL_KEY = re.compile(r"(?:label|title|heading|header|caption|name|subject)[\"']?[ \t]*(?::[ \t]*str[ \t]*)?[:=][ \t]*$", re.I)

NUMBER = re.compile(r"^(?:[^\W\d_]+[ \t]+)?\d+[.):][ \t]+")
ARTICLE = re.compile(r"(?:the|an?)[ \t]+", re.I)
PHRASE_END = re.compile(r"[,:;(]")
BARE_POSSESSIVE = re.compile(r"(?:the|an?|your|my|our|this|each|every)\s+(?:[\w-]+\s+){0,2}[\w-]+(?:['’]s|s['’])|"
                             r"(?:yours|mine|ours|theirs)", re.I)
MAX_WORDS_OF_A_LABEL = 10

WORD = re.compile(r"`[^`]*`|[^\s\"“”«»]+")
LINK_WORDS = frozenset("of in for after before from to on with without at by between across per about into over under and or as "
                       "during since until beside".split())
# The words a noun follows: "each phase", "other projects".
DETERMINERS = frozenset("the a an this that these those each every no any all some my your our their its his her other own new "
                        "old first last next same open both many several one two three four five six seven eight nine ten".split())
# The words that need their article: "A few examples", "A bit of history".
QUANTITIES = frozenset("few bit lot little couple".split())
# A verb in one of these forms makes a sentence, and so does a subject pronoun.
SURE_VERBS = frozenset("is are was were has have had can cannot could will would must should may might do does did isn't aren't "
                       "wasn't weren't can't won't doesn't don't didn't it i you we they he she that which who fell lost broke "
                       "ran went came grew rose won made took got found kept left became began stood held ate sank shut hit".split())
MAY_BE_VERB = re.compile(r"[a-z]{2,}(?:(?<!s)(?<!u)(?<!i)s|ed)")
PLURAL = re.compile(r"[a-z]{2,}(?<!s)(?<!u)(?<!i)s")
POSSESSIVE = re.compile(r".*(?:['’]s|s['’])")

ENGLISH_WORD = re.compile(r"\b(?:the|of|and|is|to|with|for|in)\b", re.I)
ITALIAN_WORD = re.compile(r"\b(?:di|che|il|la|le|per|è|del|della|con|non|una|un|si)\b", re.I)


def markdown_labels(text: str) -> list[str]:
    text = FENCE.sub("", text)
    title = FRONTMATTER_TITLE.match(text)
    header_cells = [cell for header in MARKDOWN_TABLE_HEADER.finditer(text) for cell in header[1].split("|")]
    return [*([title[1]] if title else []), *MARKDOWN_HEADING.findall(text), *header_cells, *BOLD_OPENING.findall(text),
            *html_labels(re.sub(r"`[^`\n]*`", "", text))]


def html_labels(text: str) -> list[str]:
    text = UNSEEN_MARKUP.sub("\n", text)
    labels = [ANY_TAG.sub(" ", tag[2]) for tag in LABEL_TAG.finditer(text)]
    labels += [attribute[1] or attribute[2] or "" for attribute in LABEL_ATTRIBUTE.finditer(text)]
    return [html.unescape(label) for label in labels]


def string_labels(suffix: str, source: str) -> list[str]:
    """The labels in the strings of code or JSON: the ones a key names, the ones in HTML, and each string that is a bare
    possessive, whatever holds it. A string in lower case is a piece of a sentence the code puts together."""
    labels = []
    for string in strings_of(suffix, source):
        labels += html_labels(string.text)
        is_label = LABEL_KEY.search(source[max(0, string.start - 60):string.start].rstrip("fF"))
        if string.text[:1].isupper() and (is_label or bare_possessive(string.text)):
            labels.append(string.text)
    return labels


def labels_of(file_path: str, source: str) -> list[str]:
    """The headings and labels of a file, each on one line."""
    file, suffix = Path(file_path), Path(file_path).suffix.lower()
    if suffix in MARKDOWN_SUFFIXES:
        labels = markdown_labels(source)
    elif is_test(file):
        labels = []
    else:
        labels = string_labels(suffix, source)
        if suffix in HTML_SUFFIXES:
            labels += html_labels(SCRIPT_BLOCK.sub("", source))
        elif suffix in JSX_SUFFIXES:
            labels += html_labels(JSX_VALUE.sub(" it ", source))
    return [line for label in labels if (line := " ".join(label.split()).strip("*_"))]


def is_english(text: str) -> bool:
    return len(ENGLISH_WORD.findall(text)) >= len(ITALIAN_WORD.findall(text))


def is_proper_name(words: list[str]) -> bool:
    """Whether each word has a capital, as in a name or a title. An acronym alone ("The API") is a common noun."""
    named_words = [word for word in words if word.lower() not in LINK_WORDS | DETERMINERS]
    return all(word[:1].isupper() for word in named_words) and not all(word.isupper() for word in named_words)


def is_noun_phrase(words: list[str]) -> bool:
    """Whether the words after an article are surely a noun with its complements, without a verb that makes them a sentence."""
    words = [word.lower() for word in words]
    if words[0] in LINK_WORDS | QUANTITIES or not SURE_VERBS.isdisjoint(words):
        return False
    first_link = next((place for place, word in enumerate(words) if word in LINK_WORDS), len(words))
    has_plural_head = bool(PLURAL.fullmatch(words[first_link - 1]))
    for place, word in enumerate(words[1:], 1):
        word_before = words[place - 1]
        # "The team split the work": an article after a noun opens the object of a verb.
        if word in ("the", "a", "an") and word_before not in LINK_WORDS | DETERMINERS:
            return False
        if word in LINK_WORDS or word_before in LINK_WORDS | DETERMINERS or POSSESSIVE.fullmatch(word_before):
            continue
        # "The cache expires", "The build failed", "The tests pass", "The notes on the desk move".
        if MAY_BE_VERB.fullmatch(word) or PLURAL.fullmatch(word_before) or (has_plural_head and place > first_link):
            return False
    return True


def bare_possessive(label: str) -> bool:
    """Whether the label, up to its first comma, is a possessive without a noun. A brand ("Levi's") has no determiner."""
    is_label = len(label.split()) <= MAX_WORDS_OF_A_LABEL and not label.endswith((".", "!", "?", " "))
    return is_label and bool(BARE_POSSESSIVE.fullmatch(PHRASE_END.split(label)[0].strip()))


def opening_article(label: str, is_english_text: bool) -> bool:
    """Whether the label is a noun phrase that opens with an article it can do without."""
    phrase = PHRASE_END.split(label)[0].strip()
    article = ARTICLE.match(phrase)
    if not article or label.endswith((".", "!", "?")) or (article[0].strip().lower() == "a" and not is_english_text):
        return False
    words = WORD.findall(phrase[article.end():])
    # "The order, once paid, leaves the shop": the verb comes after the comma.
    later_words = WORD.findall(label[len(phrase):].lower()) if label[len(phrase):].startswith(",") else []
    if any(word in SURE_VERBS or MAY_BE_VERB.fullmatch(word) for word in later_words):
        return False
    return bool(words) and not is_proper_name(words) and is_noun_phrase(words)


def label_faults(file_path: str, source: str, earlier_source: str = "", user_words: str = "") -> list[str]:
    """The faulty headings and labels of `source` that are new to the file and in the agent's own words."""
    known = {label.casefold() for label in labels_of(file_path, earlier_source)}
    typed = " ".join(user_words.casefold().split())
    is_english_text = is_english(source)
    faults = []
    for label in dict.fromkeys(labels_of(file_path, source)):
        name = NUMBER.sub("", label.strip())
        if label.casefold() in known or name.casefold() in typed:
            continue
        if bare_possessive(name) or opening_article(name, is_english_text):
            faults.append(name)
    return faults


def problem(labels: list[str]) -> str:
    quoted = ", ".join(f'"{label}"' for label in labels[:5])
    return (f"{quoted} as a heading or label: leave out the opening article (\"Order history\", not \"The order history\") and "
            "give a possessive its noun (\"Shop settings\", not \"The shop's\"), then update the links and the code that name it")

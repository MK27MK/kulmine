"""Find the words that stand in for a thing instead of naming it: "what the user knows", "how it works".

The writing rules ask to name the subject or the object of a sentence ("the user's knowledge", "the mechanism")
instead of standing in for it with a free relative ("what", "whatever", "whoever") or a "how" clause. A model judge
reads that rule too, and still lets most of them through, so code finds the common forms:

- English: "what", "whatever", "whoever", "whomever", and "how" before a subject or "to" ("how it works", "how to
  install");
- Italian: "ciò che", "quello che", "quel che", "chiunque".

A sentence ending in "?" is a question and passes. Code, quoted text and HTML tags are left out: a rule quoting its
own bad example, or a string in double quotes, names the phrase without using it.
"""

import re

FENCE = re.compile(r"^```.*?^```[ \t]*$", re.M | re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
SCRIPT_OR_STYLE = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
TAG = re.compile(r"<[^>\n]*>")
QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|«[^»\n]*»")
SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")
SUBJECTS = ("it|its|they|them|their|we|our|you|your|he|she|his|her|i|my|the|a|an|this|that|these|those|each|every|"
            "one|someone|people|users?|to")
STAND_IN = re.compile(
    r"(?<![\w-])(?:what|whatever|whoever|whomever|how(?=\s+(?:" + SUBJECTS + r")\b)|ciò\s+che|quello\s+che|quel\s+che|"
    r"chiunque)\b(?:\s+[\w'’-]+){0,3}",
    re.I)


def prose_of(text: str) -> str:
    """The words a reader reads as the writer's own: no code, no quotes, no markup."""
    text = INLINE_CODE.sub(" ", FENCE.sub(" ", text))
    text = TAG.sub(" ", SCRIPT_OR_STYLE.sub(" ", text))
    return QUOTED.sub(" ", text)


def stand_ins(text: str) -> list[str]:
    """The stand-in phrases of `text`, each with the words after it, outside questions."""
    phrases = []
    for sentence in SENTENCE.findall(prose_of(text)):
        if sentence.rstrip().endswith("?"):
            continue
        phrases += [re.sub(r"\s+", " ", match.group(0)) for match in STAND_IN.finditer(sentence)]
    return phrases


def new_stand_ins(new_text: str, old_text: str = "", user_words: str = "") -> list[str]:
    """The stand-ins of `new_text` that `old_text` did not have and the user did not type."""
    known = {phrase.casefold() for phrase in stand_ins(old_text)}
    typed = user_words.casefold()
    return [phrase for phrase in dict.fromkeys(stand_ins(new_text))
            if phrase.casefold() not in known and phrase.casefold() not in typed]


def problem(phrases: list[str]) -> str:
    quoted = ", ".join(f'"{phrase}"' for phrase in phrases[:5])
    return (f"{quoted} stands in for a thing instead of naming it: name the subject or the object "
            "(\"the user's knowledge\", not \"what the user knows\"; \"the mechanism\", not \"how it works\")")

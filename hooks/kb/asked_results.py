"""Find the results a message asks for: "sito" in "fammi un sito", "logo" in "we need a new logo for the bar".

A request is a general verb of making or wanting ("fammi", "we need") with the result as its object. It tells the job where
the words alone do not: "fammi un backup del sito" holds "sito" too, and asks for a backup. The object of a verb that only
handles a file ("rinomina il logo") asks for no job at all. The verbs are Italian and English.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import kb  # noqa: E402

# The verbs that ask to make a result of any kind. The past ("ho fatto") and the third person ("fa") ask nothing.
MAKING = re.compile(
    r"(?:ri|re)?(?:(?:fai|fare|far|fammi|facci|farmi|farci|farne|facciamo|fate|fatemi|facessi|faccia"
    r"|(?:cre|realizz|svilupp|gener|prepar|progett|disegn|prototip|butt)(?:a|are|iamo|ate|ami|aci|arci|armi|ando)"
    r"|costrui(?:re|sci|scimi|amo|rmi|rci)|scriv(?:i|ere|imi|iamo|ermi|erci))"
    r"|do|make|making|build|building|create|creating|design|designing|develop|developing|write|writing|draw)")
WANTING = re.compile(r"voglio|vogliamo|vuole|vogliono|vorrei|vorremmo|vorrebbe|vorrebbero|serve|servono|servirebbe|bisogno|chiede"
                     r"|chiedono|chiesto|più|want|wants|need|needs|wanted|asked|more")
# "Partiamo col sito", "let's start with the logo".
STARTING = re.compile(r"(?:part|inizi|cominci|lavor|prov|studi|pens)(?:a|iamo|are)|start|try|work")
HANDLING = re.compile(r"(?:apr|rinomin|spost|copi|convert|scaric|caric|elimin|cancell|comprim|esport|import|mand|invi)"
                      r"(?:a|i|iamo|are|ire|ere|ami|imi|armi|irmi)|open|rename|move|copy|convert|download|upload|delete|remove|compress|export|send")
# "Make the site faster" asks for a change, "make a site" for a site.
MAKING_SO = re.compile(r"\bmake\s+(?=(?:the|it|this|that|these|those|sure|my|our)\b)")
MAKING_OF_TWO_WORDS = re.compile(r"\b(?:put together|come up with|(?:tir|mett)(?:a|i|iamo|are|ere) (?:su|in piedi))\b")
# "Three versions of a logo" asks for a logo, "rifai da zero il sito" for a site.
WORDS_BEFORE_OBJECT = re.compile(
    r"\b(?:(?:variant[ei]|version[ei]|ide[ae]|propost[ae]|bozz[ae]|paio|po['’]?|versions?|ideas?|drafts?|couple|options?)"
    r"\s+(?:di|of)|da (?:zero|capo)|from scratch|per favore)\b")
# "Riordina il menu": the message is about its object more than about the words around it.
CHANGING = re.compile(r"(?:cambi|miglior|semplific|semplifich|riordin|riorganizz|organizz|ripens|rived|modific|modifich|scegli)"
                      r"(?:a|i|iamo|are|ere|ami|imi)?|change|improve|simplify|reorganize|restructure|restyle|choose|pick")
# "Il sito va rifatto", "the site needs to be redone": the result is the subject.
TO_BE_MADE = re.compile(r"\b(?:va|vanno|andrebbe|andrebbero|da|be)\s+(?:ri|re)?(?:fatt[oaie]|fare|costruit[oaie]|costruire"
                        r"|creat[oaie]|creare|disegnat[oaie]|disegnare|scritt[oaie]|scrivere|made|done|built|designed|written)\b")
# "Il sito è vecchio. Rifacciamolo": the result is the subject of the clause before.
MAKING_IT = re.compile(r"\b(?:ri)?(?:fa|fal|far|facciamo|fate|crea|crear|creiamo|disegna|disegnar|scrivi|scriver)l[oaie]\b"
                       r"|\b(?:redo|rebuild|redesign|rewrite|remake)\s+(?:it|them)\b")
CLAUSE = re.compile(r"[^.,;:!?()\n]+")
INDEFINITE_ARTICLES = {"un", "uno", "una", "a", "an"}
ARTICLES = INDEFINITE_ARTICLES | {"il", "lo", "la", "i", "gli", "le", "l", "the"}
NEW = {"nuovo", "nuova", "new"}
# The words that end the noun and its adjectives: "un sito" in "un sito per il bar".
NOUN_END = set("""
    di del dello della dell dei degli delle al allo alla all ai agli alle da dal dallo dalla dall dai dagli dalle in nel nello
    nella nell nei negli nelle su sul sullo sulla sull sui sugli sulle con col per tra fra che e ed o ma se perché come quando
    dove è sono va vanno
    of to for on with that and or but by from at about so is are has needs looks
""".split())
INFINITIVE = re.compile(r"\w{2,}(?:are|ere|ire)")


def noun(words: list[str]) -> list[str]:
    """The noun that opens the words, with its adjectives and without its article."""
    end = next((i for i, word in enumerate(words) if word in NOUN_END or INFINITIVE.fullmatch(word)), len(words))
    return [word for word in words[:end] if word not in ARTICLES]


def asked_results(message: str) -> list[list[str]]:
    """The words of each result the message asks for: "nuovo sito" of "mi serve un nuovo sito per il bar"."""
    results: list[list[str]] = []
    subject_before: list[str] = []
    for words, clause in clauses(message):
        subject = noun(words)
        for start, word in enumerate(words, 1):
            if MAKING.fullmatch(word) or WANTING.fullmatch(word):
                # "Ho bisogno di un sito", "asked for a site".
                results.append(noun(words[start + (words[start:start + 1] in (["di"], ["for"])):]))
            elif STARTING.fullmatch(word):
                results.append(noun(words[start + (words[start:start + 1] != [] and words[start] in NOUN_END):]))
        # "Sito per il bar" and "nuovo sito" are requests without their verb.
        is_bare_request = words[:1] and words[0] not in ARTICLES - INDEFINITE_ARTICLES and (
            NEW & set(subject) or {"per", "for"} & set(words[len(subject):len(subject) + 2]))
        if is_bare_request or TO_BE_MADE.search(clause):
            results.append(subject)
        if MAKING_IT.search(clause):
            results.append(subject_before)
        subject_before = subject or subject_before
    return [result for result in results if result]


def objects_of(verb: re.Pattern[str], message: str) -> list[list[str]]:
    """The words of the object of each such verb in the message: with `HANDLING`, "logo" of "rinomina il logo in brand"."""
    return [noun(words[start:]) for words, _ in clauses(message) for start, word in enumerate(words, 1) if verb.fullmatch(word)]


def clauses(message: str) -> list[tuple[list[str], str]]:
    """The words of each clause of the message, with its text."""
    text = MAKING_OF_TWO_WORDS.sub("create", MAKING_SO.sub(" ", WORDS_BEFORE_OBJECT.sub(" ", kb.comparable(message))))
    return [(words, clause) for clause in CLAUSE.findall(text) if (words := kb.WORD.findall(clause))]


def made_result(job_name: str) -> list[str]:
    """The words of the result the job makes: "sito" of "fare un sito", "landing page" of itself. Empty for the name of a change
    ("scegli i colori"), since that name is a request in full."""
    first_word, *others = kb.WORD.findall(kb.comparable(job_name)) or [""]
    if not others or not (others[0] in ARTICLES or INFINITIVE.fullmatch(first_word)):
        return [first_word, *others]
    return noun(others) if MAKING.fullmatch(first_word) else []

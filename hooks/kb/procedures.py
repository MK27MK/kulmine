"""Find the procedure for the job a message asks for, among the meta-task notes (`meta-task/`) of the user's KB.

A procedure's trigger is its name, its aliases (the short forms of the request) and its `summary`. The text below them
stays out: it speaks of every phase of the job, so its words match the messages on other jobs too. Each word of the message
counts more the fewer triggers hold it, by the inverse document frequency of BM25 (the standard full-text relevance
formula), and more in the name than in the summary.

That count alone misses the shortest requests: the triggers of a field share its main word, so the "sito" of "fammi un sito"
tells no job from another. A procedure therefore scores as if named when the message asks for the result of its job
(`asked_results`).
"""

from __future__ import annotations

import math
import re
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import kb  # noqa: E402
from agent_notes import ai_copy  # noqa: E402
from asked_results import CHANGING, HANDLING, INFINITIVE, MAKING, asked_results, made_result, objects_of  # noqa: E402

N_OF_PROCEDURES = 3
NAME_WEIGHT, ALIAS_WEIGHT, SUMMARY_WEIGHT = 3, 2, 1
# A message that asks for the result of a job names the job.
ASKED_RESULT_WEIGHT = NAME_WEIGHT
# The "menu" of "riordina il menu del sito" counts more than its "sito".
CHANGED_WORD_FACTOR = 2
# The score of a match in units of a word only one trigger holds. One word of a longer alias or of the summary ("add", "test") is
# too weak to pick a job: a match needs a word of the name or several others. The list at the start of the session
# (`show_procedures.py`) covers the jobs these words miss.
MIN_WEIGHT = 2.3
MIN_SHARE_OF_BEST = 0.5
VOWELS = "aeiouàèéìòù"
# "logo.png", "test_logo_upload" and "il file del logo" name files and code, not a logo to make, and "in quale cartella sta il
# logo?" looks for a file.
CODE_NAME = re.compile(r"\b[\w-]+\.[a-z]{2,4}\b|\b\w*_\w+\b"
                       r"|\b(?:file|cartella|percorso|path|folder|svg|png|immagine|image)\s+"
                       r"(?:d[ei]l(?:la|lo|l['’])?|di|of(?: the)?)\s*\w+"
                       r"|\b(?!(?:il|lo|un|del|nel|al|the|a|this)\b)\w+\s+(?:file|folder|path|svg|png)\b", re.IGNORECASE)
# "Il logo non si carica" and "the landing page returns 500" report a bug: a job on the page needs a request for its result.
BUG_REPORT = re.compile(r"\bnon (?:si )?(?:carica|funziona|parte|compila)\b|\bschermata bianca\b"
                        r"|\b(?:errore|bug|debug|fallisc\w+|crash\w*|exception|traceback|fail(?:s|ed|ing)?)\b"
                        r"|\b(?:dà|da|returns?|restituisce) (?:un )?[45]\d\d\b", re.IGNORECASE)
LOCATION_QUESTION = re.compile(r"\b(?:dove|dov|in (?:quale|che) \w+|where|(?:in )?which \w+)\W+"
                               r"(?:sta|stanno|è|sono|si trova|si trovano|is|are)\b[^.?!\n]*", re.IGNORECASE)
# "Sitarello" and "sitino" ask for a "sito".
DIMINUTIVE = re.compile(r"(?<=\w{3})(?:ar)?(?:in|ett|ell)[oaie]$")
# The article or preposition of "dell'aspetto" and "l'icona".
ELIDED_WORD = re.compile(r"\b\w+['’](?=\w)")
# The ending of a verb in the infinitive ("animare"), the first person plural ("animiamo") or the imperative with "mi"
# ("animami"). An infinitive in "-ere" needs the consonant of "scrivere" or "rendere": "carattere" is a noun.
VERB_ENDING = re.compile(r"(?<=\w{3})(?:(?:ar|ir|(?<=[vdgc])er)(?:e|mi|ci|ti|lo|la|li|le)|iamo(?:lo|la|li|le)?|[ai]mi)$")


def word_forms(text: str) -> set[str]:
    """The search words of the text without their inflection, so that "siti" finds "sito", "loghi" finds "logo" and "fonts"
    finds "font"."""
    forms = set()
    for word in kb.name_words(ELIDED_WORD.sub(" ", text)):
        stem = VERB_ENDING.sub("", word)
        if stem == word and len(word) >= 4 and word[-1] in VOWELS:
            stem = word[:-1]
        if stem != word:
            word = (stem[:-1] if stem.endswith(("ch", "gh")) or len(stem) > 3 and stem.endswith("i") else stem) + "*"
        elif len(word) > 4 and word.endswith("s"):
            word = word[:-1]
        forms.add(word)
    return forms


def weight_by_word(note: Path) -> dict[str, int]:
    """The words of the note's trigger, each with the weight of the most important part that holds it. An alias of one word
    ("restyling") is a name of the job."""
    text = note.read_text(encoding="utf-8", errors="replace")
    file_name, *aliases = kb.note_names(note.name, text)
    weights = {}
    for trigger, weight in ((kb.note_fields(text)["summary"], SUMMARY_WEIGHT), (" ".join(aliases), ALIAS_WEIGHT),
                            (file_name, NAME_WEIGHT)):
        # A verb that makes any result ("scrivi", "progettare") tells no job, and shares its stem with "progetto".
        telling_words = [word for word in kb.WORD.findall(trigger) if not MAKING.fullmatch(word.lower())]
        weights.update(dict.fromkeys(word_forms(" ".join(telling_words)), weight))
    return weights | dict.fromkeys(word_forms(" ".join(one_word_aliases(aliases))), NAME_WEIGHT)


def one_word_aliases(aliases: list[str]) -> list[str]:
    return [alias for alias in aliases if len(kb.WORD.findall(alias)) == 1]


def result_forms(result_words: list[str]) -> set[str]:
    """The words of a result as `word_forms` gives them, with those of two letters ("ad", "ui")."""
    return word_forms(" ".join(result_words)) | {word for word in result_words if len(word) == 2}


def results_of(note: Path) -> list[set[str]]:
    """The words of each result the note's job makes."""
    job_names = kb.note_names(note.name, note.read_text(encoding="utf-8", errors="replace"))
    return [forms for job_name in job_names if (forms := result_forms(made_result(job_name)))]


def own_verbs(note: Path) -> set[str]:
    """The verbs of this job alone, whose object is no other job: "animare" of "animare interfacce", and its aliases of one
    word ("animate")."""
    file_name, *aliases = map(kb.comparable, kb.note_names(note.name, note.read_text(encoding="utf-8", errors="replace")))
    verbs = [verb for verb in kb.WORD.findall(file_name)[:1] if INFINITIVE.fullmatch(verb)] + one_word_aliases(aliases)
    return word_forms(" ".join(verb for verb in verbs if not MAKING.fullmatch(verb)))


def every_procedure(connected_kb: Path) -> list[Path]:
    """The meta-task notes of the KB by name. The agent keeps them up to date in its branch: its version of one replaces the
    user's."""
    note_by_path = {}
    for folder in (connected_kb, ai_copy.copy_path(connected_kb)):
        if (folder / kb.META_TASKS).is_dir():
            note_by_path.update({path: folder / path for path in kb.notes(folder, kb.META_TASKS)})
    return [note_by_path[path] for path in sorted(note_by_path)]


def line_of(note: Path) -> str:
    """The note's line in a list for the agent: its path and its summary."""
    note_summary = kb.summary(note.parent, note.name)
    return f"- {note}" + (f": {note_summary}" if note_summary else "")


def procedures_on(connected_kb: Path, message: str) -> list[Path]:
    """The procedures of the job the message asks for, best first."""
    weights_by_note = {note: weight_by_word(note) for note in every_procedure(connected_kb)}
    message = LOCATION_QUESTION.sub(" ", CODE_NAME.sub(" ", message))

    def object_forms(is_verb: Callable[[str], object]) -> set[str]:
        return word_forms(" ".join(word for object_words in objects_of(is_verb, message) for word in object_words))

    # A message writes "ui" for the "UI" of a trigger.
    message_words = word_forms(message) | {word.lower() for word in kb.WORD.findall(message) if len(word) == 2}
    message_words = set() if BUG_REPORT.search(message) else message_words - object_forms(HANDLING.fullmatch)
    changed_words = object_forms(CHANGING.fullmatch)
    # "Animate the logo" asks for an animation, not for a logo.
    objects_by_note = {note: object_forms(lambda word, verbs=own_verbs(note): word_forms(word) & verbs) for note in weights_by_note}

    def objects_of_other_jobs(note: Path) -> set[str]:
        return set().union(*(objects for other_note, objects in objects_by_note.items() if other_note != note))

    def rarity(n_of_matching_triggers: int) -> float:
        return math.log(1 + (len(weights_by_note) - n_of_matching_triggers + 0.5) / (n_of_matching_triggers + 0.5))

    rarity_by_word = {word: rarity(sum(word in weights for weights in weights_by_note.values())) for word in message_words}
    forms_by_asked_result = [result_forms(result_words) | result_forms([DIMINUTIVE.sub("o", word) for word in result_words])
                             for result_words in asked_results(message)]
    score_by_note = {
        note: sum(weights[word] * rarity_by_word[word] * (CHANGED_WORD_FACTOR if word in changed_words else 1)
                  for word in message_words & weights.keys() - objects_of_other_jobs(note))
        + ASKED_RESULT_WEIGHT * rarity(1) * any(
            result <= asked_result for result in results_of(note) for asked_result in forms_by_asked_result)
        for note, weights in weights_by_note.items()}
    min_score = max(MIN_WEIGHT * rarity(1), max(score_by_note.values(), default=0) * MIN_SHARE_OF_BEST)
    ranked_notes = sorted(score_by_note, key=lambda note: (-score_by_note[note], note))
    return [note for note in ranked_notes if score_by_note[note] >= min_score][:N_OF_PROCEDURES]

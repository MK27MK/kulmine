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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import kb  # noqa: E402
from agent_notes import ai_copy  # noqa: E402
from asked_results import CHANGING, HANDLING, MAKING, asked_results, made_result, objects_of  # noqa: E402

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
# "logo.png" names a file, not a logo to make.
FILE_NAME = re.compile(r"\b[\w-]+\.[a-z]{2,4}\b")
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
    name, *aliases = kb.note_names(note.name, text)
    names = [name, *(alias for alias in aliases if len(kb.WORD.findall(alias)) == 1)]
    weights = {}
    for trigger, weight in ((kb.note_fields(text)["summary"], SUMMARY_WEIGHT), (" ".join(aliases), ALIAS_WEIGHT),
                            (" ".join(names), NAME_WEIGHT)):
        # A verb that makes any result ("scrivi", "progettare") tells no job, and shares its stem with "progetto".
        telling_words = [word for word in kb.WORD.findall(trigger) if not MAKING.fullmatch(word.lower())]
        weights.update(dict.fromkeys(word_forms(" ".join(telling_words)), weight))
    return weights


def results_of(note: Path) -> list[set[str]]:
    """The words of each result the note's job makes."""
    job_names = kb.note_names(note.name, note.read_text(encoding="utf-8", errors="replace"))
    return [words for job_name in job_names if (words := word_forms(" ".join(made_result(job_name))))]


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
    message = FILE_NAME.sub(" ", message)
    # A message writes "ui" for the "UI" of a trigger.
    message_words = word_forms(message) | {word.lower() for word in kb.WORD.findall(message) if len(word) == 2}
    handled_words, changed_words = (set().union(*(word_forms(" ".join(object_words)) for object_words in objects_of(verb, message)))
                                    for verb in (HANDLING, CHANGING))
    message_words -= handled_words

    def rarity(n_of_matching_triggers: int) -> float:
        return math.log(1 + (len(weights_by_note) - n_of_matching_triggers + 0.5) / (n_of_matching_triggers + 0.5))

    rarity_by_word = {word: rarity(sum(word in weights for weights in weights_by_note.values())) for word in message_words}
    forms_by_asked_result = [word_forms(" ".join(result_words)) for result_words in asked_results(message)]
    score_by_note = {
        note: sum(weights[word] * rarity_by_word[word] * (CHANGED_WORD_FACTOR if word in changed_words else 1)
                  for word in message_words & weights.keys())
        + ASKED_RESULT_WEIGHT * rarity(1) * any(
            result <= asked_result for result in results_of(note) for asked_result in forms_by_asked_result)
        for note, weights in weights_by_note.items()}
    min_score = max(MIN_WEIGHT * rarity(1), max(score_by_note.values(), default=0) * MIN_SHARE_OF_BEST)
    ranked_notes = sorted(score_by_note, key=lambda note: (-score_by_note[note], note))
    return [note for note in ranked_notes if score_by_note[note] >= min_score][:N_OF_PROCEDURES]

"""Find the procedure for the job a message asks for, among the meta-task notes (`meta-task/`) of the user's KB.

A procedure's trigger is its name, its aliases (the short forms of the request) and its `summary`. The text below them
stays out: it speaks of every phase of the job, so its words match the messages on other jobs too. Each word of the message
counts more the fewer triggers hold it, by the inverse document frequency of BM25 (the standard full-text relevance
formula), and more in the name than in the summary.
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import kb  # noqa: E402
from agent_notes import META_TASKS, ai_copy  # noqa: E402

N_OF_PROCEDURES = 3
NAME_WEIGHT, ALIAS_WEIGHT, SUMMARY_WEIGHT = 3, 2, 1
# The score of a match in units of a word only one trigger holds. One word of a longer alias or of the summary ("add", "test") is
# too weak to pick a job: a match needs a word of the name or several others. The list at the start of the session
# (`show_procedures.py`) covers the jobs these words miss.
MIN_WEIGHT = 2.1
MIN_SHARE_OF_BEST = 0.5
VOWELS = "aeiouàèéìòù"
# The article or preposition of "dell'aspetto" and "l'icona".
ELIDED_WORD = re.compile(r"\b\w+['’](?=\w)")


def word_forms(text: str) -> set[str]:
    """The search words of the text without their inflection, so that "siti" finds "sito", "loghi" finds "logo" and "fonts"
    finds "font"."""
    forms = set()
    for word in kb.name_words(ELIDED_WORD.sub(" ", text)):
        if len(word) >= 4 and word[-1] in VOWELS:
            stem = word[:-1]
            word = (stem[:-1] if stem.endswith(("ch", "gh")) else stem) + "*"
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
        weights.update(dict.fromkeys(word_forms(trigger), weight))
    return weights


def every_procedure(connected_kb: Path) -> list[Path]:
    """The meta-task notes of the KB by name. The agent keeps them up to date in its branch: its version of one replaces the
    user's."""
    note_by_path = {}
    for folder in (connected_kb, ai_copy.copy_path(connected_kb)):
        if (folder / META_TASKS).is_dir():
            note_by_path.update({path: folder / path for path in kb.notes(folder, META_TASKS)})
    return [note_by_path[path] for path in sorted(note_by_path)]


def line_of(note: Path) -> str:
    """The note's line in a list for the agent: its path and its summary."""
    note_summary = kb.summary(note.parent, note.name)
    return f"- {note}" + (f": {note_summary}" if note_summary else "")


def procedures_on(connected_kb: Path, message: str) -> list[Path]:
    """The procedures of the job the message asks for, best first."""
    weights_by_note = {note: weight_by_word(note) for note in every_procedure(connected_kb)}
    # A message writes "ui" for the "UI" of a trigger.
    message_words = word_forms(message) | {word.lower() for word in kb.WORD.findall(message) if len(word) == 2}

    def rarity(n_of_matching_triggers: int) -> float:
        return math.log(1 + (len(weights_by_note) - n_of_matching_triggers + 0.5) / (n_of_matching_triggers + 0.5))

    rarity_by_word = {word: rarity(sum(word in weights for weights in weights_by_note.values())) for word in message_words}
    score_by_note = {note: sum(weights[word] * rarity_by_word[word] for word in message_words & weights.keys())
                     for note, weights in weights_by_note.items()}
    min_score = max(MIN_WEIGHT * rarity(1), max(score_by_note.values(), default=0) * MIN_SHARE_OF_BEST)
    ranked_notes = sorted(score_by_note, key=lambda note: (-score_by_note[note], note))
    return [note for note in ranked_notes if score_by_note[note] >= min_score][:N_OF_PROCEDURES]

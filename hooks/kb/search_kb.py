#!/usr/bin/env python3
"""Hand the agent the notes of the user's KB each message calls for, by their use, and its own notes from its branch of the KB.

`UserPromptSubmit`: searches the notes of the connected KB, outside the folders it skips (`kb.search`), for the words the
user typed, and puts the paths of the best matches in the context. The notes serve two uses:

- A skill note (`skills/<name>/SKILL.md`) teaches how to carry out a task. It comes first when the message asks for a task.
  Words find it for a request that names the task or its result. For the other messages the names of all the skill notes come
  in one line, and the agent decides by the meaning.
- A knowledge note, every other note, serves the dialogue. It comes first when the message asks for an explanation. After the
  skill note for a task that asks no question come only the ones the message names; in any other case all of them come.

The `0-resources` note of the best match's field follows, whose name rarely holds the words of a message. A message whose
words match no note adds nothing, and neither does a report of background work. Silent with no KB connected.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HOOKS.parent / "app"), str(HOOKS), str(HOOKS / "kb")]
import kb  # noqa: E402
import kb_version  # noqa: E402
import semantic  # noqa: E402
from agent_notes import ai_copy  # noqa: E402
from matching_skill_notes import BUG_REPORT, every_skill_note, line_of, names_of, skill_notes_on  # noqa: E402
from transcript import own_words  # noqa: E402

TASK_CONTEXT = ("The skill notes of the user's KB whose name or description shares words with this message, best match first. Read "
                "the one for the task it asks for before you start, or another of the skill notes listed at the start of the "
                "session when that fits better, and carry the task out by it. Leave them when the message asks for another "
                "task.\n{paths}")
OTHER_WORDS_CONTEXT = ("The words of this message name no skill note of the user's KB. When it asks in other words for one of these "
                       "tasks or a part of one, read that skill note before you start (the list at the start of the session has "
                       "the paths): {names}. Any other message needs none.")
CONTEXT = ("The notes of the user's KB on this message, best match first (`kulmine kb search`), each with its summary "
           "when it has one. Read the ones on the subject before you answer: build on the user's knowledge they show, call "
           "each thing by the user's word for it, and link the note instead of re-explaining it.\n{paths}")
AGENT_CONTEXT = ("Your own notes on this message, from your branch of the user's KB (the AI copy, `kulmine kb ai "
                 "path`): an earlier session wrote them and the user approved none. Follow the ones that fit this "
                 "task, below the user's notes, and check a claim against its source before you build on it.\n"
                 "{paths}")
RESOURCES_CONTEXT = ("The resources of this field's professionals (tools, guides, finished works, communities, people), by "
                     "phase of the work. Read them before you pick one for the work:\n- {note}")
# A question mark, outside an address.
QUESTION_MARK = re.compile(r"\?(?=\s|$|[)\"'*])")
# Words that open the sentence and ask for an explanation, in Italian and English. Later in a sentence the same words give a
# reason or describe a task: "redo the logo because...", "a page that explains...".
EXPLANATION = re.compile(
    r"^\W*(?:(?:ma|e|ed|ok|okay|allora|quindi|prima|poi|ora|adesso|intanto|scusa|senti|mi|me|dimmi|ricordami|puoi|potresti|sai"
    r"|dire|dirmi|interessa|vorrei|voglio|fammi|aiutami|a|capire|sapere|and|but|so|first|then|now|please|can|could|you|tell"
    r"|remind)\W+){0,5}"
    r"(?:spieg\w+|parla(?:mi|rmi)|racconta(?:mi|rmi)|imparare|perch[eé]"
    r"|come(?!\s+(?:prima|da|al|alla|sopra|sempre|detto|già)\b)"
    r"|cos['’]\s?[eè]|(?:che\s+)?cosa(?!\s+(?:voglio|vorrei|mi serve)\b)|che\s+(?:cambia|differenz\w+|significa|vuol|vuole)"
    r"|(?:capire|sapere)|significa\w*|qual(?:e|i)?|quant[oaie]"
    r"|(?:(?:la|le|the)\s+)?(?:differenz\w+|definizion\w+|difference\w*|meaning|definition)"
    r"|non\s+(?:ho capito|capisco|mi è chiar\w+)|(?<=tell me )about|i\s+want\s+to\s+learn"
    r"|explain\w*|why|how(?!\s+about\b)|which|what(?:['’]s|\s+(?:is|are|does|do))"
    r"|(?:i\s+(?:want|need|would like)\s+to|help me)\s+(?:understand|know)|i\s+don['’]?t\s+understand)\b", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
# "Can you redo the site?" asks for a task.
POLITE_REQUEST = re.compile(r"\b(?:puoi|potresti|riesci a|mi (?:fai|crei|scrivi|rifai|sistemi)|can you|could you|would you)\b"
                            r"(?!\s+(?:spiegar\w*|dirmi|explain|tell))", re.I)


def listed(folder: Path, matches: list[dict]) -> str:
    return "\n".join(line_of(folder / match["path"]) for match in matches)


def notes_on(connected_kb: Path, prompt: str, agents: bool) -> list[dict]:
    """The notes on the message. One word is a command ("continua") unless it is a whole name of a note."""
    matches = kb.search(connected_kb, prompt, agents=agents)
    is_one_word = len(kb.name_words(prompt)) <= 1
    return [match for match in matches if not is_one_word or match["name_match"] == 1]


def resources_note(connected_kb: Path, matches: list[dict]) -> Path | None:
    """The `0-resources` note of the narrowest field around the best match, the agent's version first. None when the
    matches already list it."""
    listed_paths = {match["path"] for match in matches}
    for folder in kb_version.parents(matches[0]["path"]):
        path = (Path(folder) / kb.RESOURCES).as_posix()
        for root in (ai_copy.copy_path(connected_kb), connected_kb):
            if (root / path).is_file():
                return None if path in listed_paths else root / path
    return None


def questions(prompt: str) -> list[bool]:
    """For each sentence of the message, whether it asks for an explanation."""
    return [bool(QUESTION_MARK.search(sentence) or EXPLANATION.search(sentence)) and not POLITE_REQUEST.search(sentence)
            for sentence in SENTENCE_END.split(prompt) if kb.WORD.search(sentence) and not is_quoted(sentence)]


def is_question(prompt: str) -> bool:
    """Whether the message asks for an explanation rather than for a task: most of its sentences ask one, or half of them with
    the first. A long task often holds a question on its way."""
    asks = questions(prompt)
    return 2 * sum(asks) > len(asks) or 2 * sum(asks) == len(asks) and asks[:1] == [True]


def may_ask_for_a_task(prompt: str) -> bool:
    """Whether the message may describe a task in words of its own: no question, bug report or command of one word is one."""
    return len(kb.WORD.findall(prompt)) > 1 and not is_question(prompt) and not BUG_REPORT.search(prompt)


def is_quoted(sentence: str) -> bool:
    return sentence.lstrip().startswith(">")


def links_resources(skill_note: Path) -> bool:
    targets = kb.WIKILINK.findall(skill_note.read_text(encoding="utf-8", errors="replace"))
    return any(Path(target).name == Path(kb.RESOURCES).stem for target in targets)


def is_named(folder: Path, match: dict, prompt: str) -> bool:
    """Whether the message is about the note or holds a name of it: an everyday word names no note. Without the vocabulary that
    tells those words, every name counts."""
    names = kb.note_names(match["path"], (folder / match["path"]).read_text(encoding="utf-8", errors="replace"))
    named_match = {**match, "spelled_names": kb.spelled_names(names, prompt)}
    if semantic.vocabulary_file() is None:
        return bool(match["name_match"] or named_match["spelled_names"])
    return kb.is_surely_named(named_match) or kb.has_technical_name(named_match) or kb.has_acronym(named_match, prompt)


def context(connected_kb: Path, prompt: str) -> str:
    agent_copy = ai_copy.copy_path(connected_kb)
    matches, agent_matches = ([match for match in notes_on(connected_kb, prompt, agents)
                               if not kb.is_skill_note(match["path"])] for agents in (False, True))
    # The field's resources serve the work too: the notes a task leaves out still tell its field.
    field_matches = matches + agent_matches
    skill_notes, asks_for_explanation = skill_notes_on(connected_kb, prompt), is_question(prompt)
    # A question misread as a task would lose its notes, so they go only when a skill note answers and nothing is asked.
    if skill_notes and not any(questions(prompt)):
        matches = [match for match in matches if is_named(connected_kb, match, prompt)]
        agent_matches = [match for match in agent_matches if is_named(agent_copy, match, prompt)]
    blocks = []
    if matches:
        blocks.append(CONTEXT.format(paths=listed(connected_kb, matches)))
    if agent_matches:
        blocks.append(AGENT_CONTEXT.format(paths=listed(agent_copy, agent_matches)))
    if skill_notes:
        paths = "\n".join(line_of(note) for note in skill_notes)
        blocks.insert(len(blocks) if asks_for_explanation else 0, TASK_CONTEXT.format(paths=paths))
    # A skill note links the resources of its own field.
    if not (skill_notes and not asks_for_explanation and links_resources(skill_notes[0])) \
            and field_matches and (note := resources_note(connected_kb, field_matches)):
        blocks.append(RESOURCES_CONTEXT.format(note=note))
    if not skill_notes and may_ask_for_a_task(prompt) and (
            skill_names := [names_of(note)[0] for note in every_skill_note(connected_kb)]):
        blocks.append(OTHER_WORDS_CONTEXT.format(names=", ".join(skill_names)))
    return "\n\n".join(blocks)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    connected_kb = kb.connected()
    if payload.get("hook_event_name") != "UserPromptSubmit" or connected_kb is None:
        return
    prompt = str(payload.get("prompt") or "")
    if own_words(prompt).strip() and (notes_context := context(connected_kb, prompt)):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": notes_context}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

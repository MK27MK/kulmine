#!/usr/bin/env python3
"""The user's corrections of the agent's work, from every place they make them, in one collection.

A correction is a comment, a change or a chat message of the user on something the agent wrote. A comment waits for an
answer in its thread. A change, with the reason the user may give for it, and a message wait for `maintenance`, which
fixes their causes and marks them as treated, so that later runs skip them.

Each place is an entry of `SOURCES`: a `read` function that finds its corrections where they already are, and for comments
an `answer` function. A new place takes a new entry. A place without a history of its own, such as the title of a page,
calls `record` when the user changes the agent's text. The records, the reasons and the treated corrections are in
`corrections.json`, among the user's records (`records.py`).

    corrections.py [list] [--waiting | --all] [--everywhere] [--root DIR]
                                    print the open corrections of the project around DIR, of the KB and of the app's
                                    screens, one JSON line each, oldest first
    corrections.py answer ID TEXT   answer a comment in its thread, as the agent
    corrections.py done [ID...]     mark changes and messages as treated: the ones named, or the lines of `list` on the
                                    standard input, whose comments stay open until their answer

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import sys
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

PLUGIN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PLUGIN / folder) for folder in ("app", "hooks", "skills/self-improvement/instructing-agents/scripts",
                                                    "skills/domain-modeling/scripts")]
import page_data  # noqa: E402
import records  # noqa: E402
import repository  # noqa: E402

STORE = "corrections.json"
# The section of a correction on the name of a page.
TITLE = "title"
MAX_CHANGE_CHARS = 4000


class Invalid(ValueError):
    """A request the collection cannot satisfy; the message says why."""


@dataclass(frozen=True)
class Scope:
    """The projects whose corrections a command reads. The knowledge base (KB) and the app's screens, which every project
    shares, always belong."""

    checkouts: tuple[Path, ...]
    is_everywhere: bool = False

    @property
    def projects(self) -> list[Path]:
        return list(dict.fromkeys(main_folder(checkout) for checkout in self.checkouts))

    def holds(self, project: str) -> bool:
        # Another clone of the same project has the same records.
        return (self.is_everywhere or not project or Path(project) in (*self.checkouts, *self.projects)
                or records.portable(project) in map(records.portable, map(str, self.projects)))


@dataclass(frozen=True)
class Source:
    """A place where the user corrects the agent. `read` yields its corrections in a scope: with the flag off, a comment
    that has its answer may stay out. `answer` writes the agent's answer to the comment with that id."""

    description: str
    read: Callable[[Scope, bool], Iterator[dict]]
    answer: Optional[Callable[[Scope, str, str], bool]] = None

    @property
    def is_comment(self) -> bool:
        return self.answer is not None


def main_folder(checkout: Path) -> Path:
    """The main checkout of the repository, also from a worktree, or the folder itself outside a repository."""
    return repository.main_checkout(str(checkout)) or checkout


def scope_of(folder: Path, is_everywhere: bool = False) -> Scope:
    """The project around `folder`, or with `is_everywhere` that one and every project the web app knows."""
    checkout = repository.checkout(str(folder)) or folder.resolve()
    known_projects = map(main_folder, page_data.projects()) if is_everywhere else ()
    return Scope(tuple(dict.fromkeys((checkout, *known_projects))), is_everywhere)


# ---------------------------------------------------------------------------------------------------------------------
# Comments, which wait for an answer.

def page_comments(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    for thread in page_data.comment_threads(is_every_one):
        page = thread["page"]
        # The address of a page in a project this computer doesn't have.
        project = f"{page.rpartition(':')[0]}:." if page.startswith("@project:") else page_data.project_of_page(page)
        if scope.holds(project):
            yield {"id": thread["comment"], "at": thread["thread"][0]["at"], "project": project,
                   "place": thread["page"], "section": thread["section"], "quote": thread["quote"],
                   "occurrence": thread["occurrence"], "thread": thread["thread"],
                   **({"is_page_absent": True} if thread.get("is_page_absent") else {})}


def answer_page_comment(scope: Scope, comment_id: str, text: str) -> bool:
    return page_data.answer(comment_id, {"comment": comment_id, "role": "agent", "text": text, "at": now()})


def note_comments(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    import kb_comments  # noqa: PLC0415

    for comment in kb_comments.threads_for_agent():
        if is_every_one or comment["thread"][-1]["role"] != "agent":
            yield {"id": comment["id"], "at": comment["at"], "project": "", "place": comment["file"], "quote": comment["quote"],
                   "occurrence": comment.get("nth", 0) + 1, "thread": comment["thread"],
                   **({"is_deleted": True} if comment["is_gone"] else {})}


def answer_note_comment(scope: Scope, comment_id: str, text: str) -> bool:
    import kb_comments  # noqa: PLC0415

    return kb_comments.answer(comment_id, text)


def context_comments(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    import approvals  # noqa: PLC0415

    for checkout in scope.checkouts:
        for thread in approvals.threads(approvals.Store(checkout).read()["comments"], is_every_one=True):
            if is_every_one or approvals.is_waiting(thread):
                yield review_correction(thread, checkout, checkout / thread["path"], thread["key"])


def answer_context_comment(scope: Scope, comment_id: str, text: str) -> bool:
    import approvals  # noqa: PLC0415

    for store in map(approvals.Store, scope.checkouts):
        if any(comment["id"] == comment_id for comment in store.read()["comments"]):
            store.reply(comment_id, text)
            return True
    return False


def glossary_comments(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    import approvals  # noqa: PLC0415
    import glossary  # noqa: PLC0415

    for checkout in scope.checkouts:
        for thread in approvals.threads(glossary.Project(checkout).state()["comments"], is_every_one=True):
            if is_every_one or approvals.is_waiting(thread):
                yield review_correction(thread, checkout, checkout / glossary.GLOSSARY, thread["term"])


def answer_glossary_comment(scope: Scope, comment_id: str, text: str) -> bool:
    import glossary  # noqa: PLC0415

    for project in map(glossary.Project, scope.checkouts):
        if any(comment["id"] == comment_id for comment in project.state()["comments"]):
            project.reply(comment_id, text)
            return True
    return False


def session_comments(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    import session_comments as session_comment_store  # noqa: PLC0415

    for comment in session_comment_store.comments():
        if scope.holds(comment["project"]) and (is_every_one or session_comment_store.is_waiting(comment)):
            yield {"id": comment["id"], "at": comment["at"], "project": comment["project"],
                   "place": f"session {comment['session']}", "quote": comment["quote"], "thread": comment["thread"]}


def answer_session_comment(scope: Scope, comment_id: str, text: str) -> bool:
    import session_comments as session_comment_store  # noqa: PLC0415

    return session_comment_store.answer(comment_id, text)


def review_correction(thread: dict, checkout: Path, file: Path, section: str) -> dict:
    """A thread of the user on a section of a file under review, or on a term of the glossary, as the collection lists it."""
    import approvals  # noqa: PLC0415

    passage = {"quote": thread["quote"], "occurrence": thread["nth"] + 1} if "quote" in thread else {}
    return {"id": thread["id"], "at": thread["at"], "project": str(main_folder(checkout)), "place": str(file),
            "section": section, **passage,
            "thread": [{"role": turn["by"], "text": turn["text"], "at": turn["at"]} for turn in approvals.turns(thread)]}


# ---------------------------------------------------------------------------------------------------------------------
# Changes and messages, which wait for maintenance.

def kb_changes(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    import kb  # noqa: PLC0415
    import kb_edits  # noqa: PLC0415

    connected_kb = kb.connected()
    if connected_kb is not None:
        # git compares the two versions for each edit: the treated ones would slow every run a little more.
        treated_ids = set() if is_every_one else {own_id for prefix, _, own_id in
                                                  (treated_id.partition(":") for treated_id in read_state()["treated"])
                                                  if prefix == "kb"}
        for edit in reversed(list(kb_edits.edits(connected_kb, skipped_ids=treated_ids))):
            yield kb_edits.as_correction(connected_kb, edit)


def disabled_instructions(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    import disabled  # noqa: PLC0415

    for checkout in scope.checkouts:
        for part in disabled.read(checkout)["parts"]:
            # The user may turn off a few words: the whole line gives their context.
            line_start, line_end = part["before"].rpartition("\n")[2], part["after"].partition("\n")[0]
            change = shortened(changed_lines(line_start + part["text"] + line_end, line_start + line_end),
                               f"{part['id']} in {disabled.store_file(checkout)}")
            yield {"id": part["id"], "at": part.get("at", ""), "project": str(main_folder(checkout)),
                   "place": str(checkout / part["path"]), "change": change}


def recorded_changes(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    for change_id, change in read_state()["changes"].items():
        if scope.holds(change["project"]):
            lines_of_change = shortened(changed_lines(change["before"], change["after"]),
                                        f"{change_id} in {page_data.record_file(STORE) or page_data.HOME / STORE}")
            yield {"id": source_of(change_id)[1], "at": change["at"], "project": change["project"], "place": change["place"],
                   "section": change["section"], "change": lines_of_change}


def chat_messages(scope: Scope, is_every_one: bool) -> Iterator[dict]:
    """The user's messages since the last maintenance, or of the last month with the flag on. Only their reader can tell
    a correction from a new request. A message with the words of a comment on the same session stays out: the comment
    already gives them."""
    import session_comments as session_comment_store  # noqa: PLC0415
    import user_messages  # noqa: PLC0415

    commented_words = {(comment["session"], " ".join(comment["text"].split())) for comment in session_comment_store.comments()}
    for project in scope.projects:
        if repository.checkout(str(project)) is None:
            continue
        since = user_messages.oldest_time() if is_every_one else user_messages.last_check(project)
        for message in user_messages.project_messages(project, since):
            if (message.session, message.words) in commented_words:
                continue
            sent_at = datetime.fromtimestamp(message.sent_at, timezone.utc).isoformat(timespec="milliseconds")
            # A forked session holds a copy of the message: the id goes by the message, whichever session gives it.
            message_id = hashlib.sha256(f"{message.sent_at} {message.words}".encode(errors="replace")).hexdigest()[:12]
            yield {"id": message_id, "at": sent_at, "project": str(project),
                   "place": f"session {message.session}", "agent": message.reply, "user": message.words}


# The prefix of a correction's id names its source.
SOURCES = {
    "page": Source("a comment on a page, or on a screen of the app", page_comments, answer_page_comment),
    "note": Source("a comment on a note of My KB, the user's version of the KB, or of AI KB, the agent's", note_comments,
                   answer_note_comment),
    "context": Source("a comment on a section of the project's markdown files", context_comments, answer_context_comment),
    "glossary": Source("a comment on a term of the glossary", glossary_comments, answer_glossary_comment),
    "session": Source("a comment on the agent's reply in a session", session_comments, answer_session_comment),
    "kb": Source("the user's change to a note of AI KB, the agent's version of the KB", kb_changes),
    "disabled": Source("a part of a markdown file the user turned off", disabled_instructions),
    "app": Source("a term the user rewrote or deleted, a page they renamed or deleted, a markdown file they deleted",
                  recorded_changes),
    "chat": Source("a message in a session, to read for a correction", chat_messages),
}


# ---------------------------------------------------------------------------------------------------------------------
# The collection.

def corrections(scope: Scope, is_every_one: bool = False, is_waiting_only: bool = False) -> list[dict]:
    """The corrections of the scope, oldest first: the open ones, or every one. `is_waiting_only` leaves the comments
    alone, whose user waits for an answer."""
    state = read_state()
    correction_by_id: dict[str, dict] = {}
    for prefix, source in SOURCES.items():
        if is_waiting_only and not source.is_comment:
            continue
        for correction in source.read(scope, is_every_one):
            correction_id = full_id(prefix, correction["id"])
            if correction_id in state["treated"] and not is_every_one:
                continue
            reason = state["reasons"].get(correction_id)
            # Two checkouts of a project may hold the same comment: the first one, the current checkout's, counts.
            correction_by_id.setdefault(correction_id, {**correction, "id": correction_id,
                                                         **({"reason": reason} if reason else {})})
    return sorted(correction_by_id.values(), key=lambda correction: str(correction["at"]))


def answer(folder: Path, correction_id: str, text: str) -> None:
    """Answer a comment in its thread, wherever it is: the project around `folder` comes first."""
    source, own_id = source_of(correction_id)
    if source.answer is None:
        raise Invalid(f"{correction_id} takes no answer: mark it as treated with `done`")
    if not text.strip():
        raise Invalid("an answer needs text")
    if not source.answer(scope_of(folder, is_everywhere=True), own_id, text):
        raise Invalid(f"no comment {correction_id}")


def explain(correction_id: str, reason: str) -> None:
    """Keep the user's reason for a change; an empty one takes it back."""
    if source_of(correction_id)[0].is_comment:
        raise Invalid(f"{correction_id} is a comment: its thread holds the reasons")
    with changed_state() as state:
        state["reasons"].pop(correction_id, None)
        if reason.strip():
            state["reasons"][correction_id] = reason.strip()


def treat(correction_ids: Iterable[str]) -> int:
    """Mark changes and messages as treated and return their number."""
    import user_messages  # noqa: PLC0415

    correction_ids = set(correction_ids)
    for correction_id in correction_ids:
        if source_of(correction_id)[0].is_comment:
            raise Invalid(f"{correction_id} is a comment: `answer` closes it")
    # A message older than this is out of every reading.
    oldest_moment = datetime.fromtimestamp(user_messages.oldest_time(), timezone.utc).isoformat()
    with changed_state() as state:
        for treated_id, treated_at in list(state["treated"].items()):
            if treated_id.startswith("chat:") and treated_at < oldest_moment:
                del state["treated"][treated_id]
        state["treated"].update(dict.fromkeys(sorted(correction_ids - state["treated"].keys()), now()))
    return len(correction_ids)


def is_closed(correction_id: str) -> bool:
    """Whether the correction has its reason or was treated: the user's next change is another one."""
    state = read_state()
    return correction_id in state["reasons"] or correction_id in state["treated"]


def record(checkout: Path | None, place: Path, section: str, before: str, after: str, new_section: str = "") -> str:
    """Record that the user changed the agent's text of a section from `before` to `after`, "" for a deleted one, and
    return the correction's id. `checkout` is the project's folder, None for a place outside every project.

    The user's next changes to the same section join the first, and the change that puts the agent's text back removes the
    record. A change to a text the user already explained, or that was treated, corrects the user alone: it has no
    record, and the id is "". A deletion is always a record of its own, which goes away when the text comes back."""
    project = str(main_folder(checkout)) if checkout else ""
    # The path as the records give it back, so the next change to the same section finds this one.
    place = Path(records.on_this_computer(records.portable(str(place))))
    with changed_state() as state:
        change_by_id = state["changes"]
        last_id = next((change_id for change_id, change in reversed(list(change_by_id.items()))
                        if (change["place"], change["section"]) == (str(place), section)), "")
        if last_id and after and change_by_id[last_id]["after"] == before:
            if after == change_by_id[last_id]["before"]:
                for part in ("changes", "reasons", "treated"):
                    state[part].pop(last_id, None)
                return ""
            if last_id in state["reasons"] or last_id in state["treated"]:
                return ""
            change_by_id[last_id].update(after=after, section=new_section or section, at=now())
            return last_id
        if not before or before == after:
            return ""
        change_id = full_id("app", uuid.uuid4().hex[:12])
        change_by_id[change_id] = {"project": project, "place": str(place), "section": new_section or section, "before": before,
                              "after": after, "at": now()}
        return change_id


def full_id(prefix: str, own_id: str) -> str:
    """The id of a correction in the collection, from the one its source gives it."""
    return f"{prefix}:{own_id}"


def source_of(correction_id: str) -> tuple[Source, str]:
    """The source of a correction and the correction's id inside it."""
    prefix, _, own_id = correction_id.partition(":")
    if prefix not in SOURCES or not own_id:
        raise Invalid(f"{correction_id!r} is no correction's id: `kulmine corrections` prints them")
    return SOURCES[prefix], own_id


def changed_lines(before: str, after: str) -> str:
    """The lines that changed, with a `-` or a `+`, between the ones around them."""
    lines = difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=1)
    return "\n".join(list(lines)[2:])


def shortened(change: str, place_of_rest: str) -> str:
    """The changed lines, cut when they are long: `place_of_rest` tells the agent where to read the rest."""
    return change if len(change) <= MAX_CHANGE_CHARS else f"{change[:MAX_CHANGE_CHARS]}…\n(the rest: {place_of_rest})"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_state() -> dict[str, dict]:
    return with_every_part(page_data.stored_record(STORE))


def changed_state():
    """The state, to change in a `with` block that saves it at its end."""
    return page_data.changed_record(STORE, with_every_part)


def with_every_part(state: dict) -> dict[str, dict]:
    return {part: dict(state.get(part) or {}) for part in ("changes", "reasons", "treated")}


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["list", *argv]
    sources = "\n".join(f"  {prefix + ':':<10} {source.description}" for prefix, source in SOURCES.items())
    parser = argparse.ArgumentParser(
        prog="kulmine corrections", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="The user's comments, changes and messages on the agent's work, from every place in one list.",
        epilog=f"The prefix of a correction's id names its source:\n{sources}")
    commands = parser.add_subparsers(dest="command", metavar="{list,answer,done}")
    where = argparse.ArgumentParser(add_help=False)
    where.add_argument("--root", type=Path, default=Path.cwd(), metavar="DIR",
                       help="a folder of the project (default: the current one)")
    listing = commands.add_parser("list", parents=[where], help="print the open corrections, one JSON line each (default)")
    which = listing.add_mutually_exclusive_group()
    which.add_argument("--waiting", action="store_true", help="only the comments that wait for an answer")
    which.add_argument("--all", action="store_true", help="the answered and the treated ones too")
    listing.add_argument("--everywhere", action="store_true", help="the corrections of every project of this computer")
    answering = commands.add_parser("answer", parents=[where], help="answer a comment in its thread, as the agent")
    answering.add_argument("id")
    answering.add_argument("text")
    closing = commands.add_parser("done", help="mark changes and messages as treated")
    closing.add_argument("ids", nargs="*", metavar="ID", help="without one, the lines of `list` on the standard input")
    options = parser.parse_args(argv)
    connected_kb = records.kb_module.connected()
    if options.command == "list" and connected_kb and records.folder(connected_kb):
        # The cloud sessions and the user's other computers write there too. Without a network the ones here still show.
        records.sync_and_record(connected_kb)
    try:
        if options.command == "list":
            for correction in corrections(scope_of(options.root, options.everywhere), options.all, options.waiting):
                print(json.dumps(correction, ensure_ascii=False))
        elif options.command == "answer":
            answer(options.root, options.id, options.text)
        else:
            listed_ids = [] if options.ids else [json.loads(line)["id"] for line in sys.stdin if line.strip()]
            n_of_treated = treat(options.ids or [listed_id for listed_id in listed_ids
                                                 if not source_of(listed_id)[0].is_comment])
            print(f"{n_of_treated} marked as treated")
    except (Invalid, ValueError, KeyError) as error:
        print(f"kulmine corrections: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

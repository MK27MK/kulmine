"""Give each note of the user's knowledge base (KB) an id, so a rename or a move never separates it from the agent's
version of it.

`give_ids` runs once, when the user asks for it (`kulmine kb ids`, or the KB screen): one commit on the user's branch
adds the id to every committed note and nothing else, and the user's unsaved edits stay unsaved. From then on
`give_missing_ids` adds the id to each note born outside kulmine. Private folders stay closed. Standard library only,
Python 3.9 or later.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path

import ai_copy
import kb as kb_module
import kb_merge
import kb_version
import note_text
from kb_version import File, Version

IDS_SUBJECT = "Give every note an id"
# A note written a moment ago may still be open in another editor: its id waits.
QUIET_SECONDS = 60


def disk_version(kb: Path, cache: kb_version.DiskCache | None = None) -> Version:
    return (cache or kb_version.DiskCache()).version(kb, kb_module.excluded(kb), kb_module.attachment_folder(kb))


def agent_version(kb: Path) -> Version | None:
    if not ai_copy.is_repository(kb) or not ai_copy.ai_branches(kb):
        return None
    return ai_copy.committed_version(kb, ai_copy.AI_BRANCH)


def has_ids(version: Version) -> bool:
    """Whether kulmine gave ids to this KB: one note with an id in kulmine's form is enough."""
    return any(note_text.OWN_ID.fullmatch(note_id) for note_id in version.ids.values())


def missing_ids(user: Version, agent: Version | None) -> dict[str, str]:
    """The id for each note of the user's that lacks one: the id the agent's version of the note already has, or a new
    one."""
    lacking_paths = kb_version.lacking_ids(user.notes, user.ids, agent.ids if agent else {})
    agent_path_by_path = kb_version.paired(user, agent) if agent and lacking_paths else {}
    taken_ids = set(user.ids.values())
    id_by_path = {}
    for path in lacking_paths:
        agent_id = agent.ids.get(agent_path_by_path.get(path, "")) if agent else None
        id_by_path[path] = agent_id if agent_id and agent_id not in taken_ids else note_text.new_id()
        taken_ids.add(id_by_path[path])
    return id_by_path


def write_text(file: Path, text: str) -> None:
    """Replace the file in one step, so an editor or a sync client never reads half of it."""
    file.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=file.parent, prefix=".kulmine-")
    try:
        with os.fdopen(descriptor, "wb") as written:
            written.write(text.encode("utf-8", errors="surrogateescape"))
        os.chmod(temporary, file.stat().st_mode & 0o777 if file.exists() else 0o644)
        os.replace(temporary, file)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def give_ids(kb: Path) -> dict:
    """Add an id to every note, in one commit on the user's branch for the committed ones, then bring them to the
    agent's notes. Returns the number of notes and the commit to revert to undo it."""
    if ai_copy.is_repository(kb) and ai_copy.is_notes_only(kb):
        raise kb_module.Invalid("a cloud session only reads your branch of the KB: give the notes their ids on your "
                                "computer")
    user = disk_version(kb)
    id_by_path = missing_ids(user, agent_version(kb))
    commit = commit_ids(kb, id_by_path) if id_by_path and ai_copy.is_repository(kb) else ""
    for path, note_id in id_by_path.items():
        write_text(kb / path, note_text.with_id(path, user.text(path), note_id))
    if commit:
        # The files changed on the disk with their commit: git looks at them again and finds them equal.
        ai_copy.git(kb, "update-index", "-q", "--refresh", check=False)
    if ai_copy.is_repository(kb):
        ai_copy.open_copy(kb)
    return {"n_of_notes": len(id_by_path), "commit": commit}


def commit_ids(kb: Path, id_by_path: dict[str, str]) -> str:
    """Commit the ids alone on the user's branch. The user's index gets them too, and keeps every other change the user
    staged. "" when no note with a new id was ever committed."""
    head = ai_copy.git(kb, "rev-parse", "HEAD").strip()
    committed = ai_copy.committed_version(kb, head)
    text_by_path = {path: note_text.with_id(path, committed.text(path), note_id) for path, note_id in id_by_path.items()
                    if committed.is_note(path)}
    if not text_by_path:
        return ""
    with_new_ids = kb_merge.Merged()
    with_new_ids.files = dict(committed.files)
    with_new_ids.text_by_path = text_by_path
    commit = ai_copy.git(kb, "commit-tree", ai_copy.write_tree(kb, with_new_ids), "-p", head, "-m", IDS_SUBJECT).strip()
    version_with_ids = ai_copy.committed_version(kb, commit)
    staged_file_by_path = staged_files(kb)
    entries = []
    for path in text_by_path:
        file = staged_file_by_path.get(path)
        if file is None:
            continue
        if file.blob == committed.files[path].blob:
            entries.append(f"{file.mode} {version_with_ids.files[path].blob}\t{path}\0")
        else:
            staged_text = kb_version.read_blobs(kb, [file.blob])[file.blob].decode("utf-8", errors="surrogateescape")
            text = note_text.with_id(path, staged_text, id_by_path[path])
            entries.append(f"{file.mode} {written_blob(kb, text)}\t{path}\0")
    branch = ai_copy.kb_branch(kb)
    ai_copy.git(kb, "update-ref", "-m", IDS_SUBJECT, f"refs/heads/{branch}", commit, head)
    ai_copy.git(kb, "update-index", "-z", "--index-info", stdin="".join(entries))
    return commit


def staged_files(kb: Path) -> dict[str, File]:
    file_by_path = {}
    for entry in filter(None, ai_copy.git(kb, "ls-files", "-s", "-z").split("\0")):
        description, path = entry.split("\t", 1)
        mode, blob, stage = description.split()
        if stage == "0":
            file_by_path[path] = File(mode, blob)
    return file_by_path


def written_blob(kb: Path, text: str) -> str:
    content = text.encode("utf-8", errors="surrogateescape")
    completed = subprocess.run(["git", "-C", str(kb), "hash-object", "-w", "--no-filters", "--stdin"], check=True,
                               capture_output=True, input=content)
    return completed.stdout.decode().strip()


def give_missing_ids(kb: Path, user: Version, agent: Version | None) -> int:
    """Add the id to the notes born outside kulmine, or copied there from another note, once they rest for a minute:
    on the disk alone, for the next backup to commit. Returns their number."""
    if not has_ids(user):
        return 0
    n_of_new_ids = 0
    for path, note_id in missing_ids(user, agent).items():
        file = kb / path
        if time.time() - file.stat().st_mtime < QUIET_SECONDS:
            continue
        write_text(file, note_text.with_id(path, user.text(path), note_id))
        n_of_new_ids += 1
    return n_of_new_ids

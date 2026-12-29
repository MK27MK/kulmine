"""The undo history of the knowledge base (KB) screen: each change of the user as the files it wrote and moved.

A change runs whole or not at all. Undo and redo put the files back only while they still hold the text the change left
there, so an edit made meanwhile in another program, or by the agent, is never lost. The history lives as long as the
web app's server. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

import kb as kb_module
from kb_ids import write_text

MAX_CHANGES = 200


@dataclass
class Write:
    """A file written: its text before, None for a new file, and its text after, None for a file taken back."""

    file: Path
    before: Optional[str]
    after: Optional[str]

    def inverse(self) -> Write:
        return Write(self.file, self.after, self.before)

    def check(self) -> None:
        if text_of(self.file) != self.before:
            is_skill = kb_module.is_skill_file("/".join(self.file.parts[-3:]))
            raise kb_module.Changed(f"{self.file.parent.name if is_skill else self.file.name} changed meanwhile, so kulmine left "
                                    "it as it is.")

    def run(self) -> None:
        if self.after is None:
            self.file.unlink()
        else:
            write_text(self.file, self.after)

    @property
    def files(self) -> list[Path]:
        return [self.file]


@dataclass
class Move:
    """A file or a whole folder moved: to another folder, to another name, or to the trash."""

    source: Path
    destination: Path

    def inverse(self) -> Move:
        return Move(self.destination, self.source)

    def check(self) -> None:
        if not self.source.exists():
            raise kb_module.Changed(f"{self.source.name} moved meanwhile, so kulmine left it as it is.")
        # On a case-insensitive disk `kelly.md` and `Kelly.md` are one file: that rename is free to go.
        if self.destination.exists() and not self.destination.samefile(self.source):
            raise kb_module.Invalid(f"{self.destination.stem} already exists in {self.destination.parent.name}.")

    def run(self) -> None:
        self.destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(self.source, self.destination)
        except OSError:
            # The trash can sit on another disk.
            shutil.move(self.source, self.destination)

    @property
    def files(self) -> list[Path]:
        return [self.source, self.destination]


@dataclass
class MakeFolder:
    folder: Path

    def inverse(self) -> RemoveFolder:
        return RemoveFolder(self.folder)

    def check(self) -> None:
        if self.folder.exists():
            raise kb_module.Invalid(f"{self.folder.name} already exists in {self.folder.parent.name}.")

    def run(self) -> None:
        self.folder.mkdir(parents=True)

    @property
    def files(self) -> list[Path]:
        return []


@dataclass
class RemoveFolder:
    folder: Path

    def inverse(self) -> MakeFolder:
        return MakeFolder(self.folder)

    def check(self) -> None:
        if not self.folder.is_dir() or any(self.folder.iterdir()):
            raise kb_module.Changed(f"{self.folder.name} changed meanwhile, so kulmine left it as it is.")

    def run(self) -> None:
        self.folder.rmdir()

    @property
    def files(self) -> list[Path]:
        return []


@dataclass
class OpenFolder:
    """A folder the files of a change need. Taken back, it goes away unless something else is in it by then."""

    folder: Path

    def inverse(self) -> CloseFolder:
        return CloseFolder(self.folder)

    def check(self) -> None:
        pass

    def run(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)

    @property
    def files(self) -> list[Path]:
        return []


@dataclass
class CloseFolder:
    folder: Path

    def inverse(self) -> OpenFolder:
        return OpenFolder(self.folder)

    def check(self) -> None:
        pass

    def run(self) -> None:
        if self.folder.is_dir() and not any(self.folder.iterdir()):
            self.folder.rmdir()

    @property
    def files(self) -> list[Path]:
        return []


Step = Union[Write, Move, MakeFolder, RemoveFolder, OpenFolder, CloseFolder]


@dataclass
class Change:
    label: str
    steps: list[Step]
    note: str = ""
    """The note the screen shows again when this change is undone or redone."""
    typing: str = ""
    """The field the user is typing in: its saves, one after the other, make one change."""
    shared_commit: str = ""
    """For a change the user took from the agent, the last version both sides shared before it."""

    @property
    def files(self) -> list[Path]:
        return [file for step in self.steps for file in step.files]


@dataclass
class History:
    past: list[Change] = field(default_factory=list)
    future: list[Change] = field(default_factory=list)

    def run(self, change: Change) -> None:
        run_steps(change.steps)
        self.future.clear()
        last_change = self.past[-1] if self.past else None
        if last_change and change.typing and last_change.typing == change.typing:
            [first_save], [save] = last_change.steps, change.steps
            last_change.steps = [Write(save.file, first_save.before, save.after)]
            return
        self.past.append(change)
        del self.past[:-MAX_CHANGES]

    def undo(self) -> Change:
        if not self.past:
            raise kb_module.Invalid("Nothing to undo.")
        run_steps([step.inverse() for step in reversed(self.past[-1].steps)])
        self.future.append(self.past.pop())
        return self.future[-1]

    def redo(self) -> Change:
        if not self.future:
            raise kb_module.Invalid("Nothing to redo.")
        run_steps(self.future[-1].steps)
        self.past.append(self.future.pop())
        # The next key typed in the same field starts a change of its own.
        self.past[-1].typing = ""
        return self.past[-1]


def moves_at_once(kb: Path, new_path_by_path: dict[str, str], steps_between: Iterable[Step] = ()) -> Iterator[Step]:
    """Move files or folders that swap paths: each waits in a folder of kulmine until all of them have left.
    `steps_between` run while they wait."""
    waiting_folder = kb / ".kulmine" / f"moving-{uuid.uuid4().hex[:12]}"
    if new_path_by_path:
        yield MakeFolder(waiting_folder)
    for slot, path in enumerate(new_path_by_path):
        yield Move(kb / path, waiting_folder / str(slot))
    yield from steps_between
    for slot, new_path in enumerate(new_path_by_path.values()):
        yield Move(waiting_folder / str(slot), kb / new_path)
    if new_path_by_path:
        yield RemoveFolder(waiting_folder)


def text_of(file: Path) -> str | None:
    try:
        return file.read_bytes().decode("utf-8", errors="surrogateescape")
    except FileNotFoundError:
        return None


def run_steps(steps: list[Step]) -> None:
    """Run the steps in order. One that no longer applies, or fails, takes back the ones before it."""
    completed_steps: list[Step] = []
    try:
        for step in steps:
            step.check()
            step.run()
            completed_steps.append(step)
    except (kb_module.Invalid, OSError):
        for step in reversed(completed_steps):
            step.inverse().run()
        raise

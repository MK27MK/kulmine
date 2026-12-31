"""The routes of the web app that set up the parts of kulmine (`setup.py`): the state of every part, the forms where the user
connects Linear, signs in to it and chooses the languages and the private names, the install of the desktop app, and the skipped
parts.

A change answers with the new state and its own id. The Undo of the Architecture screen sends the id back to `/api/setup/restore`,
which writes the earlier text of each file the change touched, and answers with the id for the Redo.

A credential the user pastes in a form stays in the memory of this server until the user picks the team. It then goes into the
file of `linear_headers.py`, and no answer carries it back to the screen.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import urllib.parse
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import NamedTuple

import setup  # the folders of the modules below join the path when it loads
import desktop
import kb
import linear
import linear_headers
import pages
import personal_data
import privacy
import records
import repository
import settings

PREFIX = "/api/setup"
CLAUDE_APP = Path("/Applications/Claude.app")
# The files of the project the forms change. The user's colleagues get them once they are committed.
PROJECT_FILES = (settings.CONFIG, ".mcp.json", ".claude/settings.json")


class FileChange(NamedTuple):
    """The text of each file a change touched, before and after it: None for an absent file."""

    earlier_text_by_file: dict[Path, str | None]
    later_text_by_file: dict[Path, str | None]


class DesktopInstall(NamedTuple):
    is_running: bool = False
    error: str = ""


def text_by_file(files: Iterable[Path]) -> dict[Path, str | None]:
    return {file: file.read_text(encoding="utf-8") if file.is_file() else None for file in files}


def files_of_forms(root: Path) -> list[Path]:
    """Every file a form can change, of the project and of the user."""
    main = settings.folder_of_choices(root)
    return [*(main / file for file in PROJECT_FILES), kb.CONFIG, linear_headers.KEYS, personal_data.WORDS_FILE,
            personal_data.DECLINED_FILE]


def write_back(file: Path, text: str | None) -> None:
    if text is None:
        file.unlink(missing_ok=True)
    elif file == linear_headers.KEYS:
        # The file of the credentials is the user's alone to read.
        linear_headers.write_keys(json.loads(text))
    else:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")


def claude_link(request: str, folder: Path) -> str:
    """The address that opens a new session of Claude Code in `folder` with the request in its prompt, for the user to send: in
    the Claude app, or in a terminal for a user who works there or lacks the app."""
    is_in_terminal = os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "cli" or not CLAUDE_APP.is_dir()
    address, folder_name = ("claude-cli://open", "cwd") if is_in_terminal else ("claude://code/new", "folder")
    return f"{address}?{urllib.parse.urlencode({'q': request, folder_name: str(folder)}, quote_via=urllib.parse.quote)}"


def uncommitted_files(root: Path) -> list[str]:
    """The project files the forms and the reviews change that wait for a commit, except the ones git ignores."""
    status = repository.git(settings.folder_of_choices(root), "status", "--porcelain", "--untracked-files=all", "--",
                            *PROJECT_FILES, *(str(settings.CONFIG.parent / name) for name in records.REVIEWS))
    return [line[3:] for line in (status or "").splitlines()]


def requested_access(form: dict) -> linear.Access:
    """The Linear workspace and teams the credential of a form reaches: an app's two codes, a personal API key, or the
    credential this computer keeps for another project."""
    workspace, key, client_id, client_secret = (str(form.get(field) or "").strip()
                                                for field in ("workspace", "key", "client_id", "client_secret"))
    if workspace:
        return linear.stored_access(workspace)
    if key:
        return linear.access_with_key(key)
    if client_id and client_secret:
        return linear.access_with_app(client_id, client_secret)
    raise setup.Invalid("Paste the key, or both codes of the app.")


class SetupRoutes:
    """The methods the web app's handler takes for the setup. Their memory lasts as long as the server."""

    # One choice is read, changed and written at a time: two windows may save at once.
    setup_lock = threading.Lock()
    change_by_id: dict[str, FileChange] = {}
    # The credential Linear accepted while the user picks the team.
    pending_access: linear.Access | None = None
    desktop_install = DesktopInstall()

    def get_setup(self, path: str) -> bool:
        """Answer a reading of the setup. Returns whether the path is one of its own."""
        find_answer = {PREFIX: self.setup_state, f"{PREFIX}/private-words": self.private_words}.get(path)
        if find_answer is None:
            return False
        self.answer_setup(find_answer)
        return True

    def post_setup(self, path: str, form: dict) -> None:
        method_by_name = {"skip": self.skip, "languages": self.choose_languages, "linear/access": self.find_teams,
                          "linear/connect": self.connect_linear, "linear/sign-in": self.sign_in_to_linear,
                          "private-words": self.choose_private_words, "desktop": self.install_desktop_app,
                          "restore": self.restore}
        make_change = method_by_name.get(path.removeprefix(f"{PREFIX}/"))
        if make_change is None:
            return self.send(404, b"not found", "text/plain")
        with self.setup_lock:
            self.answer_setup(lambda: make_change(form))

    def answer_setup(self, find_answer: Callable[[], dict]) -> None:
        try:
            answer = find_answer()
        except (kb.Invalid, ValueError, LookupError, OSError) as error:
            # `str` of a LookupError keeps the quotes of its text.
            return self.json(400, {"error": str(error.args[0]) if isinstance(error, LookupError) and error.args else str(error)})
        self.json(200, answer)

    # ---- The state.
    def setup_state(self, change_id: str = "") -> dict:
        root = self.store.root
        project = setup.Project(root)
        snapshot = setup.snapshot(project)
        for proposal in filter(None, (snapshot["next"], snapshot["suggestion"], *snapshot["parts"])):
            if proposal["action"]["request"]:
                proposal["action"]["link"] = claude_link(proposal["action"]["request"], root)
        files = uncommitted_files(root)
        commit_request = setup.request_for("commit")
        return {**snapshot, "change": change_id,
                "uncommitted": {"files": files, "request": commit_request, "link": claude_link(commit_request, root)},
                "languages": {"chosen": project.languages, "names": setup.LANGUAGE_BY_CODE},
                "linear": {"workspaces": sorted(linear.stored_keys()), "tracker": project.tracker,
                           "new_app_url": linear.NEW_APP_URL, "new_key_url": linear.NEW_KEY_URL},
                "desktop_install": self.desktop_install._asdict()}

    def private_words(self) -> dict:
        """The user's list and the names to propose for it. It asks GitHub for the private repositories, which takes seconds."""
        return {"words": personal_data.private_words(), "suggestions": [
            {"word": suggestion.word, "note": suggestion.note, "is_ticked": suggestion.is_ticked} for suggestion in privacy.suggestions()]}

    # ---- The changes.
    def recorded(self, make_change: Callable[[], object]) -> dict:
        """Make a change and answer with the new state and the id that takes the change back."""
        files = files_of_forms(self.store.root)
        earlier_text_by_file = text_by_file(files)
        make_change()
        later_text_by_file = text_by_file(files)
        changed_files = [file for file in files if earlier_text_by_file[file] != later_text_by_file[file]]
        return self.kept(FileChange({file: earlier_text_by_file[file] for file in changed_files},
                                    {file: later_text_by_file[file] for file in changed_files}))

    def kept(self, change: FileChange) -> dict:
        change_id = uuid.uuid4().hex if change.later_text_by_file else ""
        if change_id:
            self.change_by_id[change_id] = change
        return self.setup_state(change_id)

    def restore(self, form: dict) -> dict:
        change = self.change_by_id.get(str(form.get("change") or ""))
        if change is None:
            raise setup.Invalid("The app restarted after this change. Make the opposite change by hand.")
        if text_by_file(change.later_text_by_file) != change.later_text_by_file:
            raise setup.Invalid("Another program wrote the same file after this change. Make the opposite change by hand.")
        for file, text in change.earlier_text_by_file.items():
            write_back(file, text)
        return self.kept(FileChange(change.later_text_by_file, change.earlier_text_by_file))

    def skip(self, form: dict) -> dict:
        project = setup.Project(self.store.root)
        return self.recorded(lambda: setup.set_skipped(project, [str(form.get("name") or "")], bool(form.get("is_skipped"))))

    def choose_languages(self, form: dict) -> dict:
        root = self.store.root
        # A language equal to the default leaves the file, so the project follows a later change of the default.
        language_by_use = {use: str(form[use]) for use, default in pages.LANGUAGES.items() if form.get(use, default) != default}
        choice_by_key = {key: choice for key, choice in settings.read_config(root).items() if key != "language"}
        return self.recorded(lambda: settings.write_config(
            root, {**choice_by_key, "language": language_by_use} if language_by_use else choice_by_key))

    def find_teams(self, form: dict) -> dict:
        """Check a credential, and answer with its workspace and the teams to pick from."""
        access = requested_access(form)
        if not access.team_by_key:
            raise setup.Invalid(f"The workspace {access.workspace} shows no team to this credential. In Linear, give it access to "
                                "one, then try again.")
        SetupRoutes.pending_access = access
        return {"workspace": access.workspace, "teams": [{"key": key, "name": name} for key, name in access.team_by_key.items()]}

    def connect_linear(self, form: dict) -> dict:
        access, team = self.pending_access, str(form.get("team") or "")
        if access is None or access.workspace != form.get("workspace"):
            raise setup.Invalid("The app restarted meanwhile. Paste the credential again.")
        if team not in access.team_by_key:
            raise setup.Invalid("Pick one of the teams.")

        def connect() -> None:
            linear.store_key(access.workspace, access.credential)
            linear.install_helper()
            linear.connect(settings.folder_of_choices(self.store.root), access.workspace, team)

        answer = self.recorded(connect)
        SetupRoutes.pending_access = None
        return answer

    def sign_in_to_linear(self, form: dict) -> dict:
        access, tracker = requested_access(form), setup.Project(self.store.root).tracker

        def sign_in() -> None:
            linear.store_checked(access, tracker)
            linear.install_helper()

        return self.recorded(sign_in)

    def choose_private_words(self, form: dict) -> dict:
        """Save the names the user ticked, `words`, the ones they saw and left without a tick, `declined`, and the lines they typed,
        `typed`."""
        try:
            typed_names = [personal_data.typed_name(str(line)) for line in form.get("typed") or [] if str(line).strip()]
        except personal_data.UnfindableName as refusal:
            raise setup.Invalid(f"{refusal}.") from refusal
        chosen_names = [*map(str, form.get("words") or []), *typed_names]
        declined_names = [*map(str, form.get("declined") or [])]
        if not chosen_names and not declined_names:
            raise setup.Invalid("Write a name first.")
        return self.recorded(lambda: personal_data.change_words(chosen_names, declined_names))

    def install_desktop_app(self, form: dict) -> dict:
        """Build the app in the background, which takes about a minute the first time. The screen reads the state again to know
        when it ends."""
        if not self.desktop_install.is_running:
            SetupRoutes.desktop_install = DesktopInstall(is_running=True)
            threading.Thread(target=build_desktop_app, daemon=True).start()
        return self.setup_state()


def build_desktop_app() -> None:
    try:
        desktop.install()
        error = ""
    except (desktop.NotBuilt, OSError, subprocess.SubprocessError) as failure:
        error = str(failure)
        print(f"kulmine: {error}", file=sys.stderr)
    SetupRoutes.desktop_install = DesktopInstall(error=error)

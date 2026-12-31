"""Keep the user's knowledge base (KB) up to date while the web app runs: the backup to GitHub, the ids of the notes
born in another program, the user's latest edits in the agent's version.

The backup commits every change of the KB on the user's branch, takes in the commits of their other computers and
pushes. Its interval and commit message start as the ones of the user's Obsidian Git plugin; without the plugin the
backup is off until the user turns it on in the KB screen. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import datetime
import json
import re
import shlex
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

import ai_copy
import kb as kb_module
import kb_ids
import page_data
import records
from kb_compare import AI, MINE
from kb_sides import KBSides
from kb_version import Version

try:
    import fcntl
except ImportError:  # Windows has no file locks of this kind: there each web app works on its own.
    fcntl = None  # type: ignore[assignment]

OBSIDIAN_GIT = "obsidian-git"
DEFAULT_MESSAGE = "KB backup: {{date}}"
DEFAULT_DATE_FORMAT = "YYYY-MM-DD HH:mm:ss"
STRFTIME_BY_TOKEN = {"YYYY": "%Y", "MM": "%m", "DD": "%d", "HH": "%H", "mm": "%M", "ss": "%S"}
BACKUPS = "kb-backups.json"
MAX_MINUTES = 24 * 60
TICK_SECONDS = 15
# The user's notes reach the agent, and get a missing id, once they rest: a half-written sentence waits.
REST_SECONDS = 60


def obsidian_git_settings(kb: Path) -> dict:
    """The settings of the Obsidian Git plugin, when the user has it turned on; {} otherwise."""
    obsidian_folder = kb / ".obsidian"
    try:
        if OBSIDIAN_GIT not in json.loads((obsidian_folder / "community-plugins.json").read_text(encoding="utf-8")):
            return {}
        return dict(json.loads((obsidian_folder / "plugins" / OBSIDIAN_GIT / "data.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


def minutes_between_backups(kb: Path) -> int:
    """0 when the backup is off."""
    chosen_minutes = kb_module.read_config().get("backup_minutes")
    if chosen_minutes is None:
        chosen_minutes = obsidian_git_settings(kb).get("autoSaveInterval") or 0
    return max(0, int(chosen_minutes))


def choose_minutes(minutes: int) -> None:
    if not 0 <= minutes <= MAX_MINUTES:
        raise kb_module.Invalid("Choose an interval between a minute and a day.")
    kb_module.save_config({**kb_module.read_config(), "backup_minutes": minutes})


def commit_message(kb: Path, n_of_files: int, now: datetime.datetime) -> str:
    plugin_settings = obsidian_git_settings(kb)
    date_format = re.sub("|".join(STRFTIME_BY_TOKEN), lambda token: STRFTIME_BY_TOKEN[token[0]],
                         str(plugin_settings.get("commitDateFormat") or DEFAULT_DATE_FORMAT))
    message = str(plugin_settings.get("autoCommitMessage") or DEFAULT_MESSAGE)
    for placeholder, replacement in (("{{date}}", now.strftime(date_format)), ("{{hostname}}", socket.gethostname()),
                               ("{{numFiles}}", str(n_of_files))):
        message = message.replace(placeholder, replacement)
    return message


def remote_of(kb: Path) -> str:
    """The remote repository the backup exchanges commits with: the one the user's branch follows, else `origin`; "" when
    the KB has none, and the backup only commits."""
    followed_remote = (ai_copy.git(kb, "config", f"branch.{ai_copy.kb_branch(kb)}.remote", check=False) or "").strip()
    remotes = ai_copy.git(kb, "remote").split()
    return next((remote for remote in (followed_remote, "origin") if remote in remotes), "")


def back_up(kb: Path) -> None:
    """Commit the user's changes, merge their commits from GitHub and push. Raises ai_copy.Invalid when git needs the
    user; the KB then stays as the commit left it."""
    branch = ai_copy.kb_branch(kb)
    if ai_copy.commit_id(kb, "MERGE_HEAD"):
        raise ai_copy.Invalid("A merge is open in the KB. Finish it in a terminal, then back up again.")
    ai_copy.git(kb, "add", "-A")
    staged_paths = ai_copy.git(kb, "diff", "--cached", "--name-only", "-z").split("\0")[:-1]
    if staged_paths:
        ai_copy.network_git(kb, "commit", "-q", "-m", commit_message(kb, len(staged_paths), datetime.datetime.now()))
    remote = remote_of(kb)
    if not remote:
        return
    ai_copy.network_git(kb, "fetch", "-q", remote)
    upstream = (ai_copy.git(kb, "rev-parse", "--symbolic-full-name", "@{upstream}", check=False) or "").strip()
    remote_branch = upstream if upstream.startswith("refs/remotes/") else f"refs/remotes/{remote}/{branch}"
    if not ai_copy.commit_id(kb, remote_branch):
        # The first push of the branch.
        ai_copy.network_git(kb, "push", "-q", "-u", remote, branch)
        return
    if ai_copy.git(kb, "merge-base", "--is-ancestor", remote_branch, "HEAD", check=False) is None:
        try:
            ai_copy.network_git(kb, "merge", "-q", "--no-edit", remote_branch)
        except ai_copy.Invalid as error:
            conflicting_paths = ai_copy.git(kb, "diff", "--name-only", "--diff-filter=U").split("\n")[:-1]
            subprocess.run([*ai_copy.GIT, "-C", str(kb), "merge", "--abort"], capture_output=True)
            raise ai_copy.Invalid(
                f"{', '.join(conflicting_paths) or 'My KB'} changed in the same lines here and on GitHub. Run "
                f"git -C {shlex.quote(str(kb))} merge {remote_branch}, then resolve the conflicts.") from error
    if ai_copy.commit_id(kb, "HEAD") != ai_copy.commit_id(kb, remote_branch):
        ai_copy.network_git(kb, "push", "-q", "-u", remote, f"{branch}:{remote_branch.split('/', 3)[3]}")


def latest_backup(kb: Path) -> dict:
    """The time of the KB's latest backup and its `error`, "" when it went well."""
    return page_data.stored_json(BACKUPS).get(str(kb)) or {"at": 0, "error": ""}


def backup_state(kb: Path) -> dict:
    """What the screen shows of the backup: the latest one, the `minutes` between two, `has_remote` and the
    error of the latest sync of the user's records (`records.py`)."""
    return {**latest_backup(kb), "minutes": minutes_between_backups(kb),
            "records_error": records.sync_state(kb)["error"] if records.folder(kb) else "",
            "has_remote": ai_copy.is_repository(kb) and bool(remote_of(kb))}


def back_up_and_record(kb: Path) -> dict:
    """Back up the user's branch, and the agent's when GitHub has it."""
    error_message = ""
    try:
        back_up(kb)
        if ai_copy.is_synced(kb) and (ai_copy.copy_path(kb) / ".git").exists():
            ai_copy.sync(kb)
    except (ai_copy.Invalid, OSError) as error:
        error_message = str(error)
    if records.folder(kb):
        records.sync_and_record(kb)
    backup = {"at": time.time(), "error": error_message}
    page_data.store_json(BACKUPS, {**page_data.stored_json(BACKUPS), str(kb): backup})
    return backup


@contextmanager
def only_one_web_app() -> Iterator[bool]:
    """Whether this web app is the one at work on the KB now: each project has a web app of its own."""
    page_data.HOME.mkdir(parents=True, exist_ok=True)
    with open(page_data.HOME / "kb-upkeep.lock", "w") as lock:
        try:
            if fcntl:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


class Upkeep:
    """The work of the background thread."""

    def __init__(self, open_sides: Callable[[], Optional[KBSides]]) -> None:
        self.open_sides = open_sides
        self.resting_version: Version | None = None
        self.resting_since = 0.0
        self.version_the_agent_has: Version | None = None

    def start(self) -> None:
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        while True:
            time.sleep(TICK_SECONDS)
            try:
                records.keep_up(time.time())
                self.tick(time.time())
            except (ai_copy.Invalid, kb_module.Invalid, OSError, ValueError):
                # The next tick tries again; the screen shows the errors of a sync and of a backup.
                continue

    def tick(self, now: float) -> None:
        sides = self.open_sides()
        if sides is None or not ai_copy.is_repository(sides.kb) or ai_copy.is_notes_only(sides.kb):
            return
        with only_one_web_app() as is_at_work:
            if not is_at_work:
                return
            self._refresh_agent_version(sides, now)
            minutes = minutes_between_backups(sides.kb)
            if minutes and now - latest_backup(sides.kb)["at"] >= minutes * 60:
                back_up_and_record(sides.kb)

    def _refresh_agent_version(self, sides: KBSides, now: float) -> None:
        user_version = sides.comparison().version_by_side[MINE]
        if user_version is not self.resting_version:
            self.resting_version, self.resting_since = user_version, now
        if user_version is self.version_the_agent_has or now - self.resting_since < REST_SECONDS:
            return
        with sides.lock:
            comparison = sides.comparison()
            if kb_ids.give_missing_ids(sides.kb, comparison.version_by_side[MINE], comparison.version_by_side[AI]):
                self.resting_version = sides.comparison().version_by_side[MINE]
        if sides.sync() or not sides.has_agent:
            self.version_the_agent_has = self.resting_version

    def finish(self) -> None:
        """The last backup before the web app stops."""
        sides = self.open_sides()
        if sides and ai_copy.is_repository(sides.kb) and minutes_between_backups(sides.kb):
            back_up_and_record(sides.kb)

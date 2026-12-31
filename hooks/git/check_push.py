#!/usr/bin/env python3
"""Stop a push that would publish personal data (`push_check` in `hooks/switches.py`).

Git runs it before every push, through the lines `install_push_check.py` adds to the repository's `pre-push` hook. A push
typed in a terminal passes there too, while Claude Code's hooks see only the agent's. Git passes the remote's name and URL as
arguments, and on stdin one line for each ref it pushes. The commits to check are the ones the remote lacks, by the
remote-tracking branches of this clone. Of each it reads the added lines and the names of the files, the message, the author and the committer
(`personal_data.py` knows what to look for), then the names of the new branches and the annotated tags.

A push to a private repository goes through unread. The host answers whether the repository is public: `git ls-remote`
without credentials. A repository that gives no clear answer is checked as a public one.

gitleaks and trufflehog, the usual tools for this moment, look for secrets alone. gitleaks reads neither messages nor
authors, trufflehog tries each secret it finds on its provider's servers, and each is one more program to install, so the
check is kulmine's own.

It leaves out the content of binary files. An error inside the check stops the push too, with the way to skip it.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402
import switches  # noqa: E402
from personal_data import EMAIL, LOCAL_REF, Match, PersonalData, private_words  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[2]
ALLOWED = "kulmine.allowed"  # The git setting with the codes of the matches the user let through in this repository.
# Refs that hold the user's sessions, and history rewritten to remove personal data.
LOCAL_REFS = ("refs/notes/kulmine", "refs/kulmine/")
MAX_PLACES_SHOWN = 5
VISIBILITY_TIMEOUT_SECONDS = 15
# The environment variables that tie git to the repository it pushes from, or ask the user for a password.
REPOSITORY_VARIABLES = frozenset("""
GIT_DIR GIT_COMMON_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_NAMESPACE GIT_PREFIX GIT_ASKPASS SSH_ASKPASS
""".split())

# The options that make git's patches the same under every user configuration: without context lines, and for a merge the
# lines that differ from both sides.
PATCH = ("-c", "core.quotePath=false", "-c", "log.showSignature=false", "-c", "log.showRoot=true", "log", "--no-color")
DIFF = ("--patch", "--unified=0", "--cc", "--find-renames", "--no-ext-diff", "--no-textconv", "--submodule=short",
        "--src-prefix=a/", "--dst-prefix=b/")
HUNK = re.compile(r"(@@+)((?: -\d+(?:,\d+)?)+) \+(\d+)(?:,(\d+))? @@")
# The answers of the host itself that ask for credentials. A proxy on the way that refuses the connection answers nothing.
REFUSED = re.compile(r"could not read Username|Authentication failed|repository '[^']*' not found|"
                     r"requested URL returned error: 40[134]")


class Failed(Exception):
    """A git command that failed."""


class PushedRef(NamedTuple):
    local_name: str
    local_sha: str
    remote_name: str
    remote_sha: str

    @property
    def is_deletion(self) -> bool:
        return not self.local_sha.strip("0")

    @property
    def is_new(self) -> bool:
        return not self.remote_sha.strip("0")


class Place(NamedTuple):
    commit: str  # empty for the name of a branch
    where: str

    def __str__(self) -> str:
        return f"{self.commit[:8]}  {self.where}".strip()


def git(*arguments: str, stdin: str | None = None) -> str:
    completed = subprocess.run(["git", *arguments], input=stdin, capture_output=True, encoding="utf-8", errors="replace")
    if completed.returncode:
        raise Failed(f"git {arguments[0]}: {completed.stderr.strip()}")
    return completed.stdout


def git_setting(*arguments: str) -> list[str]:
    """The values of a git setting; none when it is missing."""
    completed = subprocess.run(["git", "config", *arguments], capture_output=True, encoding="utf-8", errors="replace")
    return completed.stdout.split()


# The remote

def web_address(url: str) -> str | None:
    """The `https` address of a remote, whatever protocol the clone uses; None for a folder on this computer."""
    ssh = re.fullmatch(r"(?:ssh://)?(?:[^@/]+@)?([\w.-]+)(?::\d+/|[:/])(.+)", url)
    if re.match(r"https?://", url):
        return re.sub(r"(?<=://)[^@/]*@", "", url)
    if url.startswith(("file:", "/", ".")) or not ssh or re.match(r"[A-Za-z]:[\\/]", url):
        return None
    host, path = ssh.groups()
    return f"https://{ssh_host(host)}/{path.lstrip('/')}"


def ssh_host(host: str) -> str:
    """The host an alias of the user's SSH configuration stands for, as in `git@github-work:acme/shop`."""
    try:
        ssh_settings = subprocess.run(["ssh", "-G", "--", host], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return host
    known = re.search(r"^hostname (\S+)$", ssh_settings, re.M)
    return known.group(1) if known else host


def is_public(address: str) -> bool | None:
    """Whether anyone can read the repository; None when its host gives no clear answer."""
    environment = {name: setting for name, setting in os.environ.items() if name not in REPOSITORY_VARIABLES}
    with tempfile.TemporaryDirectory() as empty_home:
        # Away from the repository and from the user's home, git finds no credentials.
        environment.update(HOME=empty_home, XDG_CONFIG_HOME=empty_home, GIT_TERMINAL_PROMPT="0", LC_ALL="C",
                           GIT_CEILING_DIRECTORIES=str(Path(empty_home).parent))
        try:
            answer = subprocess.run(["git", "-c", "credential.helper=", "ls-remote", "--", address, "HEAD"], cwd=empty_home,
                                    env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                    errors="replace", timeout=VISIBILITY_TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            return None
    if answer.returncode == 0:
        return True
    return False if REFUSED.search(answer.stderr) else None


def visibility(remote: str, url: str) -> bool | None:
    """Whether the remote is public: the user's word (`remote.<name>.kulmine-public`), or the host's answer."""
    chosen = git_setting("--type=bool", "--get", f"remote.{remote}.kulmine-public")
    if chosen:
        return chosen[-1] == "true"
    address = web_address(url)
    return is_public(address) if address else False


def readable(url: str) -> str:
    """The remote as the user names it: `github.com/ada/shop`."""
    return re.sub(r"^https?://|\.git/?$", "", web_address(url) or url)


# The commits

def commits_to_publish(refs: list[PushedRef], remote: str, is_named: bool) -> list[str]:
    """The commits the remote lacks, oldest first. Git keeps remote-tracking branches only for a remote with a name."""
    if not refs:
        return []
    tips = [ref.local_sha for ref in refs]
    known_shas = [ref.remote_sha for ref in refs if not ref.is_new and has_object(ref.remote_sha)]
    revisions = [*tips, *(f"^{sha}" for sha in known_shas)]
    trackers = git("for-each-ref", "--format=^%(objectname)", f"refs/remotes/{remote}/").split() if is_named else []
    return git("rev-list", "--reverse", "--stdin", stdin="\n".join([*revisions, *trackers]) + "\n").split()


def has_object(sha: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", sha], capture_output=True).returncode == 0


def texts_of(commits: list[str]) -> Iterator[tuple[Place, str]]:
    """Every line of text the commits publish, each with its place."""
    if commits:
        yield from descriptions(commits)
        yield from file_names(commits)
        yield from added_lines(commits)


def descriptions(commits: list[str]) -> Iterator[tuple[Place, str]]:
    """The author, the committer and the message of each commit."""
    records = git(*PATCH, "--no-walk=unsorted", "--stdin", "-z", "--no-patch", "--format=%H%n%an <%ae>%n%cn <%ce>%n%B",
                  stdin="\n".join(commits) + "\n")
    for record in filter(None, records.split("\0")):
        commit, author, committer, *message_lines = record.split("\n")
        yield Place(commit, "author"), author
        yield Place(commit, "committer"), committer
        for number, line in enumerate(message_lines, 1):
            yield Place(commit, f"message, line {number}"), line


def file_names(commits: list[str]) -> Iterator[tuple[Place, str]]:
    """The name of each file a commit adds or renames."""
    names = git(*PATCH, "--no-walk=unsorted", "--stdin", "-z", "--cc", "--find-renames", "--name-only", "--diff-filter=ACR",
                "--format=%x01%H", stdin="\n".join(commits) + "\n")
    commit = ""
    for name in (name.lstrip("\n") for name in names.split("\0")):
        if name.startswith("\1"):
            commit = name[1:]
        elif name:
            yield Place(commit, f"{name} (file name)"), name


def added_lines(commits: list[str]) -> Iterator[tuple[Place, str]]:
    """The lines each commit adds to the text files, as git prints them: a first push may hold gigabytes."""
    with tempfile.TemporaryFile() as revisions:
        revisions.write("\n".join(commits).encode() + b"\n")
        revisions.seek(0)
        process = subprocess.Popen(["git", *PATCH, "--no-walk=unsorted", "--stdin", *DIFF, "--format=%x00%H"],
                                   stdin=revisions, stdout=subprocess.PIPE)
        assert process.stdout
        with process.stdout as patch:
            yield from added_lines_in(line.decode("utf-8", "replace").rstrip("\r\n") for line in patch)
    if process.wait():
        raise Failed("git log could not show the changes of the commits")


def added_lines_in(patch: Iterable[str]) -> Iterator[tuple[Place, str]]:
    """Read git's patches. The counts in the head of a hunk (`@@ -3,2 +3,4 @@`) tell its lines from the next header, since an
    added line can look like one. A merge has one column of signs for each parent (`@@@ -1 -1 +1,2 @@@`)."""
    commit = file = ""
    n_of_parents = number = new_left = 0
    old_left: list[int] = []
    for line in patch:
        if new_left > 0 or any(count > 0 for count in old_left):
            signs = line[:n_of_parents]
            if signs.startswith("\\"):  # `\ No newline at end of file`
                continue
            is_removed = "-" in signs
            old_left = [count - (sign == ("-" if is_removed else " "))
                        for count, sign in zip(old_left, signs.ljust(n_of_parents))]
            if is_removed:
                continue
            if "+" in signs:
                yield Place(commit, f"{file}:{number}"), line[n_of_parents:]
            number, new_left = number + 1, new_left - 1
        elif line.startswith("\0"):
            commit = line[1:]
        elif line.startswith("+++ "):
            file = line[4:].rstrip("\t").strip('"').removeprefix("b/")
        elif hunk := HUNK.match(line):
            n_of_parents = len(hunk.group(1)) - 1
            old_left = [int((span.split(",") + ["1"])[1]) for span in hunk.group(2).split()]
            number, new_left = int(hunk.group(3)), int(hunk.group(4) or 1)


def ref_texts(refs: Iterable[PushedRef]) -> Iterator[tuple[Place, str]]:
    """The names of the new branches and tags, and the text of the annotated tags."""
    for ref in refs:
        if ref.is_new:
            yield Place("", f"{ref.remote_name} (name)"), ref.remote_name.split("/", 2)[-1]
        if ref.local_name.startswith("refs/tags/") and git("cat-file", "-t", ref.local_sha).strip() == "tag":
            for line in git("cat-file", "tag", ref.local_sha).splitlines():
                yield Place("", f"{ref.local_name} (annotated tag)"), line


# The report

def places_by_match(texts: Iterable[tuple[Place, str]], personal_data: PersonalData) -> dict[Match, list[Place]]:
    """Each piece of personal data with its places, without the ones the user allowed."""
    allowed_codes = set(git_setting("--get-all", ALLOWED))
    found: dict[Match, dict[Place, None]] = {}
    for place, text in texts:
        for match in personal_data.found_in(text):
            if match.code not in allowed_codes:
                found.setdefault(match, {})[place] = None
    return {match: list(places) for match, places in found.items()}


def command() -> str:
    """The way to run kulmine in the user's terminal, where the plugin may have put no command."""
    return "kulmine" if shutil.which("kulmine") else f'python3 "{PLUGIN / "bin" / "kulmine"}"'


def counted(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def report(found: dict[Match, list[Place]]) -> str:
    """The personal data by kind, with the places to fix."""
    lines = []
    for match, places in sorted(found.items(), key=lambda entry: entry[0].kind):
        lines.append(f"  {match.kind}: {match.text}{'' if match.kind == LOCAL_REF else f'   [{match.code}]'}")
        lines += [f"    {place}" for place in places[:MAX_PLACES_SHOWN]]
        if len(places) > MAX_PLACES_SHOWN:
            lines.append(f"    and {counted(len(places) - MAX_PLACES_SHOWN, 'more place')}")
    return "\n".join(lines)


def way_out(found: dict[Match, list[Place]], commits: list[str]) -> str:
    """The commands that fix the commits, or let a false alarm through."""
    commits_to_fix = {place.commit for places in found.values() for place in places if place.commit}
    steps = []
    if any(match.kind == LOCAL_REF for match in found):
        steps.append("Push your branches by name, without --mirror: this ref holds your sessions or the history before a rewrite.")
    if any(match.kind == EMAIL and any(place.where in ("author", "committer") for place in places)
           for match, places in found.items()):
        steps.append("Give your commits a public address first: git config user.email ID+NAME@users.noreply.github.com\n"
                     "    (GitHub shows yours under Settings, Emails), then add --reset-author to the command below.")
    if commits and commits_to_fix == {commits[-1]}:
        steps.append("Fix the last commit: edit the file or the message, then git commit --amend.")
    elif commits_to_fix:
        oldest = next(commit for commit in commits if commit in commits_to_fix)
        base = f"{oldest[:8]}^" if git("log", "-1", "--format=%P", oldest).strip() else "--root"
        steps.append(f"Rewrite the commits above: git rebase -i {base}, with `edit` on each. A new commit that deletes the\n"
                     "    text would still publish the old one.")
    codes = " ".join(match.code for match in found if match.kind != LOCAL_REF)
    if codes:
        steps.append(f"False alarm? Let it through for good in this repository: {command()} privacy allow {codes}")
    return "\n".join(f"  - {step}" for step in steps)


def tell(message: str) -> None:
    print(f"kulmine: {message}", file=sys.stderr, flush=True)


def check(remote: str, url: str, refs: list[PushedRef]) -> int:
    """Check one push. The exit code 1 has git stop it."""
    name = readable(url)
    is_visible = visibility(remote, url)
    if is_visible is False:
        tell(f"{name} is private, so this push needs no check for personal data.")
        return 0
    words = private_words()
    local_refs = [ref for ref in refs if ref.local_name.startswith(LOCAL_REFS) or ref.remote_name.startswith(LOCAL_REFS)]
    checked_refs = [ref for ref in refs if ref not in local_refs]
    commits = commits_to_publish(checked_refs, remote, is_named=remote != url)

    def texts() -> Iterator[tuple[Place, str]]:
        yield from texts_of(commits)
        yield from ref_texts(checked_refs)

    found = places_by_match(texts(), PersonalData(words, Path.home()))
    found.update({Match.of(LOCAL_REF, ref.local_name): [Place("", f"pushed as {ref.remote_name}")] for ref in local_refs})
    if not found:
        hint = "" if words or settings.is_cloud_session() else (
            f" Your list of private names is empty: fill it with `{command()} privacy words suggest`.")
        tell(f"no personal data in the {counted(len(commits), 'new commit')} for {name}.{hint}")
        return 0
    broken_rules = sorted({"PUSH002" if match.kind == LOCAL_REF else "PUSH001" for match in found})
    tell(f"push stopped by {' and '.join(broken_rules)}. {counted(len(found), 'thing')} would become public on {name}:\n\n"
         f"{report(found)}\n\n{way_out(found, commits)}")
    if is_visible is None:
        print(f"  - Its host gave no answer on who can read {name}. If it is private: "
              f"git config remote.{remote}.kulmine-public false", file=sys.stderr)
    return 1


def main() -> int:
    remote, url = sys.argv[1:3]
    refs = [PushedRef(*line.split()) for line in sys.stdin.read().splitlines() if len(line.split()) == 4]
    refs = [ref for ref in refs if not ref.is_deletion]
    if not refs or not switches.is_on("hooks/git/install_push_check.py"):
        return 0
    return check(remote, url, refs)


if __name__ == "__main__":
    try:
        exit_code = main()
    except Exception:
        traceback.print_exc()
        tell("the check for personal data failed, so the push stopped. `git push --no-verify` pushes without it.")
        exit_code = 1
    sys.exit(exit_code)

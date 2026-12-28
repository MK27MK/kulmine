"""The personal data a line of text can hold: a private email address, a secret, a path of the user's home folder, a word of
the user's own list. `check_push.py` looks for it in everything a push would publish.

- Every email address counts as private, except the addresses without a person behind (`noreply`, `git@`, GitHub's
  `users.noreply.github.com`) and the names reserved for examples (`example.com`, `.test`).
- A secret has a format its provider marks with a prefix, or it is a private key, a password in a URL, or a random string
  assigned to a name such as `api_key`. GitHub's push protection knows more formats and checks the push again on its side.
- The user's words live in `private-words.txt`, one per line, in kulmine's configuration folder: on this computer, outside
  every repository. `declined-words.txt`, beside it, keeps the names the user left out, which kulmine proposes without a tick.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple

EMAIL, SECRET, HOME, WORD, LOCAL_REF = (
    "private email address", "secret", "path of your home folder", "word of your list", "ref that stays on your computer")

CONFIG_FOLDER = Path(os.environ.get("KULMINE_CONFIG_HOME")
                     or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kulmine")
WORDS_FILE = CONFIG_FOLDER / "private-words.txt"
DECLINED_FILE = CONFIG_FOLDER / "declined-words.txt"
WORDS_HEADER = """\
# The words no public push may contain: your private projects, clients, people. One per line, in any case.
# "Acme Corp" also stops acme-corp, acme_corp and AcmeCorp. This file stays on this computer.
"""
DECLINED_HEADER = """\
# The names you left out of private-words.txt. kulmine proposes them without a tick, and a push may contain them.
"""
MIN_WORD_CHARS = 3
# What stands between two parts of a name. The check finds the name with any of them, or with none.
BETWEEN_PARTS = r"[\s_-]"
# The mark of a list item before a name, as in `* Acme` and `1. Acme`.
LIST_MARK = re.compile(r"(?:[-*+•·–—]|\d+[.)])\s+")
QUOTES = "\"'“”‘’«»`"
# The characters a name never holds, and a dash or a plus between spaces: they separate two names on one line.
SEPARATOR = re.compile(r"[^\w .&'’@+-]|\s[-+]\s")

EMAIL_ADDRESS = re.compile(
    r"(?<![\w.+%-])([A-Za-z0-9][\w.+%-]{0,63})@((?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24})(?![\w-])")
URL_BEFORE = re.compile(r"://[^\s/]*$")  # The text after it is the username in a URL, as in `ssh://git@host`.
MAILBOXES_OF_NOBODY = frozenset("git noreply no-reply donotreply do-not-reply".split())
EXAMPLE_DOMAINS = tuple("""
example.com example.org example.net example.edu domain.com yourdomain.com company.com yourcompany.com
""".split())
# The endings no mail domain has: the ones reserved for examples and local networks, and the file types of `logo@2x.png`.
NO_MAIL_ENDINGS = frozenset("""
example test invalid localhost local internal lan arpa png jpg jpeg gif svg webp avif ico css js mjs ts tsx jsx json html
service
""".split())
VERSION = re.compile(r"v?\d+(?:\.\d+)+|\dx\.")  # As in `package@1.2.3-beta.rc` and `logo@2x.png`.

SECRET_FORMATS = re.compile("|".join((
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----",
    r"(?<![A-Za-z0-9])(?:" + "|".join((
        r"gh[opusr]_[A-Za-z0-9]{36,}", r"github_pat_[A-Za-z0-9_]{40,}",  # GitHub
        r"glpat-[\w-]{20,}",  # GitLab
        r"(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])",  # Amazon Web Services
        r"AIza[\w-]{35}", r"GOCSPX-[\w-]{28}",  # Google
        r"sk-(?=[\w-]*\d)(?=[\w-]*[A-Z])[\w-]{20,}",  # Anthropic, OpenAI
        r"[sr]k_live_[A-Za-z0-9]{20,}",  # Stripe
        r"xox[abeoprs]-[A-Za-z0-9-]{10,}", r"hooks\.slack\.com/services/T\w+/B\w+/\w+",  # Slack
        r"lin_(?:api|oauth)_[A-Za-z0-9]{32,}",  # Linear
        r"npm_[A-Za-z0-9]{36}", r"pypi-AgEI[\w-]{50,}",  # Package registries
        r"hf_[A-Za-z0-9]{34,}",  # Hugging Face
        r"SG\.[\w-]{22}\.[\w-]{43}",  # SendGrid
        r"\d{8,10}:AA[\w-]{33}",  # Telegram
        r"eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}",  # JSON Web Token
    )) + ")")))
URL_PASSWORD = re.compile(r"://[^\s/:@\"'<>]{0,64}:([^\s/@\"'<>${}]{6,256})@([\w.-]+)")
PLACEHOLDER_PASSWORD = re.compile(r"(?i)pass(?:word|wd)?\d*|secret|postgres|changeme|x+|\*+|\.+|your[\w-]*|example\w*")
# A quoted or bare string after a name that promises a secret; a string that goes on as code, as in `token = read(`, is none.
ASSIGNED = re.compile(
    r"(?i:api[_-]?key|access[_-]?key|secret|token|passw(?:or)?d|credential)[\w-]{0,30}[\"']?\s{0,3}(?::=|[:=])\s{0,3}[\"']?"
    r"([A-Za-z0-9+/_=.~-]{20,512})(?![A-Za-z0-9+/_=.~(\[-])")
# A password a person chose: too short or too plain to look random, but with small and capital letters and digits.
CHOSEN_PASSWORD = re.compile(
    r"(?i:passw(?:or)?d|passphrase)[\w-]{0,30}[\"']?\s{0,3}[:=]\s{0,3}[\"']?"
    r"((?=\S*[a-z])(?=\S*[A-Z])(?=\S*\d)[^\s\"'`<>{}()\[\]$,;.]{10,128})(?=[\"'\s,;]|$)")
MIN_BITS_PER_CHAR = 3.7  # The Shannon entropy that tells a random string from an identifier.

# The home folders of machines nobody owns: containers, cloud sessions, build servers.
SHARED_HOMES = frozenset("root user runner ubuntu debian vscode codespace node admin app docker".split())


class Match(NamedTuple):
    kind: str
    text: str  # as the user reads it: `cut` keeps the first characters of a secret
    code: str  # names the match in `kulmine privacy allow`

    @classmethod
    def of(cls, kind: str, found: str, shown: str | None = None) -> Match:
        return cls(kind, shown or found, hashlib.sha256(f"{kind}\0{found}".encode()).hexdigest()[:8])


def private_words() -> list[str]:
    """The user's list, in the order they wrote it. A line the check can't look for is left out."""
    return [word for word in words_in(WORDS_FILE) if not fault_of(word)]


def declined_words() -> list[str]:
    """The names the user left out of the list."""
    return words_in(DECLINED_FILE)


def words_in(file: Path) -> list[str]:
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    words = [without_marks(line) for line in lines if not line.strip().startswith("#")]
    return [word for word in words if word]


def without_marks(line: str) -> str:
    """The name in a line of a list: `Acme` in `* Acme`, `1. Acme`, `"Acme"` and `Acme,`. The check looks for a whole word, so with
    its mark it would find the name in no file."""
    text = unicodedata.normalize("NFC", line).strip()
    list_mark = LIST_MARK.match(text)
    return text[list_mark.end() if list_mark else 0:].lstrip(QUOTES + "#").rstrip(QUOTES + ".,;:!?").strip()


def fault_of(name: str) -> str:
    """The reason the check can't look for a name, or an empty string. Without its separators, `----` would be in every line and
    `a--` in every line with an `a`."""
    compared_chars = re.sub(BETWEEN_PARTS, "", name)
    if not any(map(str.isalnum, compared_chars)):
        return "A name needs letters or digits"
    if len(compared_chars) < MIN_WORD_CHARS:
        return f"A name needs {MIN_WORD_CHARS} characters or more besides spaces and dashes"
    return ""


class UnfindableName(ValueError):
    """A typed name the check can't look for in a push."""


def typed_name(line: str) -> str:
    """The name in a line the user typed. A line with two names raises `UnfindableName`, and so does a name with a fault."""
    name = without_marks(line)
    if SEPARATOR.search(name):
        raise UnfindableName(f'Write one name at a time, without separators or notes: "{line.strip()}"')
    fault = fault_of(name)
    if fault:
        raise UnfindableName(f'{fault}: "{line.strip()}"')
    return name


def by_key(words: Iterable[str]) -> dict[str, str]:
    """Each word once in any case, as its first spelling."""
    word_by_key: dict[str, str] = {}
    for word in words:
        word_by_key.setdefault(word.casefold(), word)
    return word_by_key


def change_words(chosen: Iterable[str] = (), declined: Iterable[str] = ()) -> None:
    """Put the chosen names on the user's list and take the declined ones off it, for good: a name leaves the declined ones
    once it is on the list again. A name in both is chosen."""
    chosen_by_key, declined_by_key = by_key(chosen), by_key(declined)
    kept_words = [word for word in private_words() if word.casefold() not in declined_by_key]
    listed_by_key = by_key([*kept_words, *chosen_by_key.values()])
    left_out = [word for key, word in by_key([*declined_words(), *declined_by_key.values()]).items() if key not in listed_by_key]
    write_words(WORDS_FILE, WORDS_HEADER, listed_by_key.values())
    if left_out or DECLINED_FILE.exists():
        write_words(DECLINED_FILE, DECLINED_HEADER, left_out)


def write_words(file: Path, header: str, words: Iterable[str]) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(header + "".join(f"{word}\n" for word in words), encoding="utf-8")


def word_pattern(word: str) -> str:
    """The whole word in any case, with any separator or none between its parts. A capital inside a name starts a new word:
    `acme` is in `acmeClient` and in `newAcme`, but not in `acmeist`."""
    parts = f"{BETWEEN_PARTS}*".join(re.escape(part) for part in re.split(f"{BETWEEN_PARTS}+", word) if part)
    return rf"(?:(?<![^\W_])|(?<=[a-z])(?=[A-Z]))(?i:{parts})(?:(?![^\W_])|(?<=[a-z])(?=[A-Z]))"


def home_pattern(home: Path) -> str | None:
    """The path of the home folder with any separator, and as Claude Code writes it in a folder's name (`-Users-ada`)."""
    parts = [part for part in re.split(r"[\\/]+", str(home)) if part]
    if len(parts) < 2 or parts[-1].lower() in SHARED_HOMES:
        return None
    path = r"[\\/]+".join(map(re.escape, parts))
    folder_name = "-".join(re.sub(r"[^A-Za-z0-9]", "-", part) for part in parts)
    return rf"(?:[\\/]{path}|\b{path}|-{folder_name})(?![A-Za-z0-9_])"


def is_example(domain: str) -> bool:
    return domain.rpartition(".")[2] in NO_MAIL_ENDINGS or f".{domain}".endswith(tuple(f".{name}" for name in EXAMPLE_DOMAINS))


def is_private(mailbox: str, domain: str) -> bool:
    """Whether a person may receive mail at this address."""
    return not (mailbox in MAILBOXES_OF_NOBODY or "noreply" in domain or VERSION.match(domain) or is_example(domain))


def is_random(text: str) -> bool:
    """Whether the text looks generated: letters and digits, with few repetitions."""
    if not (re.search(r"\d", text) and re.search(r"[A-Za-z]", text)):
        return False
    shares = [n_of_times / len(text) for n_of_times in Counter(text).values()]
    return -sum(share * math.log2(share) for share in shares) >= MIN_BITS_PER_CHAR


def cut(secret: str) -> str:
    """The start of a secret: enough to recognize it, too little to use it."""
    return f"{secret[:4] if len(secret) >= 16 else ''}… ({len(secret)} characters)"


class PersonalData:
    """The personal data to look for, with the user's words, as `private_words` gives them, and home folder."""

    def __init__(self, words: Iterable[str], home: Path) -> None:
        # The longest first: a text with both `acme` and `acme site` names the second.
        self.words = sorted(words, key=len, reverse=True)
        self.any_word = re.compile("|".join(f"({word_pattern(word)})" for word in self.words)) if self.words else None
        home_path = home_pattern(home)
        self.home, self.home_path = home, re.compile(home_path) if home_path else None

    def found_in(self, line: str) -> Iterator[Match]:
        yield from emails_in(line)
        yield from secrets_in(line)
        if self.home_path and self.home_path.search(line):
            yield Match.of(HOME, str(self.home))
        for found in self.any_word.finditer(line) if self.any_word else ():
            yield Match.of(WORD, self.words[found.lastindex - 1])


def emails_in(line: str) -> Iterator[Match]:
    for found in EMAIL_ADDRESS.finditer(line) if "@" in line else ():
        before = line[max(0, found.start() - 100):found.start()]
        if is_private(*found.group().lower().split("@")) and not URL_BEFORE.search(before):
            yield Match.of(EMAIL, found.group().lower())


def secrets_in(line: str) -> Iterator[Match]:
    known_secrets = [found.group() for found in SECRET_FORMATS.finditer(line)]
    for secret in known_secrets:
        yield Match.of(SECRET, secret, secret if secret.startswith("-----") else cut(secret))
    for found in URL_PASSWORD.finditer(line) if "://" in line else ():
        password, host = found.groups()
        is_local = "." not in host or host.startswith("127.") or is_example(host.lower())
        if not is_local and not PLACEHOLDER_PASSWORD.fullmatch(password):
            yield Match.of(SECRET, password, cut(password))
    assigned_secrets = [*filter(is_random, ASSIGNED.findall(line)), *CHOSEN_PASSWORD.findall(line)]
    for secret in dict.fromkeys(assigned_secrets):
        if not any(secret in known or known in secret for known in known_secrets):
            yield Match.of(SECRET, secret, cut(secret))

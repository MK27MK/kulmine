#!/usr/bin/env python3
"""Rank the KB's notes by meaning with a local multilingual embedding model.

`semantic.py serve` keeps the model and the index of the connected KB loaded and answers on a unix socket;
`semantic.py search QUERY` asks it (or ranks in-process when no server runs); `semantic.py index` rebuilds the index.
`kb.search` calls `query`. It answers in a fraction of a second when the server runs; otherwise it returns None and starts the
server in the background for the next message, so the hook never waits for a model to load. The loaded model takes about
2 GB of memory, so a server no one asks for `IDLE_SECONDS` ends.

The model runs in kulmine's own environment, `$KULMINE_CACHE/venv` (default `~/.cache/kulmine/venv`), which
`semantic.py install` creates with uv and fastembed (ONNX, no PyTorch). Without it, every function here returns None
and the search keeps to its word ranking. The index lives in `$KULMINE_CACHE/semantic/`, outside the KB: one
vector per section of each note (the note's title plus the section's heading and text), recomputed only for notes with
a changed modification time.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
import mmap
import os
import re
import socket
import sqlite3
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("KULMINE_CACHE") or Path.home() / ".cache" / "kulmine")
VENV_PYTHON = CACHE / "venv" / "bin" / "python"
# The best of fastembed's multilingual models on the test set of `kb.py eval`: 2.2 GB, about 7 minutes to index a
# thousand notes on a laptop, a fraction of a second per query.
MODEL = os.environ.get("KULMINE_EMBEDDING_MODEL") or "intfloat/multilingual-e5-large"
# e5 models expect these prefixes on queries and on passages; other models take the text as it is.
QUERY_PREFIX, PASSAGE_PREFIX = ("query: ", "passage: ") if "e5" in MODEL else ("", "")
SECTION = re.compile(r"(?m)^(?=#{1,6}\s)")
MAX_SECTION_CHARS = 1500
QUERY_TIMEOUT = 0.8
IDLE_SECONDS = 20 * 60


def socket_path(kb: Path) -> Path:
    return CACHE / "semantic" / f"{hashlib.sha1(str(kb).encode()).hexdigest()[:12]}.sock"


def index_path(kb: Path) -> Path:
    return CACHE / "semantic" / f"{hashlib.sha1(str(kb).encode()).hexdigest()[:12]}.sqlite"


def sections(note: str, text: str) -> list[str]:
    """The passages the index embeds from a note: each section under a heading, prefixed with the note's title so a section
    keeps its subject. A note with no heading is one passage."""
    sys.path.insert(0, str(HERE))
    import kb  # noqa: PLC0415

    title = kb.note_name(note) if kb.is_skill_note(note) else " / ".join(kb.folders_and_name(note))
    fields = kb.frontmatter(text)
    head = " ".join(filter(None, [title, " ".join(fields.get("aliases") or []), str(fields.get("summary") or "")]))  # type: ignore[arg-type]
    body = kb.FRONTMATTER.sub("", text)
    parts = [part.strip() for part in SECTION.split(body) if part.strip()] or [""]
    return [f"{head}\n{part[:MAX_SECTION_CHARS]}" for part in parts]


class Index:
    """The vectors of the KB's sections, kept in SQLite and updated by modification time."""

    def __init__(self, kb: Path, embed, chosen_notes=None) -> None:
        """`chosen_notes`, when given, returns the only notes to index, of the KB's."""
        self.kb, self.embed, self.chosen_notes = kb, embed, chosen_notes
        index_path(kb).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(index_path(kb))
        self.db.execute("CREATE TABLE IF NOT EXISTS sections (note TEXT, mtime REAL, model TEXT, vector BLOB)")
        self.vectors: list[tuple[str, list[float]]] = []

    def update(self) -> int:
        """Embed the notes added or changed since the last update and forget the removed ones; returns how many notes
        it embedded."""
        sys.path.insert(0, str(HERE))
        import kb as kb_module  # noqa: PLC0415

        indexed_notes = kb_module.notes(self.kb, suffixes=kb_module.SEARCHED_SUFFIXES)
        if self.chosen_notes is not None:
            chosen = self.chosen_notes()
            indexed_notes = [note for note in indexed_notes if note in chosen]
        current_mtime_by_note = {note: (self.kb / note).stat().st_mtime for note in indexed_notes}
        stored_mtime_by_note = dict(self.db.execute("SELECT note, MAX(mtime) FROM sections WHERE model = ? GROUP BY note", (MODEL,)))
        stale_notes = [note for note, mtime in current_mtime_by_note.items() if stored_mtime_by_note.get(note) != mtime]
        gone_notes = [note for note in stored_mtime_by_note if note not in current_mtime_by_note]
        for note in gone_notes + stale_notes:
            self.db.execute("DELETE FROM sections WHERE note = ?", (note,))
        self.db.execute("DELETE FROM sections WHERE model != ?", (MODEL,))
        for start in range(0, len(stale_notes), 32):
            batch = stale_notes[start:start + 32]
            passages, owners = [], []
            for note in batch:
                try:
                    text = kb_module.searchable_text(self.kb, note)
                except OSError:
                    continue
                for passage in sections(note, text):
                    passages.append(PASSAGE_PREFIX + passage)
                    owners.append(note)
            for note, vector in zip(owners, self.embed(passages)):
                self.db.execute("INSERT INTO sections VALUES (?, ?, ?, ?)",
                                (note, current_mtime_by_note[note], MODEL, struct.pack(f"{len(vector)}f", *vector)))
        self.db.commit()
        self.vectors = [(note, list(struct.unpack(f"{len(blob) // 4}f", blob)))
                        for note, blob in self.db.execute("SELECT note, vector FROM sections")]
        return len(stale_notes)

    def search(self, query: str, n_of_notes: int) -> list[dict]:
        """The notes whose best section is closest to `query` by cosine similarity, best first."""
        if not self.vectors:
            return []
        query_vector = normalized(self.embed([QUERY_PREFIX + query])[0])
        similarity_by_note: dict[str, float] = {}
        for note, vector in self.vectors:
            similarity = sum(a * b for a, b in zip(query_vector, vector))
            if similarity > similarity_by_note.get(note, -1.0):
                similarity_by_note[note] = similarity
        ranked = sorted(similarity_by_note.items(), key=lambda pair: -pair[1])[:n_of_notes]
        return [{"path": note, "similarity": round(similarity, 4)} for note, similarity in ranked]


def normalized(vector) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def load_model():
    """The embedding function of the local model, vectors normalized; None when fastembed is missing."""
    try:
        from fastembed import TextEmbedding  # noqa: PLC0415
    except ImportError:
        return None
    model = TextEmbedding(MODEL, cache_dir=str(CACHE / "models"))
    return lambda texts: [normalized(vector.tolist()) for vector in model.embed(texts)]


def vocabulary_file() -> Path | None:
    """The vocabulary of the local model; None before the model is installed."""
    return max((CACHE / "models").glob(f"models--*{MODEL.rpartition('/')[2]}*/snapshots/*/tokenizer.json"), default=None)


@functools.lru_cache(maxsize=None)
def is_everyday_word(word: str) -> bool:
    """Whether the vocabulary of the local model holds the word whole ("test", "titolo"). It is built from the most
    frequent words of the web in a hundred languages, so a technical word ("drawdown", "varianza") is there only in pieces.
    True when no vocabulary can tell."""
    vocabulary_path = vocabulary_file()
    if vocabulary_path is None:
        return True
    try:
        with vocabulary_path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as vocabulary:
            # The vocabulary marks the start of a word with "▁": without that mark, the model writes its words another way.
            return vocabulary.find('"▁'.encode()) < 0 or any(
                vocabulary.find(f'"▁{spelling}"'.encode()) >= 0 for spelling in {word, word.lower(), word.capitalize()})
    except (OSError, ValueError):
        return True


class Indexes:
    """The indexes one server keeps loaded: the KB's, and the agent's branch in the AI copy beside it once that
    exists."""

    def __init__(self, kb: Path, embed) -> None:
        sys.path.insert(0, str(HERE))
        import ai_copy  # noqa: PLC0415

        self.kb, self.embed, self.agent_copy = kb, embed, ai_copy.copy_path(kb)
        self.kb_index = Index(kb, embed)
        self.kb_index.update()
        # Only the notes the agent added or changed: the rest of its branch reads as the KB does.
        self.agent_index = Index(self.agent_copy, embed, lambda: ai_copy.agent_notes(kb))
        self.agent_index.update()

    def answer(self, request: dict) -> object:
        """The answer to one `{"query", "n", "index"}` request: the index `kb` answers with a list of matches, the
        index `ai` with `{"index": "ai", "matches": [...]}`, so a client tells it from a server too old to know it."""
        n_of_notes = int(request.get("n") or 10)
        if request.get("index") != "ai":
            self.kb_index.update()
            return self.kb_index.search(str(request["query"]), n_of_notes)
        if not (self.agent_copy / ".git").exists():
            return {"index": "ai", "matches": []}
        self.agent_index.update()
        return {"index": "ai", "matches": self.agent_index.search(str(request["query"]), n_of_notes)}


def serve(kb: Path) -> None:
    """Keep the model and the indexes loaded, and answer each request line on the KB's socket (`Indexes.answer`)."""
    embed = load_model()
    if embed is None:
        sys.exit("fastembed is missing: run `semantic.py install`")
    indexes = Indexes(kb, embed)
    path = socket_path(kb)
    path.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen()
    server.settimeout(IDLE_SECONDS)
    starting_marker(kb).unlink(missing_ok=True)
    while True:
        try:
            connection, _ = server.accept()
        except socket.timeout:
            # A client finds the closed socket and starts a new server.
            server.close()
            return
        with connection:
            try:
                answer = indexes.answer(json.loads(connection.makefile().readline()))
            except (ValueError, KeyError, OSError) as error:
                answer = {"error": str(error)}
            try:
                connection.sendall((json.dumps(answer) + "\n").encode())
            except OSError:
                # The client stopped waiting (the hook gives up after QUERY_TIMEOUT): the next one gets an answer.
                continue


# How long a server may take to load the model and index the KB before another client may start one again.
STARTUP_SECONDS = 15 * 60


def starting_marker(kb: Path) -> Path:
    return CACHE / "semantic" / f"{hashlib.sha1(str(kb).encode()).hexdigest()[:12]}.starting"


def start_server(kb: Path) -> None:
    """Start the server in the background, detached from the hook that asked, unless one is still starting or the cache
    can't be written: a command in Claude Code's sandbox can neither reach a server nor start one."""
    if not VENV_PYTHON.exists():
        return
    marker = starting_marker(kb)
    try:
        if time.time() - marker.stat().st_mtime < STARTUP_SECONDS:
            return
    except OSError:
        pass
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        log = (CACHE / "semantic" / "server.log").open("a")
    except OSError:
        return
    subprocess.Popen([str(VENV_PYTHON), str(Path(__file__).resolve()), "serve", str(kb)], stdin=subprocess.DEVNULL,
                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


# A server too slow for one query, as when its memory is swapped out, is too slow for the next one too, and the user waits
# for both: after a timeout this process asks it nothing until `paused_until`, on the clock of `time.monotonic`.
SLOW_SERVER_PAUSE_SECONDS = 10
paused_until = 0.0


def query(kb: Path, text: str, n_of_notes: int = 10, index: str = "kb") -> list[dict] | None:
    """The notes closest to `text` by meaning, from the running server, in the KB or, with `index` set to `ai`, in
    the agent's branch beside it; None when no server answers in time, or none runs, in which case it starts one for the
    next message, or when a server too old for the `ai` index answers."""
    global paused_until
    if time.monotonic() < paused_until or not VENV_PYTHON.exists():
        return None
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(QUERY_TIMEOUT)
    try:
        client.connect(str(socket_path(kb)))
        client.sendall((json.dumps({"query": text, "n": n_of_notes, "index": index}) + "\n").encode())
        answer = json.loads(client.makefile().readline())
        if index == "ai":
            return answer.get("matches") if isinstance(answer, dict) and answer.get("index") == "ai" else None
        return answer if isinstance(answer, list) else None
    except (OSError, ValueError):
        if isinstance(sys.exc_info()[1], socket.timeout):
            paused_until = time.monotonic() + SLOW_SERVER_PAUSE_SECONDS
        else:
            start_server(kb)
        return None
    finally:
        client.close()


def install() -> int:
    """Create kulmine's environment with fastembed, then download the model by indexing the connected KB."""
    venv = VENV_PYTHON.parent.parent
    subprocess.run(["uv", "venv", "--python", "3.12", str(venv)], check=True)
    subprocess.run(["uv", "pip", "install", "--python", str(VENV_PYTHON), "fastembed"], check=True)
    return subprocess.run([str(VENV_PYTHON), str(Path(__file__).resolve()), "index"]).returncode


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(HERE))
    import kb as kb_module  # noqa: PLC0415

    command = argv[0] if argv else ""
    if command == "install":
        return install()
    connected = Path(argv[1]) if command == "serve" and len(argv) > 1 else kb_module.connected()
    if connected is None:
        print("No KB connected: run `kulmine kb connect PATH`.", file=sys.stderr)
        return 1
    if command == "serve":
        serve(connected)
        return 0
    embed = load_model()
    if embed is None:
        print("fastembed is missing: run `semantic.py install`.", file=sys.stderr)
        return 1
    index = Index(connected, embed)
    n_of_notes_updated = index.update()
    if command == "index":
        n_of_sections = len(index.vectors)
        print(f"Embedded {n_of_notes_updated} note{'s' * (n_of_notes_updated != 1)}; "
              f"{n_of_sections} section{'s' * (n_of_sections != 1)} in {index_path(connected)}.")
        return 0
    if command == "search" and len(argv) > 1:
        for match in index.search(" ".join(argv[1:]), 5):
            print(f"{match['similarity']:.3f}  {connected / match['path']}")
        return 0
    print("usage: semantic.py install | index | search QUERY | serve [KB]", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

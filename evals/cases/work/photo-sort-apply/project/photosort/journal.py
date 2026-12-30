"""The last batch of moves, kept in the archive for undo."""
import json

JOURNAL_NAME = ".photosort-journal.json"


def write_journal(archive, moves):
    entries = [{"from": str(source), "to": str(target)} for source, target in moves]
    (archive / JOURNAL_NAME).write_text(json.dumps(entries, indent=1), encoding="utf-8")


def read_journal(archive):
    path = archive / JOURNAL_NAME
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def clear_journal(archive):
    (archive / JOURNAL_NAME).unlink(missing_ok=True)
